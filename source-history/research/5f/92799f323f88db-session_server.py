"""Foreground stdin/stdout loop on ONE authenticated SSH connection, not a service."""
import base64,hashlib,io,json,os,sys,time
def emit(event,**fields):print(json.dumps({'event':event,**fields},separators=(',',':')),flush=True)
def serve(inner,params,identity,alarm=lambda seconds:None):
    stream=sys.stdin.buffer;session_id=params['session_id'];count=0
    emit('SESSION_HELLO',session_id=session_id,inner_source_sha256=hashlib.sha256(inner.encode()).hexdigest(),**identity,server_files_written=0)
    while True:
        assert time.time()<params['deadline_unix'],'Original session deadline'
        alarm(max(1,int(params['deadline_unix']-time.time())))
        line=stream.readline(2**20+1)
        if not line:raise EOFError('Client ended before explicit session close')
        assert len(line)<=2**20 and line.endswith(b'\n'),'Bounded complete request required'
        request=json.loads(line);assert request['session_id']==session_id and request['seq']==count
        assert request['deadline_unix']<=params['deadline_unix'] and request['source']==params['source']
        count+=1;assert count<=params['requests_max']
        emit('REQUEST_ACK',session_id=session_id,seq=request['seq'],nonce=request['nonce'],bytes=len(line),sha256=hashlib.sha256(line).hexdigest())
        if request['action']=='SESSION_CLOSE':
            emit('SESSION_TERMINAL',session_id=session_id,requests=count-1,exitcode=0,**identity,server_files_written=0)
            return
        saved=sys.stdin
        try:
            sys.stdin=io.StringIO(line.decode('utf-8'))
            exec(compile(inner,'<serial-original-archive-request>','exec'),{'__name__':'__main__'})
        except BaseException as e:
            emit('SESSION_ERROR',session_id=session_id,seq=request['seq'],nonce=request['nonce'],error=type(e).__name__+': '+str(e)[:2000]);raise
        finally:sys.stdin=saved
        emit('REQUEST_DONE',session_id=session_id,seq=request['seq'],nonce=request['nonce'],**identity)
def entry(params,encoded):
    import pathlib,resource,signal
    os.environ['CUDA_VISIBLE_DEVICES']=''
    signal.alarm(max(1,min(1800,int(params['deadline_unix']-time.time()))))
    resource.setrlimit(resource.RLIMIT_AS,(512*2**20,512*2**20));os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
    root=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3');assert root.resolve()==root and root.stat().st_uid==os.getuid()==1005
    assert json.loads((root/'.ptcg-owner.json').read_text())=={'root':str(root),'uid':1005,'project_id':'00000000-0000-0000-0000-4000ec5b6d9f'}
    inner=base64.b64decode(encoded).decode();assert hashlib.sha256(inner.encode()).hexdigest()==params['inner_source_sha256']
    ticks=pathlib.Path('/proc/self/stat').read_text().rsplit(')',1)[1].split()[19]
    identity={'uid':1005,'pid':os.getpid(),'start_ticks':ticks}
    serve(inner,params,identity,signal.alarm)
