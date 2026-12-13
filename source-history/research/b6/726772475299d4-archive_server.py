"""CPU read-only full-hash RPC, bounded gzip chunks and exact final census."""
import base64,gzip,hashlib,json,os,pathlib,re,resource,signal,stat,subprocess,sys,time
os.environ['CUDA_VISIBLE_DEVICES']='';Q=json.loads(sys.stdin.readline(8*2**20));START=time.monotonic();READ=0
signal.alarm(max(1,int(Q['deadline_unix']-time.time())));resource.setrlimit(resource.RLIMIT_AS,(512*2**20,512*2**20));resource.setrlimit(resource.RLIMIT_CPU,(180,180));os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
ROOT=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3')
assert ROOT.resolve()==ROOT and ROOT.stat().st_uid==os.getuid()==1005 and not ROOT.stat().st_mode&0o077
assert json.loads((ROOT/'.ptcg-owner.json').read_text())=={'root':str(ROOT),'uid':1005,'project_id':'00000000-0000-0000-0000-4000ec5b6d9f'}
def emit(event,**kw):print(json.dumps({'event':event,**kw},separators=(',',':')),flush=True)
def guard():
    assert time.time()<Q['deadline_unix']-5,'Fixed CPU deadline'
    assert os.statvfs(ROOT).f_bavail*os.statvfs(ROOT).f_frsize>=20*2**30
def ident(p):
    s=p.lstat();assert stat.S_ISREG(s.st_mode) and s.st_uid==1005
    return [s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns,s.st_uid,s.st_mode]
def path_at(root,name):
    n=pathlib.PurePosixPath(name);assert not n.is_absolute() and '..' not in n.parts and str(n)==name and '\\' not in name
    p=root
    for part in n.parts:p=p/part;assert not p.is_symlink()
    assert p.resolve()==p;return p
def source(spec):
    name=spec['case'];assert re.fullmatch(r'monitor-v(17|18)-[0-9TZ]+-[0-9a-f]{10}',name)
    p=ROOT/'engineering'/name;assert p.resolve()==p and not p.is_symlink() and p.stat().st_uid==1005
    assert hashlib.sha256(path_at(p,'manifest.json').read_bytes()).hexdigest()==spec['manifest_sha256']
    for kind in ['CPU','GPU']:
        t=p/('ticket-'+kind+'.json')
        if not t.exists():
            assert kind=='GPU' and spec.get('CPU_only') is True;continue
        ticket=json.loads(t.read_text());assert ticket['case']==name and ticket['science_credit']==0 and ticket['manifest_sha256']==spec['manifest_sha256']
        expected='ptcg-monitor-v'+str(spec['version'])+'-'+name[-10:]+'-'+kind.lower()+'.service';assert ticket['unit']==expected
        q=subprocess.run(['systemctl','--user','show',expected,'--property=MainPID,ControlGroup,LoadState'],capture_output=True,text=True,timeout=4)
        props=dict(s.split('=',1) for s in q.stdout.splitlines() if '=' in s)
        previous=json.loads(path_at(p,'result-'+kind+'.json').read_text());assert previous['final']['MainPID']=='0' and previous['independently_empty_original_cgroup']
        group=pathlib.Path('/sys/fs/cgroup')/previous['initial']['ControlGroup'].lstrip('/')
        if group.exists():assert not any(f.read_text().split() for f in group.rglob('cgroup.procs'))
        if props.get('LoadState')!='not-found':assert props.get('MainPID')=='0' and not props.get('ControlGroup')
    return p
def chunks(p):
    global READ
    with p.open('rb') as f:
        while True:
            guard();b=f.read(2**20)
            if not b:break
            READ+=len(b);assert READ<=Q['work_bytes_upper']
            while START+READ/(4*2**20)>time.monotonic():time.sleep(min(.02,START+READ/(4*2**20)-time.monotonic()));guard()
            yield b
pid=os.getpid();ticks=pathlib.Path('/proc/self/stat').read_text().rsplit(')',1)[1].split()[19]
emit('READY',pid=pid,start_ticks=ticks,nonce=Q['nonce'],uid=1005,CUDA_VISIBLE_DEVICES='',cores=1,server_files_written=0)
root=source(Q['source']);guard()
if Q['action']=='census':
    rows=[]
    for p in sorted(root.rglob('*')):
        assert not p.is_symlink()
        if not p.is_file():continue
        before=ident(p);assert before[2]<=128*2**20
        h=hashlib.sha256();wire=2048
        for b in chunks(p):h.update(b);wire+=len(base64.b64encode(gzip.compress(b,compresslevel=3,mtime=0)))+1024
        assert ident(p)==before
        rows.append({'path':p.relative_to(root).as_posix(),'bytes':before[2],'identity':before,'sha256':h.hexdigest(),'gzip_wire_bytes_upper':wire})
        assert len(rows)<=1000
    emit('CENSUS',case=Q['source']['case'],rows=rows)
elif Q['action']=='shard':
    known=set(Q['known_hashes']);rows=[]
    for expected in Q['rows']:
        p=path_at(root,expected['path']);before=ident(p);assert before==expected['identity'] and before[2]==expected['bytes']
        h=hashlib.sha256()
        for b in chunks(p):h.update(b)
        digest=h.hexdigest();assert digest==expected['sha256'] and ident(p)==before
        export=digest not in known;row={**expected,'full_server_hash_verified':True,'missing_original_exported':export}
        emit('FILE',**row)
        if export:
            offset=0;copied=hashlib.sha256()
            for b in chunks(p):
                copied.update(b);packed=gzip.compress(b,compresslevel=3,mtime=0)
                emit('DATA',sha256=digest,offset=offset,codec='gzip',raw_chunk_bytes=len(b),raw_chunk_sha256=hashlib.sha256(b).hexdigest(),gzip_chunk_sha256=hashlib.sha256(packed).hexdigest(),data=base64.b64encode(packed).decode());offset+=len(b)
            assert offset==before[2] and copied.hexdigest()==digest and ident(p)==before;known.add(digest)
        emit('FILE_END',sha256=digest,bytes=before[2]);rows.append(row)
    emit('SHARD_COMPLETE',case=Q['source']['case'],shard_id=Q['shard_id'],request_rows_sha256=Q['request_rows_sha256'],rows=rows,read_bytes=READ)
else:raise ValueError('No GPU role; census or shard only')
emit('TERMINAL',exitcode=0,nonce=Q['nonce'],pid=pid,start_ticks=ticks,server_files_written=0,read_bytes=READ,wall_seconds=time.monotonic()-START)
