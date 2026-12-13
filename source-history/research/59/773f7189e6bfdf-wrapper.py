import base64,hashlib
def wrap(inner,nonce,deadline):
    encoded=base64.b64encode(inner.encode()).decode();digest=hashlib.sha256(inner.encode()).hexdigest()
    return f'''import base64,hashlib,io,json,os,pathlib,resource,signal,sys,time
os.environ['CUDA_VISIBLE_DEVICES']=''
signal.alarm(max(1,min(600,int({deadline!r}-time.time()))))
resource.setrlimit(resource.RLIMIT_AS,(512*2**20,512*2**20));os.sched_setaffinity(0,{{min(os.sched_getaffinity(0))}})
root=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3');assert root.resolve()==root and root.stat().st_uid==os.getuid()==1005
assert json.loads((root/'.ptcg-owner.json').read_text())=={{'root':str(root),'uid':1005,'project_id':'00000000-0000-0000-0000-4000ec5b6d9f'}}
pid=os.getpid();ticks=pathlib.Path('/proc/self/stat').read_text().rsplit(')',1)[1].split()[19]
print(json.dumps({{'event':'HELLO','nonce':{nonce!r},'uid':1005,'pid':pid,'start_ticks':ticks,'source_sha256':{digest!r},'server_files_written':0}}),flush=True)
line=sys.stdin.buffer.readline(2**20+1);assert 0<len(line)<=2**20 and line.endswith(b'\\n'),'Incomplete or oversized request'
request=json.loads(line);assert request['nonce']=={nonce!r} and request['deadline_unix']=={deadline!r}
print(json.dumps({{'event':'REQUEST_ACK','nonce':{nonce!r},'bytes':len(line),'sha256':hashlib.sha256(line).hexdigest()}}),flush=True)
inner=base64.b64decode({encoded!r});assert hashlib.sha256(inner).hexdigest()=={digest!r}
sys.stdin=io.StringIO(line.decode('utf-8'));exec(compile(inner,'<bounded-original-archive>','exec'))
'''
