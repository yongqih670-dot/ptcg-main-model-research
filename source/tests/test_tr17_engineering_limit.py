import unittest
from unittest.mock import patch

from ptcg_lab.tr17_scope import limits


class ProspectiveEngineeringLimit(unittest.TestCase):
    def evaluate(self, cap, *, amended=False, engineering=True, kind='gpu'):
        phase = {'GPU_hours_max':72, 'CPU_hours_max':24, 'combined_hours_max':96,
                 'baseline_budget_used':{'gpu_job_wall_hours':0, 'cpu_job_wall_hours':0}}
        if amended:
            phase['GPU_engineering_job_seconds_max'] = 5400
        state = {'budget_used':{'gpu_job_wall_hours':1, 'cpu_job_wall_hours':1}}
        with patch('ptcg_lab.tr17_scope.validate', return_value=phase):
            return limits('.', {'engineering_only':engineering, 'training_wall_seconds':cap},
                          kind, state=state)

    def test_new_5400_ticket_requires_explicit_forward_phase_amendment(self):
        self.assertEqual(self.evaluate(3600)['job_seconds_max'],3600)
        with self.assertRaises(ValueError):
            self.evaluate(5400)
        self.assertEqual(self.evaluate(5400, amended=True)['job_seconds_max'],5400)

    def test_other_boundaries_and_nonfinite_limits_remain_rejected(self):
        for cap in (5401, float('inf'), float('nan'), 0, -1):
            with self.subTest(cap=cap), self.assertRaises(ValueError):
                self.evaluate(cap, amended=True)
        with self.assertRaises(ValueError):
            self.evaluate(1801, amended=True, kind='cpu')
        self.assertEqual(self.evaluate(28800, amended=True, engineering=False)['job_seconds_max'],28800)
        with self.assertRaises(ValueError):
            self.evaluate(28801, amended=True, engineering=False)


if __name__ == '__main__':
    unittest.main()
