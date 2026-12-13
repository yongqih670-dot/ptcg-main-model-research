import unittest
import numpy as np
from scripts.pb1_analyze_panel import compare,grouped


class WholeBO3Inference(unittest.TestCase):
    def spec(self):
        return {'bootstrap_complete_BO3_replicates':20000,'minimum_score_gain':.05,'confidence_level':.95,
            'paired_environment_claim':False,'bootstrap_seed':2026110905,'left_policy':'D','right_policy':'C',
            'opponent_weights':{'a':.5,'b':.5}}

    def test_known_whole_BO3_extremes_and_missing_physical_seat(self):
        groups={(policy,opp,seat):np.full(4,score,dtype=np.float64)
            for policy,score in [('D',1.),('C',0.)] for opp in ('a','b') for seat in (0,1)}
        value=compare(groups,self.spec())
        self.assertEqual(value['score_gain'],1.)
        self.assertEqual(value['95pct_complete_BO3_bootstrap_CI'],[1.,1.])
        self.assertEqual(value['classification'],'improved')
        groups.pop(('C','b',1))
        with self.assertRaises(ValueError):compare(groups,self.spec())

    def test_small_certain_gain_still_does_not_clear_frozen_effect_gate(self):
        groups={(policy,opp,seat):np.full(4,.5 if policy=='D' or opp=='a' else 0.,dtype=np.float64)
            for policy in ('D','C') for opp in ('a','b') for seat in (0,1)}
        spec={**self.spec(),'opponent_weights':{'a':.92,'b':.08}}
        result=compare(groups,spec)
        self.assertGreater(result['95pct_complete_BO3_bootstrap_CI'][0],0.)
        self.assertAlmostEqual(result['score_gain'],.04)
        self.assertEqual(result['classification'],'inconclusive')

    def test_partial_or_duplicate_series_cannot_be_counted(self):
        config={'series_count':2,'matchups':[{'cell_id':'D_a','candidate_id':'D','opponent_id':'a','series_count':2}]}
        row={'series_id':0,'cell_id':'D_a','candidate_seat':0,'result':'win','statuses':['DONE','DONE'],
             'policy_invalid_count':0,'internal_random_fallback_count':0}
        with self.assertRaises(ValueError):grouped(config,[row])
        with self.assertRaises(ValueError):grouped(config,[row,row])


if __name__=='__main__':unittest.main()
