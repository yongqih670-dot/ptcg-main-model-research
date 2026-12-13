"""Bounded HELLO-before-stdin transport; preserve primary and cleanup evidence."""
import hashlib,json,os,queue,subprocess,threading,time
class RPCError(RuntimeError):
    def __init__(self,report):super().__init__(report['primary_error']);self.report=report
def exchange(command,request,nonce,folder,limit,callback,expected_uid=1005,expected_source_sha256=None,cleanup_hook=None):
    folder.mkdir(exist_ok=True);start=time.monotonic();deadline=start+limit
    raw=(json.dumps(request,separators=(',',':'))+'\n').encode();assert len(raw)<=2**20
    report={'started_mono':start,'whole_seconds_max':limit,'request_bytes':len(raw),'request_sha256':hashlib.sha256(raw).hexdigest(),
      'request_pipe_bytes_written':0,'HELLO':None,'request_ACK':None,'remote_READY':None,'remote_TERMINAL':None,
      'primary_error':None,'cleanup_errors':[],'returncode':None,'writer_started':False,'writer_finished':False,'stderr_bytes':0,
      'stderr_truncated':False,'stderr':'','stdout_lines':0,'stage':'SSH_HANDSHAKE_AUTH_OR_COMMAND_START','reaped':False}
    q=queue.Queue(8);abort=threading.Event();child=None;writer=None;threads=[];errbuf=bytearray();io_errors=[];terminal=False;failure_category=None
    def stdout_reader(stream):
        try:
            while not abort.is_set():
                line=stream.readline(2*2**20+1)
                if not line:break
                if len(line)>2*2**20:raise ValueError('Response line exceeds2MiB')
                while not abort.is_set():
                    try:q.put(('line',line),timeout=.05);break
                    except queue.Full:pass
        except BaseException as e:io_errors.append('stdout: '+type(e).__name__+': '+str(e))
        finally:
            stream.close()
            while not abort.is_set():
                try:q.put(('EOF',None),timeout=.05);break
                except queue.Full:pass
    def stderr_reader(stream):
        try:
            while True:
                block=stream.read(4096)
                if not block:break
                report['stderr_bytes']+=len(block);errbuf.extend(block[:max(0,65536-len(errbuf))])
                if report['stderr_bytes']>65536:report['stderr_truncated']=True;io_errors.append('Bounded stderr exceeded64KiB');break
        except BaseException as e:io_errors.append('stderr: '+type(e).__name__+': '+str(e))
        finally:stream.close()
    def send():
        report['writer_started']=True
        try:
            if child.poll() is not None:raise BrokenPipeError('SSH/command already exited before request write')
            while report['request_pipe_bytes_written']<len(raw):
                if abort.is_set():raise TimeoutError('Request write cancelled at original deadline')
                left=report['request_pipe_bytes_written'];n=os.write(child.stdin.fileno(),raw[left:left+65536])
                if n<=0:raise BrokenPipeError('Zero request pipe write')
                report['request_pipe_bytes_written']+=n
            report['writer_finished']=True
        except BaseException as e:report['writer_error']=type(e).__name__+': '+str(e)
        finally:
            try:child.stdin.close()
            except BaseException as e:report['cleanup_errors'].append('stdin close: '+type(e).__name__+': '+str(e))
    try:
        child=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,bufsize=0)
        report['local_PID']=child.pid
        for target,stream in [(stdout_reader,child.stdout),(stderr_reader,child.stderr)]:
            t=threading.Thread(target=target,args=(stream,),daemon=True);t.start();threads.append(t)
        with (folder/'response-control-and-chunk-hashes.jsonl').open('x',encoding='utf-8') as wire:
            while True:
                if time.monotonic()>deadline:failure_category='TIME_BOUND';raise TimeoutError('Whole original RPC deadline reached')
                if io_errors:failure_category='IO_PROTOCOL';raise RuntimeError(io_errors[0])
                if report.get('writer_error'):failure_category='SEND';raise BrokenPipeError(report['writer_error'])
                try:event,line=q.get(timeout=.05)
                except queue.Empty:continue
                if event=='EOF':break
                report['stdout_lines']+=1
                if not line.endswith(b'\n'):
                    report['partial_response_hex']=line[:4096].hex();failure_category='INCOMPLETE_RESPONSE';raise ValueError('Partial response line')
                try:row=json.loads(line)
                except ValueError:failure_category='MALFORMED_RESPONSE';raise
                kind=row.get('event')
                if kind=='HELLO':
                    failure_category='IDENTITY_OR_PROTOCOL'
                    assert report['HELLO'] is None and row['nonce']==nonce and row['uid']==expected_uid and row['pid']>0
                    if expected_source_sha256 is not None:assert row['source_sha256']==expected_source_sha256
                    report['HELLO']=row;report['stage']='REQUEST_STDIN_SEND'
                    failure_category=None
                    writer=threading.Thread(target=send,name='bounded-request-writer',daemon=True);writer.start()
                elif kind=='REQUEST_ACK':
                    failure_category='IDENTITY_OR_PROTOCOL'
                    assert report['HELLO'] and report['request_ACK'] is None and row['nonce']==nonce
                    assert row['bytes']==len(raw) and row['sha256']==report['request_sha256']
                    report['request_ACK']=row;report['stage']='SERVER_REQUEST_ACCEPTED'
                    failure_category=None
                else:
                    failure_category='IDENTITY_OR_PROTOCOL'
                    assert report['request_ACK'] is not None,'Business response before acknowledged complete request'
                    if kind=='READY':
                        assert report['remote_READY'] is None and row['nonce']==nonce
                        assert row['pid']==report['HELLO']['pid'] and str(row['start_ticks'])==str(report['HELLO']['start_ticks'])
                        report['remote_READY']=row;report['stage']='READ_ONLY_SERVER_WORK'
                    if kind=='TERMINAL':
                        assert report['remote_READY'] and row['nonce']==nonce and row['exitcode']==0
                        assert row['pid']==report['HELLO']['pid'] and str(row['start_ticks'])==str(report['HELLO']['start_ticks'])
                        assert not terminal;terminal=True;report['remote_TERMINAL']=row;report['stage']='REMOTE_TERMINAL'
                    failure_category=None
                    try:metadata=callback(row)
                    except BaseException:failure_category='ORIGINAL_IDENTITY_HASH_OR_PROTOCOL';raise
                    if metadata is not None:row=metadata
                wire.write(json.dumps(row,separators=(',',':'))+'\n');wire.flush()
            # EOF may race the request-writer exception. Join before choosing the
            # primary error, so BrokenPipe is not hidden by a generic EOF error.
            if writer:writer.join(timeout=.5)
            if report.get('writer_error'):failure_category='SEND';raise BrokenPipeError(report['writer_error'])
            child.wait(timeout=max(.05,min(2,deadline-time.monotonic())))
            report['returncode']=child.returncode
            if child.returncode!=0 or not terminal:failure_category='INCOMPLETE_TERMINAL';raise RuntimeError('Native0/full remote terminal missing')
            assert report['writer_finished'] and report['request_ACK']
    except BaseException as e:
        report['primary_error']=type(e).__name__+': '+str(e)
    finally:
        abort.set()
        if child:
            if child.poll() is None:
                try:child.wait(timeout=.2)
                except subprocess.TimeoutExpired:
                    child.kill()
                    try:child.wait(timeout=.5)
                    except BaseException as e:report['cleanup_errors'].append('child reap: '+type(e).__name__)
            report['returncode']=child.poll();report['reaped']=child.poll() is not None
        for t in threads+([writer] if writer else []):
            t.join(timeout=.5)
            if t.is_alive():report['cleanup_errors'].append('IO thread did not join')
        report['stderr']=bytes(errbuf).decode('utf-8',errors='replace');report['elapsed_seconds']=time.monotonic()-start
        if cleanup_hook:
            try:cleanup_hook()
            except BaseException as e:report['cleanup_errors'].append(type(e).__name__+': '+str(e))
        report['failure_category']=failure_category
        report['SSH_debug_stage']={'connection_established':'Connection established' in report['stderr'],'authenticated':'Authenticated to' in report['stderr'],
          'command_sent':'Sending command:' in report['stderr'],'protocol_HELLO_received':report['HELLO'] is not None}
        report['confirmed_transport_interruption']=bool(report['primary_error'] and report['returncode']==255 and
          ('Connection closed' in report['stderr'] or 'Connection reset' in report['stderr']) and failure_category not in ['ORIGINAL_IDENTITY_HASH_OR_PROTOCOL','IDENTITY_OR_PROTOCOL','MALFORMED_RESPONSE','IO_PROTOCOL'])
        if report['cleanup_errors'] and not report['primary_error']:report['primary_error']='Cleanup failure: '+report['cleanup_errors'][0]
        with (folder/'TRANSPORT.json').open('x',encoding='utf-8') as f:json.dump(report,f,indent=2)
    if report['primary_error']:raise RPCError(report)
    return report
