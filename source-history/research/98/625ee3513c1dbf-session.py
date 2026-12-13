"""One foreground SSH process; requests are strictly serial on its same pipes."""
import hashlib,json,os,queue,subprocess,threading,time
from owned_processes import OwnedProcesses
class SessionError(RuntimeError):
    def __init__(self,report):super().__init__(report.get('primary_error'));self.report=report
def retryable_preauth(report):
    text=report.get('stderr','')
    return bool(report.get('returncode')==255 and report.get('hello') is None and report.get('request_pipe_bytes',0)==0 and
      'Authenticated to' not in text and 'Sending command:' not in text and not report.get('stderr_truncated') and
      ('Exceeded MaxStartups' in text or 'kex_exchange_identification' in text or 'connect to host' in text and 'timed out' in text))
class Session:
    def __init__(self,command,params,folder,whole_limit=600,hello_limit=20,expected_uid=1005,transport_kind="SSH"):
        self.params=params;self.folder=folder;folder.mkdir(exist_ok=True);self.start=time.monotonic();self.deadline=self.start+whole_limit
        self.q=queue.Queue(8);self.errors=[];self.abort=threading.Event();self.threads=[];self.writer=None;self.stderr=bytearray();self.seq=0;self.inflight=False;self.finished=False
        self.report={'session_id':params['session_id'],'started_mono':self.start,'whole_limit':whole_limit,'hello':None,'request_pipe_bytes':0,'requests_completed':0,'requests':[],'primary_error':None,'cleanup_errors':[],
                     'stderr':'','stderr_bytes':0,'stderr_truncated':False,'returncode':None,'reaped':False,'session_terminal':None,'SSH_processes_started':1 if transport_kind=='SSH' else 0,'transport_kind':transport_kind,'local_processes_started':1}
        self.child=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,bufsize=0)
        self.owned=OwnedProcesses(self.child)
        def output():
            try:
                while not self.abort.is_set():
                    line=self.child.stdout.readline(2*2**20+1)
                    if not line:break
                    if len(line)>2*2**20:raise ValueError('Response line exceeds2MiB')
                    while not self.abort.is_set():
                        try:self.q.put(line,timeout=.05);break
                        except queue.Full:pass
            except BaseException as e:self.errors.append('stdout: '+str(e))
            finally:
                self.child.stdout.close()
                while not self.abort.is_set():
                    try:self.q.put(None,timeout=.05);break
                    except queue.Full:pass
        def error_output():
            try:
                while True:
                    block=self.child.stderr.read(4096)
                    if not block:break
                    self.report['stderr_bytes']+=len(block);self.stderr.extend(block[:max(0,65536-len(self.stderr))])
                    if self.report['stderr_bytes']>65536:self.report['stderr_truncated']=True;raise ValueError('stderr exceeds64KiB')
            except BaseException as e:self.errors.append('stderr: '+str(e))
            finally:self.child.stderr.close()
        for fn in [output,error_output]:
            t=threading.Thread(target=fn,daemon=True);t.start();self.threads.append(t)
        try:
            hello=self.next(min(self.deadline,self.start+hello_limit))
            assert hello['event']=='SESSION_HELLO' and hello['session_id']==params['session_id'] and hello['uid']==expected_uid and hello['pid']>0
            assert hello['inner_source_sha256']==params['inner_source_sha256'] and hello['server_files_written']==0
            self.report['hello']=hello
            self.owned.refresh()
        except BaseException as e:self.fail(e)
    def next(self,until):
        while True:
            if time.monotonic()>min(until,self.deadline):raise TimeoutError('Original session/request hard limit')
            if self.errors:raise RuntimeError(self.errors[0])
            if self.writer_error:raise BrokenPipeError(self.writer_error)
            try:line=self.q.get(timeout=.05)
            except queue.Empty:continue
            if line is None:
                if self.writer:self.writer.join(timeout=.5)
                if self.writer_error:raise BrokenPipeError(self.writer_error)
                raise EOFError('Authenticated session/SSH ended before expected event')
            if not line.endswith(b'\n'):
                self.report['invalid_response_prefix_hex']=line[:4096].hex();raise ValueError('Partial response line')
            try:return json.loads(line)
            except ValueError as e:
                self.report['invalid_response_prefix_hex']=line[:4096].hex();raise ValueError('Malformed response line: '+str(e)) from e
    @property
    def writer_error(self):return getattr(self,'_writer_error',None)
    def request(self,body,folder,callback,limit=300):
        assert not self.inflight and not self.finished,'Only one serial request at a time'
        self.inflight=True;start=time.monotonic();folder.mkdir(exist_ok=True);nonce=body['nonce']
        request={**body,'session_id':self.params['session_id'],'seq':self.seq};raw=(json.dumps(request,separators=(',',':'))+'\n').encode();assert len(raw)<=2**20
        sha=hashlib.sha256(raw).hexdigest();state={'seq':self.seq,'nonce':nonce,'bytes':len(raw),'sha256':sha,'pipe_bytes':0,'ACK':None,'READY':None,'TERMINAL':None,'DONE':None}
        with (folder/'REQUEST.json').open('x',encoding='utf-8') as f:json.dump(request,f,indent=2)
        self._writer_error=None
        def send():
            try:
                while state['pipe_bytes']<len(raw):
                    off=state['pipe_bytes'];n=os.write(self.child.stdin.fileno(),raw[off:off+65536])
                    if n<=0:raise BrokenPipeError('Zero pipe write')
                    state['pipe_bytes']+=n;self.report['request_pipe_bytes']+=n
            except BaseException as e:self._writer_error=type(e).__name__+': '+str(e)
        self.writer=threading.Thread(target=send,daemon=True);self.writer.start();until=min(self.deadline,start+limit)
        try:
            with (folder/'CONTROL_AND_CHUNK_HASHES.jsonl').open('x',encoding='utf-8') as wire:
                while True:
                    row=self.next(until);event=row['event']
                    if event=='REQUEST_ACK':
                        assert state['ACK'] is None and row['session_id']==self.params['session_id'] and row['seq']==self.seq and row['nonce']==nonce and row['bytes']==len(raw) and row['sha256']==sha
                        state['ACK']=row
                    else:
                        assert state['ACK'] is not None,'Response before exact request ACK'
                        if event=='SESSION_ERROR':raise RuntimeError('Remote request error: '+row['error'])
                        if event in ['READY','TERMINAL','REQUEST_DONE','SESSION_TERMINAL']:
                            assert row['pid']==self.report['hello']['pid'] and str(row['start_ticks'])==str(self.report['hello']['start_ticks'])
                        if event=='READY':assert state['READY'] is None and row['nonce']==nonce;state['READY']=row
                        elif event=='TERMINAL':assert state['READY'] and row['nonce']==nonce and row['exitcode']==0;state['TERMINAL']=row
                        elif event=='REQUEST_DONE':
                            assert state['TERMINAL'] and row['seq']==self.seq and row['nonce']==nonce;state['DONE']=row
                        elif event=='SESSION_TERMINAL':
                            assert body['action']=='SESSION_CLOSE' and row['session_id']==self.params['session_id'] and row['requests']==self.seq and row['exitcode']==0
                            self.report['session_terminal']=row;state['DONE']=row
                        if event not in ['REQUEST_DONE','SESSION_TERMINAL']:
                            replacement=callback(row)
                            if replacement is not None:row=replacement
                    wire.write(json.dumps(row,separators=(',',':'))+'\n');wire.flush()
                    if state['DONE']:break
            self.writer.join(timeout=.5);assert not self.writer.is_alive() and self.writer_error is None and state['pipe_bytes']==len(raw)
            state['elapsed_seconds']=time.monotonic()-start;self.report['requests'].append(state);self.seq+=1;self.report['requests_completed']+=1
            with (folder/'REQUEST_RESULT.json').open('x',encoding='utf-8') as f:json.dump(state,f,indent=2)
            return state
        except BaseException as e:self.fail(e)
        finally:self.inflight=False
    def close(self,folder):
        body={'action':'SESSION_CLOSE','source':self.params['source'],'fixed_source':self.params['source'],'nonce':'close-'+self.params['session_id'],'deadline_unix':self.params['deadline_unix']}
        self.request(body,folder,lambda row:row,limit=10)
        try:
            self.child.stdin.close();self.child.wait(timeout=min(5,max(.1,self.deadline-time.monotonic())))
            assert self.child.returncode==0,'Session native exit not zero'
            self.finish();assert not self.report['cleanup_errors']
            return self.report
        except BaseException as e:self.fail(e)
    def fail(self,error):
        if self.report['primary_error'] is None:self.report['primary_error']=type(error).__name__+': '+str(error)
        self.finish();raise SessionError(self.report)
    def finish(self):
        if self.finished:return
        self.finished=True;self.abort.set();self.owned.refresh()
        if self.child.poll() is None:
            try:self.child.wait(timeout=.2)
            except subprocess.TimeoutExpired:
                self.report['cleanup_errors'].extend(self.owned.stop())
                if self.child.poll() is None:self.child.kill()
                try:self.child.wait(timeout=.5)
                except BaseException as e:self.report['cleanup_errors'].append('reap: '+str(e))
        if self.owned.alive():self.report['cleanup_errors'].extend(self.owned.stop())
        self.report['owned_process_terminal_proof']=self.owned.proof()
        self.report['returncode']=self.child.poll();self.report['reaped']=self.child.poll() is not None
        try:self.child.stdin.close()
        except BaseException as e:self.report['cleanup_errors'].append('stdin close: '+str(e))
        for t in self.threads+([self.writer] if self.writer else []):
            t.join(timeout=.5)
            if t.is_alive():self.report['cleanup_errors'].append('IO thread still alive')
        self.report['stderr']=bytes(self.stderr).decode('utf-8',errors='replace');self.report['elapsed_seconds']=time.monotonic()-self.start
        with (self.folder/'SESSION_RESULT.json').open('x',encoding='utf-8') as f:json.dump(self.report,f,indent=2)
