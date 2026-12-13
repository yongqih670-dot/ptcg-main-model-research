"""Finite actual-Linux CPU check in an owned isolated directory/systemd cgroup.

Direct user authority: recheck memory, finish21 checks and real environment
acceptance, 2026-11-06. This is a small CPU engineering job, not a scientific
controller or GPU job. No original lease/code/environment/state is modified.
"""
import base64,datetime,hashlib,json,subprocess,time,uuid
from pathlib import Path
ROOT=Path(__file__).resolve().parent
WORKER=r'''
import datetime,json,os,pathlib,resource,signal,sys,time,unittest,types,subprocess
root=pathlib.Path(__file__).resolve().parent
ticket=json.loads((root.parent/'ticket.json').read_text())
if ticket['kind']!='framework_candidate_CPU_difference' or ticket['science_credit']!=0:raise ValueError('Engineering ticket differs')
cg=pathlib.Path('/sys/fs/cgroup')/pathlib.Path(pathlib.Path('/proc/self/cgroup').read_text().strip().split('::')[-1]).relative_to('/')
live_limits={n:(cg/n).read_text().strip() if (cg/n).exists() else None for n in ('memory.max','cpu.max','cpuset.cpus.effective','pids.max')}
if int(live_limits['memory.max'])!=2*2**30 or live_limits['cpu.max'].split()[0]=='max' or int(live_limits['cpu.max'].split()[0])>int(live_limits['cpu.max'].split()[1]):raise ValueError('Actual CPU/RAM cgroup limits differ')
live=subprocess.run(['systemctl','--user','show',ticket['unit'],'--property=InvocationID,MainPID,MemoryMax,CPUQuotaPerSecUSec,RuntimeMaxUSec,AllowedCPUs'],capture_output=True,text=True,timeout=5)
live_properties=dict(s.split('=',1) for s in live.stdout.splitlines() if '=' in s)
if live_properties.get('MainPID')!=str(os.getpid()) or live_properties.get('InvocationID')!=os.environ.get('INVOCATION_ID'):raise ValueError('Actual service invocation identity differs')
os.environ['CUDA_VISIBLE_DEVICES']=''
for key in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[key]='1'
core=ticket['CPU_affinity'];os.sched_setaffinity(0,{core})
out=root/'reports/actual-linux';out.mkdir(parents=True)
scratch=out/'scratch';scratch.mkdir();os.environ['TMPDIR']=str(scratch)
os.environ['CANDIDATE_FIXTURE_ROOT']=str(out)
sys.path.insert(0,str(root/'tests'))
import numpy as np
import torch
torch.set_num_threads(1);torch.set_num_interop_threads(1)
assert torch.get_num_threads()==1 and torch.get_num_interop_threads()==1 and not torch.cuda.is_available()
start=time.monotonic();rows=[]
def alarm(signum,frame):raise TimeoutError('Actual Linux single-check60s wall limit')
signal.signal(signal.SIGALRM,alarm)
class Result(unittest.TextTestResult):
 def startTest(self,test):
  self.started=time.monotonic();signal.setitimer(signal.ITIMER_REAL,60);super().startTest(test)
 def stopTest(self,test):
  signal.setitimer(signal.ITIMER_REAL,0)
  status='FAIL' if any(t is test for t,_ in self.errors+self.failures) else 'PASS'
  if any(t is test for t,_ in self.skipped):status='SKIP'
  row={'test':test.id(),'status':status,'wall_seconds':time.monotonic()-self.started,
       'max_RSS_bytes':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024,'affinity':sorted(os.sched_getaffinity(0))}
  rows.append(row);(out/'results.json').write_text(json.dumps(rows,indent=2));super().stopTest(test)
suite=unittest.defaultTestLoader.discover(str(root/'tests'),pattern='test_*.py')
result=unittest.TextTestRunner(verbosity=2,resultclass=Result).run(suite)
sys.path.insert(0,str(root));from case_guard import run_case
pidfile=out/'guard-grandchild.json'
code='import json,pathlib,subprocess,sys,time,os; p=subprocess.Popen([sys.executable,"-B","-c","import time;time.sleep(30)"]); pathlib.Path('+repr(str(pidfile))+').write_text(json.dumps({"pid":p.pid})); time.sleep(30)'
guard_started=time.monotonic()
try:run_case([sys.executable,'-I','-B','-c',code],deadline_unix=time.time()+10,maximum_seconds=.5)
except subprocess.TimeoutExpired:pass
else:raise RuntimeError('Owned child timeout did not fire')
grand=json.loads(pidfile.read_text());stat=pathlib.Path('/proc')/str(grand['pid'])/'stat'
if stat.exists() and stat.read_text().rsplit(')',1)[1].split()[0]!='Z':raise RuntimeError('Owned descendant remained running after timeout')
guard_result={'status':'PASS','scope':'actual fresh Linux process group and descendant, no GPU','seconds':time.monotonic()-guard_started,'maximum_future_GPU_case_seconds':60,'descendant_not_running':True}
from capacity_guard import check
G=2**30
check(100*G,100*G,10*G,240*G,40*G,20*G)
try:check(150*G,90*G,G,240*G,40*G,20*G)
except OSError:pass
else:raise RuntimeError('Retained-root capacity overflow was accepted')
try:check(100*G,100*G,G,240*G,20*G,20*G)
except OSError:pass
else:raise RuntimeError('Physical free reserve was weakened')
report={'status':'PASS' if result.wasSuccessful() else 'FAIL','tests':rows,'wall_seconds':time.monotonic()-start,
 'Torch':torch.__version__,'NumPy':np.__version__,'python':sys.version,'python_executable':sys.executable,
 'CPU_affinity':sorted(os.sched_getaffinity(0)),'Torch_threads':torch.get_num_threads(),'GPU_visible':os.environ['CUDA_VISIBLE_DEVICES'],
 'max_RSS_bytes':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024,'science_credit':0,'GPU_job_seconds':0,
 'live_cgroup_limits':live_limits,'live_service_properties':live_properties,'cgroup_memory_peak_bytes':int((cg/'memory.peak').read_text()),'case_guard_result':guard_result,'retained_capacity_negative_checks':'PASS'}
(out/'summary.json').write_text(json.dumps(report,indent=2))
raise SystemExit(0 if result.wasSuccessful() else 1)
'''
REMOTE=r'''
import base64,hashlib,json,os,pathlib,shutil,subprocess,sys,time
P=json.loads(sys.stdin.read(3*2**20));root=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3')
if root.is_symlink() or root.resolve()!=root or root.stat().st_uid!=os.getuid() or root.stat().st_mode&0o077:raise ValueError('Owned root differs')
marker=root/'.ptcg-owner.json';owner=json.loads(marker.read_text())
if owner!={'project_id':P['project_id'],'uid':os.getuid(),'root':str(root)}:raise ValueError('Owner binding differs')
if len(P['files'])>160 or sum(f['bytes'] for f in P['files'])>2*2**20:raise ValueError('Packet bound')
if shutil.disk_usage(root).free<20*2**30+4*2**20:raise ValueError('Physical free reserve')
mem={s.split(':')[0]:int(s.split()[1])*1024 for s in pathlib.Path('/proc/meminfo').read_text().splitlines() if s.startswith(('MemTotal:','MemAvailable:'))}
if mem['MemAvailable']<8*2**30:raise ValueError('Available RAM reserve')
# Full metadata count only inside the already-owned project. No payload reads.
used=0
for d,dirs,files in os.walk(root,followlinks=False):
 for n in dirs+files:
  q=pathlib.Path(d)/n
  try:
   if q.is_symlink() or q.is_file():used+=q.lstat().st_size
  except FileNotFoundError:pass
writable_used=used;retained=pathlib.Path('/srv/storage1/project_user/ptcg-hybrid-v3')
if retained.is_symlink() or retained.resolve()!=retained or retained.stat().st_uid!=os.getuid():raise ValueError('Retained readonly project owner/path differs')
old_owner=json.loads((retained/'.ptcg-owner.json').read_text())
if old_owner.get('project_id')!=P['project_id'] or old_owner.get('uid')!=os.getuid() or old_owner.get('root')!=str(retained):raise ValueError('Retained project identity differs')
retained_bytes=0
for d,dirs,files in os.walk(retained,followlinks=False):
 for n in dirs+files:
  q=pathlib.Path(d)/n
  try:
   if q.is_symlink() or q.is_file():retained_bytes+=q.lstat().st_size
  except FileNotFoundError:pass
guard_file=next(f for f in P['files'] if f['path']=='capacity_guard.py');guard_data=base64.b64decode(guard_file['base64'],validate=True)
if hashlib.sha256(guard_data).hexdigest()!=guard_file['sha256']:raise ValueError('Capacity guard source differs')
guard_namespace={};exec(compile(guard_data,'capacity_guard.py','exec'),guard_namespace)
guard_namespace['check'](writable_used,retained_bytes,4*2**20,240*2**30,shutil.disk_usage(root).free,20*2**30)
used=writable_used+retained_bytes
case=root/'engineering'/P['case'];case.mkdir(mode=0o700);packet=case/'packet';packet.mkdir()
for item in P['files']:
 relative=pathlib.PurePosixPath(item['path'])
 if relative.is_absolute() or '..' in relative.parts:raise ValueError('Packet path escaped')
 data=base64.b64decode(item['base64'],validate=True)
 if len(data)!=item['bytes'] or hashlib.sha256(data).hexdigest()!=item['sha256']:raise ValueError('Source packet differs')
 target=packet/relative;target.parent.mkdir(parents=True,exist_ok=True)
 with target.open('xb') as f:f.write(data);f.flush();os.fsync(f.fileno())
core=min(os.sched_getaffinity(0));unit='ptcg-candidate-cpu-'+P['suffix']+'.service'
ticket={'schema':1,'kind':'framework_candidate_CPU_difference','run_id':P['case'],'project_root':str(root),
 'project_id':owner['project_id'],'unit':unit,'science_credit':0,'GPU_jobs':0,'CPU_affinity':core,
 'memory_max_bytes':2*2**30,'CPU_quota_percent':100,'maximum_wall_seconds':300,'per_check_seconds':60,
 'started_unix':time.time(),'deadline_unix':time.time()+300,'source_manifest_sha256':P['manifest_sha256'],
 'direct_user_authority':P['authority'],'scientific_controller_unchanged':True,'attempt':1}
with (case/'ticket.json').open('x') as f:json.dump(ticket,f,indent=2);f.flush();os.fsync(f.fileno())
python=root/'.venv/bin/python'
if not python.is_file() or not python.resolve().is_file():raise ValueError('Existing isolated server Python absent')
command=['systemd-run','--user','--unit='+unit,'--wait','--pipe','--quiet','--property=Type=exec',
 '--property=CPUQuota=100%','--property=AllowedCPUs='+str(core),'--property=MemoryMax=2147483648',
 '--property=TasksMax=64','--property=RuntimeMaxSec=300','--property=TimeoutStopSec=5','--property=KillMode=control-group',
 '--property=SendSIGKILL=yes','--property=NoNewPrivileges=yes','--setenv=CUDA_VISIBLE_DEVICES=',
 '--setenv=OMP_NUM_THREADS=1','--setenv=MKL_NUM_THREADS=1','--setenv=OPENBLAS_NUM_THREADS=1',
 str(python),'-I','-B',str(packet/'worker_linux.py')]
started=time.monotonic()
try:result=subprocess.run(command,capture_output=True,text=True,timeout=320,check=False)
except subprocess.TimeoutExpired:
 # Only the unique unit named in this new immutable ticket. RuntimeMaxSec
 # independently enforces its hard stop even if the SSH channel is lost.
 subprocess.run(['systemctl','--user','kill','--kill-who=all','--signal=KILL',unit],capture_output=True,timeout=5)
 raise
props=subprocess.run(['systemctl','--user','show',unit,'--property=MainPID,ActiveState,SubState,Result,ExecMainStatus,InvocationID,ControlGroup,MemoryMax,MemoryPeak,CPUQuotaPerSecUSec,AllowedCPUs'],capture_output=True,text=True,timeout=5)
properties=dict(s.split('=',1) for s in props.stdout.splitlines() if '=' in s)
summary=packet/'reports/actual-linux/summary.json'
report={'returncode':result.returncode,'wall_seconds':time.monotonic()-started,'ticket':ticket,'properties':properties,
 'summary':json.loads(summary.read_text()) if summary.exists() else None,
 'stderr':result.stderr[-65536:],'stdout':result.stdout[-8192:],'capacity_before_bytes':used,'writable_capacity_bytes':writable_used,'retained_readonly_capacity_bytes':retained_bytes,'host_memory':mem,
 'no_science_state_or_old_lease_changed':True,'server_case_directory':str(case)}
if properties.get('MainPID')!='0':raise RuntimeError('Engineering unit did not reach terminal PID0')
with (case/'actual-result.json').open('x') as f:json.dump(report,f,indent=2);f.flush();os.fsync(f.fileno())
print(json.dumps(report))
'''
def main():
 suffix=uuid.uuid4().hex[:10];case='tr17-candidate-v3-cpu-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+suffix
 output=ROOT/'reports'/case;output.mkdir(parents=True)
 files=[]
 for folder in ('baseline','candidate','tests','interfaces','benchmarks'):
  for p in sorted((ROOT/folder).rglob('*.py')):
   data=p.read_bytes();files.append({'path':p.relative_to(ROOT).as_posix(),'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data),'base64':base64.b64encode(data).decode()})
 for name,data in [('instrumentation.py',(ROOT/'instrumentation.py').read_bytes()),('worker_linux.py',WORKER.encode()),('case_guard.py',(ROOT/'case_guard.py').read_bytes()),('capacity_guard.py',(ROOT/'capacity_guard.py').read_bytes())]:
  files.append({'path':name,'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data),'base64':base64.b64encode(data).decode()})
 manifest=[{k:v for k,v in f.items() if k!='base64'} for f in files]
 packet={'case':case,'suffix':suffix,'files':files,'manifest_sha256':hashlib.sha256(json.dumps(manifest,sort_keys=True).encode()).hexdigest(),
 'project_id':'00000000-0000-0000-0000-4000ec5b6d9f','authority':'2026-11-06 direct user: RAM restored checks and actual environment acceptance; finite CPU-only engineering, no science/controller transfer.'}
 (output/'source-manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
 bootstrap='import base64;exec(base64.b64decode('+repr(base64.b64encode(REMOTE.encode()).decode())+'))'
 import shlex
 command=['ssh','-T','-i',r'C:/Users/project_user\.ssh\project_key','-p','22022','-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=10',
          'project_user@192.0.2.1','/usr/bin/python3','-B','-c',shlex.quote(bootstrap)]
 started=time.monotonic();result=subprocess.run(command,input=json.dumps(packet),capture_output=True,text=True,timeout=360,check=False)
 (output/'stdout.json').write_text(result.stdout,encoding='utf-8');(output/'stderr.log').write_text(result.stderr,encoding='utf-8')
 receipt={'aggregation_id':case,'at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'exit_code':result.returncode,
 'local_wrapper_wall_seconds':time.monotonic()-started,'GPU_seconds':0,'science_credit':0,'source_manifest_sha256':packet['manifest_sha256']}
 (output/'receipt.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
 print(json.dumps(receipt))
 if result.returncode:raise SystemExit(result.returncode)
 d=json.loads(result.stdout);s=d.get('summary') or {};print(json.dumps({'remote_returncode':d['returncode'],'status':s.get('status'),'tests':len(s.get('tests',[])),
 'remote_wall_seconds':d['wall_seconds'],'Torch':s.get('Torch'),'NumPy':s.get('NumPy'),'max_RSS_bytes':s.get('max_RSS_bytes'),'properties':d['properties'],'output':str(output)}))
 if d['returncode'] or s.get('status')!='PASS':raise SystemExit(2)
if __name__=='__main__':main()
