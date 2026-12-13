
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
