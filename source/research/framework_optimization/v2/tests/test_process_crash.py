"""Actual process exit around atomic commit; no external processes signaled."""
from pathlib import Path
import os,subprocess,sys,tempfile,unittest
V2=Path(__file__).resolve().parents[1];ROOT=V2.parents[2]
sys.path[:0]=[str(ROOT),str(V2/'source')]
from fo_v2.durable import Capacity,Objects
from fo_v2.checkpoint import Checkpoints

CHILD='''
import os,sys,torch,random,numpy as np
from pathlib import Path
from fo_v2.durable import Capacity,Objects
from fo_v2.checkpoint import Checkpoints
r=Path(sys.argv[1]);stage=sys.argv[2];torch.set_num_threads(1)
c=Capacity(r,2**30,free_reserve=0);o=Objects(r,c,rate=None);p=Checkpoints(o,'crash-fixture',1)
if not p.model:p.publish_model(1,{'model':{'actor':torch.ones(3),'critic':torch.ones(2)},'optimizer':{'step':1}},maximum=2**20)
tail={'rng':{'python':random.getstate(),'numpy':np.random.get_state(),'torch':torch.get_rng_state(),'cuda':[]},'version':1,'trained_decisions':10,'next_series_id':1,'league':[],'pending':[]}
p.commit(tail,{k:tail[k] for k in ('version','trained_decisions','next_series_id')},maximum=2**20)
p.fault=lambda point:os._exit(23) if point==stage else None
tail['next_series_id']=2
p.commit(tail,{k:tail[k] for k in ('version','trained_decisions','next_series_id')},maximum=2**20)
'''

class ProcessCrashTests(unittest.TestCase):
    def case(self,stage,want):
        with tempfile.TemporaryDirectory() as d:
            env={**os.environ,'PYTHONPATH':str(V2/'source')+os.pathsep+str(ROOT)}
            result=subprocess.run([sys.executable,'-B','-c',CHILD,d,stage],env=env,capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,23,result.stderr)
            c=Capacity(d,2**30,free_reserve=0);o=Objects(d,c,rate=None)
            try:
                p=Checkpoints(o,'crash-fixture',1);value,_=p.restore();self.assertEqual(value['next_series_id'],want)
            finally:o.close()
    def test_hard_exit_before_atomic_manifest(self):self.case('before_index',1)
    def test_hard_exit_after_atomic_manifest(self):self.case('after_index',2)
