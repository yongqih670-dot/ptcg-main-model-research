"""Read-only CPU RPC. Stream missing exact bytes; never write server files."""
import base64,hashlib,json,os,pathlib,re,resource,signal,stat,subprocess,sys,time
os.environ['CUDA_VISIBLE_DEVICES']=''
P=json.loads(sys.stdin.readline(8*2**20))
START=time.monotonic();DEADLINE=P['deadline_unix'];READ=0
signal.alarm(max(1,int(DEADLINE-time.time())))
resource.setrlimit(resource.RLIMIT_AS,(512*2**20,512*2**20));resource.setrlimit(resource.RLIMIT_CPU,(1800,1800))
os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
PROJECT=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3')
assert PROJECT.resolve()==PROJECT and PROJECT.stat().st_uid==os.getuid()==1005 and not PROJECT.stat().st_mode&0o077
assert json.loads((PROJECT/'.ptcg-owner.json').read_text())=={'root':str(PROJECT),'uid':os.getuid(),'project_id':'00000000-0000-0000-0000-4000ec5b6d9f'}
def emit(event,**fields):print(json.dumps({'event':event,**fields},separators=(',',':')),flush=True)
def guard():
 if time.time()>=DEADLINE-5:raise TimeoutError('Fixed whole CPU deadline')
 if os.statvfs(PROJECT).f_bavail*os.statvfs(PROJECT).f_frsize<20*2**30:raise OSError('Original20GiB physical free reserve')
def ident(path):
 s=path.lstat()
 if not stat.S_ISREG(s.st_mode) or s.st_uid!=os.getuid():raise ValueError('Original is not an owned regular file')
 return [s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns,s.st_uid,s.st_mode]
def original_path(root,name):
 pure=pathlib.PurePosixPath(name)
 if not name or pure.is_absolute() or '..' in pure.parts or str(pure)!=name or '\\' in name:raise ValueError('Original path escaped')
 path=root
 for part in pure.parts:
  path=path/part
  if path.is_symlink():raise ValueError('Linked original forbidden')
 if path.resolve()!=path:raise ValueError('Original realpath changed')
 return path
def source(spec):
 case=spec['case']
 if not re.fullmatch(r'framework-v[0-9]+-[0-9TZ]+-[0-9a-f]{10}',case):raise ValueError('Invalid source namespace')
 root=PROJECT/'engineering'/case
 if root.is_symlink() or root.resolve()!=root or root.stat().st_uid!=os.getuid():raise ValueError('Original source ownership changed')
 ticket=json.loads(original_path(root,'ticket.json').read_text())
 for name,key in [('B4_SCOPE.json','scope_sha256'),('B4_AUTHORITY.json','authority_sha256')]:
  if hashlib.sha256(original_path(root,'packet/'+name).read_bytes()).hexdigest()!=P[key]:raise ValueError('New scope/authority binding differs')
 if ticket['case']!=case or ticket['manifest_sha256']!=spec['manifest_sha256'] or ticket['science_credit']!=0:raise ValueError('Original source ticket mismatch')
 q=subprocess.run(['systemctl','--user','show',ticket['unit'],'--property=MainPID,ControlGroup,LoadState'],capture_output=True,text=True,timeout=5)
 props=dict(x.split('=',1) for x in q.stdout.splitlines() if '=' in x)
 if props.get('LoadState')=='not-found':
  original=json.loads(original_path(root,'result.json').read_text());group=pathlib.Path('/sys/fs/cgroup/user.slice/user-1005.slice/research@example.invalid/app.slice')/ticket['unit']
  if original['terminal']['MainPID']!='0' or group.exists() and any(p.read_text().split() for p in group.rglob('cgroup.procs')):raise ValueError('Absent unit lacks empty owned cgroup proof')
  props.update(MainPID='0',ControlGroup='')
 if props.get('MainPID')!='0' or props.get('ControlGroup'):raise ValueError('Original source is still active')
 return root
def census(spec):
 root=source(spec);rows=[]
 for path in sorted(root.rglob('*')):
  guard()
  if path.is_symlink():raise ValueError('Linked original census')
  if path.is_file():
   identity=ident(path)
   if identity[2]>128*2**20:raise ValueError('Original per-file envelope')
   rows.append({'path':path.relative_to(root).as_posix(),'bytes':identity[2],'identity':identity})
   if len(rows)>10000:raise ValueError('Census envelope')
 return rows
def chunks(path):
 global READ
 with path.open('rb') as stream:
  while True:
   guard();block=stream.read(2**20)
   if not block:break
   READ+=len(block)
   if READ>P.get('work_bytes_upper',0):raise ValueError('Fixed total read envelope')
   target=START+READ/(4*2**20)
   while True:
    delay=target-time.monotonic()
    if delay<=0:break
    time.sleep(min(.05,delay));guard()
   yield block

import gzip
pid=os.getpid();ticks=pathlib.Path('/proc/self/stat').read_text().rsplit(')',1)[1].split()[19]
emit('READY',pid=pid,start_ticks=ticks,nonce=P['nonce'],uid=os.getuid(),CUDA_VISIBLE_DEVICES='',cores=len(os.sched_getaffinity(0)),server_files_written=0)
guard()
if P['action']=='census':
 for spec in P['sources']:emit('CENSUS',case=spec['case'],manifest_sha256=spec['manifest_sha256'],rows=census(spec))
elif P['action']=='hash_shard':
 root=source(P['source']);known=set(P['known_hashes']);rows=[]
 for expected in P['rows']:
  path=original_path(root,expected['path']);before=ident(path)
  if before!=expected['identity'] or before[2]!=expected['bytes']:raise ValueError('Original changed after census')
  h=hashlib.sha256()
  for block in chunks(path):h.update(block)
  digest=h.hexdigest()
  if ident(path)!=before:raise ValueError('Original changed during full hash')
  row={**expected,'sha256':digest,'full_server_hash_verified':True,'missing_original_exported':digest not in known}
  emit('HASHED_FILE',**row);rows.append(row)
 emit('SHARD_COMPLETE',case=P['source']['case'],shard_id=P['shard_id'],request_rows_sha256=P['request_rows_sha256'],rows=rows,read_bytes=READ)
elif P['action']=='export_ranges':
 root=source(P['source']);assert 0<=sum(part['bytes'] for part in P['parts'])<=8*2**20
 for part in P['parts']:
  row=part['row'];path=original_path(root,row['path']);before=ident(path);offset=part['offset'];left=part['bytes']
  assert before==row['identity'] and before[2]==row['bytes'] and row['full_server_hash_verified'] and row['missing_original_exported']
  assert 0<=offset<=row['bytes'] and 0<=left<=8*2**20 and offset+left<=row['bytes']
  if offset==0:emit('FILE',**row)
  with path.open('rb') as stream:
   stream.seek(offset)
   while left:
    guard();block=stream.read(min(2**20,left));assert block,'Truncated range'
    READ+=len(block);assert READ<=P['work_bytes_upper']
    target=START+READ/(4*2**20)
    while time.monotonic()<target:time.sleep(min(.05,target-time.monotonic()));guard()
    encoded=gzip.compress(block,compresslevel=3,mtime=0)
    emit('DATA',sha256=row['sha256'],offset=offset,codec='gzip',raw_chunk_bytes=len(block),raw_chunk_sha256=hashlib.sha256(block).hexdigest(),gzip_chunk_sha256=hashlib.sha256(encoded).hexdigest(),data=base64.b64encode(encoded).decode())
    offset+=len(block);left-=len(block)
  assert ident(path)==before,'Original changed during range export'
  emit('RANGE_END',sha256=row['sha256'],offset=offset,identity=before)
  if offset==row['bytes']:emit('FILE_END',sha256=row['sha256'],bytes=row['bytes'])
 emit('EXPORT_COMPLETE',read_bytes=READ)
else:raise ValueError('Only metadata census/full SHA/bounded byte export roles')
emit('TERMINAL',exitcode=0,nonce=P['nonce'],pid=pid,start_ticks=ticks,server_files_written=0,read_bytes=READ,wall_seconds=time.monotonic()-START)
