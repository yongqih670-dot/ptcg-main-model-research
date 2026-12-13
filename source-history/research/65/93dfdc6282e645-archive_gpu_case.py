"""Missing-only new engineering archive. Streamed full raw SHA verification.

No original scientific models/runs are copied. Only the new synthetic CUDA
engineering case is retained locally and on server. Read rate4MiB/s; one CPU.
"""
import base64,datetime,hashlib,json,os,shlex,subprocess,tarfile,time
from pathlib import Path
import psutil
ROOT=Path(__file__).resolve().parent;PROJECT=ROOT.parents[4]
REMOTE=r'''
import ctypes,hashlib,io,json,os,pathlib,resource,signal,sys,tarfile,time
signal.alarm(580);resource.setrlimit(resource.RLIMIT_CPU,(300,300));resource.setrlimit(resource.RLIMIT_AS,(512*2**20,512*2**20))
ctypes.CDLL(None).prctl(1,9);os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
project=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3');root=project/'engineering'/CASE
if root.is_symlink() or root.resolve()!=root or not root.is_dir():raise ValueError('Owned engineering case unavailable')
owner=json.loads((project/'.ptcg-owner.json').read_text())
if owner.get('uid')!=os.getuid() or owner.get('root')!=str(project):raise ValueError('Project owner differs')
ticket=json.loads((root/'ticket.json').read_text())
if ticket['run_id']!=CASE or ticket['science_credit']!=0:raise ValueError('Own engineering ticket differs')
paths=sorted(p for p in root.rglob('*') if p.is_file())
if any(p.is_symlink() or p.stat().st_uid!=os.getuid() for p in paths):raise ValueError('Unowned/linked archive path')
total=sum(p.stat().st_size for p in paths)
if total>256*2**20:raise ValueError('Engineering archive exceeds original256MiB preparation envelope: '+str(total))
started=time.monotonic();read_bytes=0
def pace(n):
 global read_bytes
 read_bytes+=n;delay=read_bytes/(4*2**20)-(time.monotonic()-started)
 if delay>0:time.sleep(delay)
class Paced:
 def __init__(self,f):self.f=f
 def read(self,n=-1):
  data=self.f.read(n);pace(len(data));return data
manifest=[]
with tarfile.open(fileobj=sys.stdout.buffer,mode='w|gz',dereference=True) as tar:
 for path in paths:
  before=path.stat();h=hashlib.sha256()
  with path.open('rb') as f:
   while data:=f.read(2**20):h.update(data);pace(len(data))
  info=tar.gettarinfo(str(path),arcname=path.relative_to(root).as_posix())
  if not info.isfile():raise ValueError('Only immutable regular files may export')
  with path.open('rb') as f:tar.addfile(info,Paced(f))
  after=path.stat()
  if (before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns,before.st_ctime_ns)!=(after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns,after.st_ctime_ns):raise ValueError('Source changed during archive')
  manifest.append({'path':path.relative_to(root).as_posix(),'bytes':before.st_size,'sha256':h.hexdigest()})
 data=json.dumps({'case':CASE,'files':manifest,'total_raw_bytes':total,'read_bytes':read_bytes,'read_rate_max':4*2**20,'wall_seconds':time.monotonic()-started,'science_credit':0}).encode()
 info=tarfile.TarInfo('EXPORT_MANIFEST.json');info.size=len(data);tar.addfile(info,io.BytesIO(data))
'''
def main():
 case_path=sorted((ROOT/'reports').glob('tr17-candidate-v3-gpu-*'))[-1];case=case_path.name
 report=json.loads((case_path/'stdout.json').read_text('utf-8'))
 if report['summary']['status']!='PASS' or report['properties'].get('MainPID')!='0':raise ValueError('Only completed verified engineering case may archive')
 attempt=1+len(list(case_path.glob('archive-attempt-*')))
 attempt_dir=case_path/f'archive-attempt-{attempt:03d}';attempt_dir.mkdir()
 archive=attempt_dir/'full-engineering-bundle.tar.gz'
 state=json.loads((PROJECT/'research/autonomy/state.json').read_text('utf-8-sig'))
 if state.get('active_job') or state.get('active_run_id'):raise RuntimeError('Another heavy task active; preserve server data and do not compete')
 lock=PROJECT/'research/autonomy/job.lock';owner={'pid':os.getpid(),'created':psutil.Process().create_time(),'at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'kind':'isolated_engineering_archive','case':case}
 with lock.open('x',encoding='utf-8') as f:json.dump(owner,f);f.flush();os.fsync(f.fileno())
 started=time.monotonic();receipt={'case':case,'aggregation_id':case+'-full-archive-attempt-'+str(attempt),'science_credit':0,'GPU_seconds':0}
 try:
  script=REMOTE.replace('CASE',repr(case));bootstrap='import base64;exec(base64.b64decode('+repr(base64.b64encode(script.encode()).decode())+'))'
  command=['ssh','-T','-i',r'C:/Users/project_user\.ssh\project_key','-p','22022','-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=10',
       'project_user@192.0.2.1','/usr/bin/python3','-B','-c',shlex.quote(bootstrap)]
  with archive.open('xb') as dst,(attempt_dir/'archive-stderr.log').open('wb') as err:
   result=subprocess.run(command,stdout=dst,stderr=err,timeout=600,check=False)
  receipt['exit_code']=result.returncode
  if result.returncode:raise RuntimeError('Archive failed; retain partial bytes/error evidence')
  actual={};expected=None
  with tarfile.open(archive,'r|gz') as tar:
   for member in tar:
    if not member.isfile() or Path(member.name).is_absolute() or '..' in Path(member.name).parts:raise ValueError('Archive unsafe/nonregular member')
    stream=tar.extractfile(member)
    if member.name=='EXPORT_MANIFEST.json':expected=json.load(stream);continue
    if member.name in actual:raise ValueError('Duplicate archive path')
    h=hashlib.sha256();size=0
    while data:=stream.read(2**20):h.update(data);size+=len(data)
    actual[member.name]={'path':member.name,'bytes':size,'sha256':h.hexdigest()}
  if expected is None or {r['path']:r for r in expected['files']}!=actual:raise ValueError('Independent full raw archive hashes differ')
  hasher=hashlib.sha256()
  with archive.open('rb') as f:
   while data:=f.read(2**20):hasher.update(data)
  receipt.update(status='PASS',bundle_sha256=hasher.hexdigest(),bundle_bytes=archive.stat().st_size,
    raw_bytes=expected['total_raw_bytes'],files=len(actual),independent_all_raw_SHA256=True,retained_on_server=True,
    server_read_rate_max_bytes_per_second=expected['read_rate_max'],server_export_wall_seconds=expected['wall_seconds'])
  (attempt_dir/'archive-file-manifest.json').write_text(json.dumps(expected,indent=2),encoding='utf-8')
 finally:
  receipt['CPU_wrapper_wall_seconds']=time.monotonic()-started
  (attempt_dir/'archive-receipt.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
  if lock.exists():
   row=json.loads(lock.read_text())
   if row.get('pid')==owner['pid'] and row.get('created')==owner['created']:lock.unlink()
 print(json.dumps(receipt))
if __name__=='__main__':main()
