import hashlib,unittest
from pathlib import Path
import numpy as np
from ptcg_lab.io import read_json
from ptcg_lab.nt1_evaluate import keep_replay,policy_seeds,series_config
from ptcg_lab.nt1_analysis import comparison

class EvaluationContract(unittest.TestCase):
 def test_exact_frozen_rows_seats_and_replay_counts(self):
  p=read_json(Path('research/proposals/NT1_TR17B_tactical_20261109/protocol.json'));totals={role:0 for role in ['C','D0','D1']};replays=0
  for cell in p['cells']:
   totals[cell['role']]+=cell['series_count'];self.assertEqual(cell['seat_counts'],[cell['series_count']//2]*2)
   for i in range(cell['series_count']):
    c={'_NT1_cell_series_index':i,'NT1_eval_purpose':cell['purpose']}
    replays+=keep_replay(c,{'result':'loss'})
  self.assertEqual(totals,{'C':8050,'D0':8050,'D1':8050});self.assertEqual(replays,930)
 def test_literal_seed_derivation_uses_cell_physical_seat_and_within_seat_index(self):
  cfg={'forward_phase':'NT1','policy_seed':2026110901,'NT1_frozen_policy_seed_rule':True,'series_count':8,'matchups':[{'cell_id':'NT1-C-panel-a','series_count':4},{'cell_id':'NT1-C-panel-b','series_count':4}]}
  c=series_config(cfg,7);self.assertEqual(c['_NT1_cell_series_index'],3)
  expected=[int.from_bytes(hashlib.sha256(f'NT1|2026110901|NT1-C-panel-b|{seat}|1'.encode()).digest()[:4],'big') for seat in [0,1]]
  self.assertEqual(policy_seeds(c,7),expected)
 def test_complete_BO3_bootstrap_counts_draws_half_and_preserves_strata(self):
  a={('x',0):[1.,1.],('y',1):[.5,.5]};b={('x',0):[0.,0.],('y',1):[.5,.5]}
  result=comparison(a,b,np.random.default_rng(2026110902))
  self.assertEqual(result['point_delta'],.5);self.assertEqual(result['ci95'],[.5,.5]);self.assertEqual(result['bootstrap_samples'],20000)
 def test_anomaly_capture_is_independent_of_normal_replay_cutoff(self):
  cfg={'_NT1_cell_series_index':799,'NT1_eval_purpose':'primary_panel'}
  self.assertFalse(keep_replay(cfg,{'result':'win'}));self.assertTrue(keep_replay(cfg,{'result':'error'}));self.assertTrue(keep_replay(cfg,{'result':'win','internal_random_fallback_count':1}))

if __name__=='__main__':unittest.main()
