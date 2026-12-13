"""Same dynamic CPU checks on actual Linux, within the ticket unit."""
import json,os,sys,time,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import runtime as r
r.live();r.guard();os.environ['CUDA_VISIBLE_DEVICES']=''
for key in list(os.environ):
 if key.startswith('PTCG_'):os.environ.pop(key)
work=r.ROOT/'linux-checks';work.mkdir();os.environ['CANDIDATE_FIXTURE_ROOT']=str(work)
sys.path.insert(0,str(r.ROOT/'tests'))
import torch
torch.set_num_threads(1);torch.set_num_interop_threads(1)
rows=[]
class Result(unittest.TextTestResult):
 def startTest(self,test):self.started=time.monotonic();super().startTest(test)
 def stopTest(self,test):
  failed=any(t is test for t,_ in self.failures+self.errors)
  rows.append({'test':test.id(),'status':'FAIL' if failed else 'PASS','wall_seconds':time.monotonic()-self.started});super().stopTest(test)
suite=unittest.defaultTestLoader.discover(str(r.ROOT/'tests'),pattern='test_*.py')
result=unittest.TextTestRunner(verbosity=2,resultclass=Result).run(suite)
(work/'results.json').write_text(json.dumps({'passed':result.wasSuccessful(),'tests_run':result.testsRun,'rows':rows},indent=2))
raise SystemExit(0 if result.wasSuccessful() else 1)
