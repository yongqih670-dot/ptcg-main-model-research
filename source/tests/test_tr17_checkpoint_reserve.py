import json,random,tempfile,unittest
from pathlib import Path
import numpy as np
import torch
from ptcg_lab.tr17_checkpoint_reserve import CheckpointReserve
from ptcg_lab.framework_v2_checkpoint_cadence import Cadence
from ptcg_lab.framework_v2_training import NativeCheckpoints,semantic_digest
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.archive_state import initial_state
from ptcg_lab.io import atomic_json,sha256,read_json

class CheckpointReserveRegression(unittest.TestCase):
 def test_observed_failure_is_reproduced_and_new_reserve_schedules_earlier(self):
  duration=110.37825355306268;elapsed=834.0109736090526-duration
  self.assertGreater(elapsed+duration,800)
  budget=CheckpointReserve();budget.observe(81.88781976292375);budget.observe(2.5181019820738584)
  reserve=budget.estimate(138384784,32,False)
  clock=[0.];cadence=Cadence(clock=lambda:clock[0]);cadence.committed();clock[0]=550.
  self.assertTrue(cadence.must_checkpoint(10,reserve));clock[0]+=duration
  self.assertTrue(cadence.committed()['within_maximum_gap'])
 def test_fast_duplicate_saves_never_erase_slow_commit_history(self):
  budget=CheckpointReserve();budget.observe(110.37825355306268);before=budget.estimate(0,0,False)
  budget.observe(2.5);self.assertEqual(before,budget.estimate(0,0,False));self.assertGreater(before,240)
  self.assertGreater(budget.estimate(138384784,32,True),before)
  for value in [-1,float('nan'),float('inf')]:
   with self.assertRaises(ValueError):budget.observe(value)
 def test_reserve_uses_actual_durable_commit_callback_and_both_files_restore(self):
  with tempfile.TemporaryDirectory() as directory:
   output=Path(directory)/'cpu_recovery';output.mkdir();clock=[0.]
   prefix={'schema_version':1,'origin_run_id':output.name,'checkpoint':{'sha256':'a'*64,'version':0,'trained_decisions':0,'next_series_id':0},
    'consumed':[],'tail':[],'consumed_records_root':canonical_hash([]),'consumed_fixed_statistics':{},'full_fixed_statistics':{}}
   atomic_json(output/'archive-prefix.json',prefix);digest=sha256(output/'archive-prefix.json')
   spec={'prefix_path':'archive-prefix.json','prefix_sha256':digest,'initial_checkpoint_sha256':'a'*64}
   value={'model':{'weight':torch.tensor([1.])},'optimizer':{},'rng':{'python':random.getstate(),'numpy':np.random.get_state(),'torch':torch.get_rng_state(),'cuda':[]},
    'version':0,'trained_decisions':0,'next_series_id':0,'updates':[],'unique_PPO_trained_decisions':0,
    'archive_state':initial_state(prefix,digest),'archive_origin_prefix_sha256':digest}
   profile={'schema':'framework_v2_reliable_checkpoint_v1','maximum_reliable_commit_gap_seconds':800,'commit_reserve_seconds':60,'trigger_after_seconds':740,'semantics':'completed_commit_to_completed_commit'}
   backend=NativeCheckpoints(output,1,profile,capacity_root=output,hard_bytes=2**30);backend.cadence=Cadence(clock=lambda:clock[0])
   try:
    backend.save(value,spec,{'snapshots':[]},model_revision=0);clock[0]=650.
    original=backend.bridge.stage
    def delayed(*args,**kwargs):
     result=original(*args,**kwargs);clock[0]+=110.37825355306268;return result
    backend.bridge.stage=delayed;budget=CheckpointReserve()
    self.assertTrue(backend.cadence.must_checkpoint(10,budget.estimate(138384784,32,False)))
    backend.save(value,spec,{'snapshots':[]},model_revision=0)
    self.assertLessEqual(backend.cadence.gaps[-1],800)
    self.assertEqual(len(read_json(output/'recovery-v2.json')['points']),2)
    restored,_=backend.restore();expected=restored.pop('state_semantic_sha256')
    self.assertEqual(semantic_digest(restored),expected);self.assertEqual(restored['updates'],[])
   finally:backend.close()

if __name__=='__main__':unittest.main()
