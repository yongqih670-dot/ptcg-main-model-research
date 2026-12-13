import unittest
import numpy as np
from ptcg_lab.tr17_analysis import comparison

class FrozenStratifiedInference(unittest.TestCase):
 def test_equal_stratum_weight_includes_draws_and_is_not_pooled_by_size(self):
  left={('x',0):[1.]*100,('y',1):[.5]*2};right={('x',0):[0.]*100,('y',1):[.5]*2}
  result=comparison(left,right,np.random.default_rng(2026110401))
  self.assertEqual(result['point_delta'],.5)
  self.assertEqual(result['ci95'],[.5,.5]);self.assertEqual(result['bootstrap_samples'],20000)
 def test_reproducible_independent_resampling_and_invalid_scores_rejected(self):
  a={('x',0):[0.,.5,1.]};b={('x',0):[0.,0.,1.]}
  self.assertEqual(comparison(a,b,np.random.default_rng(4)),comparison(a,b,np.random.default_rng(4)))
  with self.assertRaises(ValueError):comparison({('x',0):[2.]},b,np.random.default_rng(4))
  with self.assertRaises(ValueError):comparison(a,{('y',0):[0.]},np.random.default_rng(4))

if __name__=='__main__':unittest.main()
