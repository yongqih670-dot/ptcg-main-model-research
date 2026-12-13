
import datetime,json,os,pathlib,resource,signal,sys,time,unittest,types
root=pathlib.Path(__file__).resolve().parent
ticket=json.loads((root.parent/'ticket.json').read_text())
if ticket['kind']!='framework_candidate_CPU_difference' or ticket['science_credit']!=0:raise ValueError('Engineering ticket differs')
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
report={'status':'PASS' if result.wasSuccessful() else 'FAIL','tests':rows,'wall_seconds':time.monotonic()-start,
 'Torch':torch.__version__,'NumPy':np.__version__,'python':sys.version,'python_executable':sys.executable,
 'CPU_affinity':sorted(os.sched_getaffinity(0)),'Torch_threads':torch.get_num_threads(),'GPU_visible':os.environ['CUDA_VISIBLE_DEVICES'],
 'max_RSS_bytes':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024,'science_credit':0,'GPU_job_seconds':0}
(out/'summary.json').write_text(json.dumps(report,indent=2))
raise SystemExit(0 if result.wasSuccessful() else 1)
