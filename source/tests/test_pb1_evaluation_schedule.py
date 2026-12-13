import copy
import unittest
from scripts.pb1_evaluate import schedule,report


class EvaluationSchedule(unittest.TestCase):
    def setUp(self):
        self.config={'forward_phase':'PB1','PB1_role':'evaluation','job_kind':'evaluation',
            'workers':4,'PB1_evaluation_case':'fixed_fixture','policy_seed':2026110904,
            'series_count':10,'matchups':[{'cell_id':'candidate_vs_a','series_count':4},
                                         {'cell_id':'candidate_vs_b','series_count':6}]}

    def test_balanced_every_cell_and_deterministic_independent_cases(self):
        a=schedule(self.config)
        self.assertEqual(a,schedule(copy.deepcopy(self.config)))
        self.assertEqual(len({seed for row in a for seed in row['policy_seeds']}),20)
        for cell in self.config['matchups']:
            seats=[r['candidate_seat'] for r in a if r['cell_id']==cell['cell_id']]
            self.assertEqual(seats.count(0),seats.count(1))
        other=schedule({**self.config,'PB1_evaluation_case':'other_fixed_case'})
        self.assertNotEqual([r['policy_seeds'] for r in a],[r['policy_seeds'] for r in other])

    def test_odd_cells_cannot_hide_behind_even_panel_total(self):
        bad={**self.config,'matchups':[{'cell_id':'a','series_count':3},{'cell_id':'b','series_count':7}]}
        with self.assertRaises(ValueError):schedule(bad)

    def test_recovered_rows_cannot_move_between_cells_or_seats(self):
        records=schedule(self.config)
        for bad in ({'series_id':0,'cell_id':'candidate_vs_b','candidate_seat':0},
                    {'series_id':0,'cell_id':'candidate_vs_a','candidate_seat':1}):
            with self.subTest(bad=bad),self.assertRaises(ValueError):report(self.config,[bad],records)
        duplicate={'series_id':0,'cell_id':'candidate_vs_a','candidate_seat':0}
        with self.assertRaises(ValueError):report(self.config,[duplicate,duplicate],records)


if __name__=='__main__':unittest.main()
