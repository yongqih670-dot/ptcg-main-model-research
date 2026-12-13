import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from ptcg_lab.io import atomic_json, read_json
from ptcg_lab.pb1_scope import AUTH, CONTROLLER
from ptcg_lab.pb1_support import charge_controller_overhead


class PreparationCharge(unittest.TestCase):
    def test_waiting_child_wall_is_excluded_and_overhead_charged_exactly_once(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            state = {'controller_thread_id': CONTROLLER, 'active_job': None, 'active_run_id': None,
                'budget_used': {'cpu_job_wall_hours': 2.}, 'forward_phases': {'PB1': {
                    'CPU_seconds_charged': 3600., 'baseline_budget_used': {'cpu_job_wall_hours': 1.}}}}
            atomic_json(root/'research/autonomy/state.json', state)
            atomic_json(root/'research/autonomy/latest-continuation.json', {'PB1': {}})
            run = root/'runs/case'
            # Total1000 seconds,900 gross child seconds (whether execution or
            # verified resource waiting): exactly100 local preparation seconds.
            with patch('ptcg_lab.pb1_support.time.monotonic', return_value=2000.):
                charge_controller_overhead(root, {'forward_phase': 'PB1', 'PB1_authorization': AUTH}, 1000., 900., run)
                saved = read_json(root/'research/autonomy/state.json')
                self.assertAlmostEqual(saved['budget_used']['cpu_job_wall_hours'], 2.+100/3600)
                self.assertAlmostEqual(saved['forward_phases']['PB1']['CPU_seconds_charged'], 3700.)
                with self.assertRaisesRegex(ValueError, 'append-only'):
                    charge_controller_overhead(root, {'forward_phase': 'PB1', 'PB1_authorization': AUTH}, 1000., 900., run)
                self.assertEqual(read_json(root/'research/autonomy/state.json'), saved)

    def test_unreconciled_active_identity_is_preserved(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            state = {'controller_thread_id': CONTROLLER, 'active_job': {'run_id': 'live'}}
            atomic_json(root/'research/autonomy/state.json', state)
            charge_controller_overhead(root, {'forward_phase': 'PB1', 'PB1_authorization': AUTH}, time.monotonic(), 0.)
            self.assertEqual(read_json(root/'research/autonomy/state.json'), state)


if __name__ == '__main__':
    unittest.main()
