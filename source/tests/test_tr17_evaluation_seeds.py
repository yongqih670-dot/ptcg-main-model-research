import hashlib,unittest
from ptcg_lab.evaluate import series_config,policy_seeds

class FrozenTR17Seeds(unittest.TestCase):
 def test_cell_offsets_and_seat_formula_are_literal_and_old_rule_unchanged(self):
  config={'forward_phase':'TR17','policy_seed':2026110400,'TR17_frozen_policy_seed_rule':True,
   'series_count':400,'matchups':[{'cell_id':'B-panel-ppo','series_count':200},{'cell_id':'B-panel-tr01-ppo','series_count':200}]}
  cell=series_config(config,207)
  self.assertEqual(cell['_TR17_cell_series_index'],7)
  expected=[int.from_bytes(hashlib.sha256(f'TR17|2026110400|B-panel-tr01-ppo|{seat}|3'.encode()).digest()[:4],'big') for seat in (0,1)]
  self.assertEqual(policy_seeds(cell,207),expected)
  self.assertEqual(policy_seeds({'policy_seed':17},207),[431,432])
  self.assertNotEqual(policy_seeds(series_config(config,7),7),expected)

if __name__=='__main__':unittest.main()
