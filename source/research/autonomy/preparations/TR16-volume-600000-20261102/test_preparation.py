"""Focused checks for real quota/space failure modes; no training or disk writes."""
from copy import deepcopy
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT))
from admission import forecast
from ptcg_lab import server_workspace
from ptcg_lab import storage_profile as live_storage


def load(name):
    return json.loads((HERE / name).read_text(encoding='utf-8'))


class PreparationTests(unittest.TestCase):
    def setUp(self):
        self.plan = load('STAGE_PLAN.json')
        self.capacity = load('CAPACITY_INVENTORY.json')
        self.used = deepcopy(self.plan['baseline_budget_used'])

    def calculate(self, segments=()):
        return forecast(self.plan, self.used, self.capacity, segments, 120)

    def segment(self, seconds=24588.641, waiting=0):
        return {'run_id': 'hypothetical_verified_segment_not_a_real_run',
                'actual_unique': 507267, 'counted_execution_seconds': seconds,
                'wall_seconds': seconds + waiting, 'verified_shared_wait_seconds': waiting,
                'waiting_identity_verified': True, 'terminal_verified': True,
                'complete_archive_ACK': True, 'two_recovery_points_verified': True}

    def test_reference_and_fixed_endpoint(self):
        x = self.calculate()
        self.assertEqual(self.plan['absolute_target'], 1007152)
        self.assertEqual(self.plan['research_raw']['project_max_prepared'], 55 + 6 + 3 + 6)
        self.assertAlmostEqual(x['predicted_remaining_train_GPU_hours'], 40.93399423995739)
        self.assertTrue(x['compute_forecast_fits'] and x['raw_forecast_fits'] and x['next_segment_capacity_forecast_fits'])
        self.assertFalse(x['training_authorized'])

    def test_slow_measurement_blocks_next_segment(self):
        row = self.segment(seconds=28800)
        row['actual_unique'] = 457152
        self.used['gpu_job_wall_hours'] += 8
        self.used['executed_research_experiments'] += 1
        x = self.calculate([row])
        self.assertFalse(x['compute_forecast_fits'])
        self.assertFalse(x['raw_forecast_fits'])

    def test_verified_wait_does_not_reduce_throughput(self):
        row = self.segment(waiting=30000)
        x = self.calculate([row])
        self.assertAlmostEqual(x['effective_unique_per_net_job_second'], 100115 / 24588.641)
        row['waiting_identity_verified'] = False
        with self.assertRaises(ValueError):
            self.calculate([row])

    def test_fixed_safety_window_still_applies(self):
        row = self.segment(waiting=86400)
        with self.assertRaises(ValueError):
            self.calculate([row])

    def test_failed_raw_keeps_debit_and_final_reserve(self):
        self.used['executed_research_experiments'] += 1
        self.assertFalse(self.calculate()['raw_forecast_fits'])
        self.assertEqual(self.calculate()['ordinary_raw_remaining_under_prepared_policy'], 8)

    def test_actual_physical_free_overrides_raised_cap(self):
        self.capacity['local_physical_free_GiB'] = 31
        self.assertFalse(self.calculate()['next_segment_capacity_forecast_fits'])
        self.capacity['local_physical_free_GiB'] = 140
        self.capacity['server']['physical_free_bytes'] = 35 * 2**30
        self.assertFalse(self.calculate()['next_segment_capacity_forecast_fits'])

    def test_retained_HDD1_cannot_be_omitted(self):
        self.capacity['server']['project_logical_bytes'] = {'HDD2': 175 * 2**30, 'retained_HDD1': 10 * 2**30}
        self.assertFalse(self.calculate()['next_segment_capacity_forecast_fits'])

    def test_charge_regression_and_duplicate_receipts_rejected(self):
        self.used['cpu_job_wall_hours'] -= 1
        with self.assertRaises(ValueError):
            self.calculate()
        self.used = deepcopy(self.plan['baseline_budget_used'])
        with self.assertRaises(ValueError):
            self.calculate([self.segment(), self.segment()])

    def test_incomplete_recovery_cannot_support_forecast(self):
        row = self.segment()
        row['complete_archive_ACK'] = False
        with self.assertRaises(ValueError):
            self.calculate([row])

    def test_preparation_did_not_change_controller_or_live_code(self):
        for name, actual in [('policy.json', ROOT / 'research/autonomy/policy.json'),
                             ('state.json', ROOT / 'research/autonomy/state.json'),
                             ('CURRENT_GOAL.md', ROOT / 'research/autonomy/CURRENT_GOAL.md'),
                             ('storage_profile.py', ROOT / 'ptcg_lab/storage_profile.py')]:
            self.assertEqual((HERE / 'before' / name).read_bytes(), actual.read_bytes())

    def test_future_storage_profile_and_legacy_limits(self):
        namespace = {'__name__': 'prepared_storage', '__file__': str(HERE / 'storage_profile.prepared.py')}
        exec(compile((HERE / 'storage_profile.prepared.py').read_text(), 'prepared_storage', 'exec'), namespace)
        profile = load('SERVER_STORAGE_PROFILE.prepared.json')
        old = json.loads(load('SERVER_STORAGE_BEFORE.json')['.ptcg-storage.json']['text'])
        self.assertEqual(namespace['ticket_ceiling']({'storage_profile': old, 'project_root': old['root']}), 80 * 2**30)
        self.assertEqual(namespace['ticket_ceiling']({'storage_profile': profile, 'project_root': profile['root']}), 192 * 2**30)
        for key, value in [('hard_max_bytes', 193 * 2**30), ('free_reserve_bytes', 19 * 2**30), ('retained_roots', []), ('root', '/tmp/elsewhere')]:
            bad = deepcopy(profile)
            bad[key] = value
            with self.assertRaises(ValueError):
                namespace['validate'](bad, profile['root'])
        with self.assertRaises(ValueError):
            live_storage.validate(profile, profile['root'])

    def test_existing_admit_respects_old_ticket_and_physical_floor(self):
        profile = load('SERVER_STORAGE_PROFILE.prepared.json')
        with patch.object(live_storage, 'load', return_value=profile), \
             patch.object(server_workspace, 'observed_bytes', return_value=(76 * 2**30, 10 * 2**30, False)), \
             patch.object(server_workspace.shutil, 'disk_usage', return_value=SimpleNamespace(free=500 * 2**30)):
            with self.assertRaises(OSError):
                server_workspace.admit(profile['root'], 16 * 2**30, hard_max=80 * 2**30)
            self.assertEqual(server_workspace.admit(profile['root'], 16 * 2**30)['hard_max_bytes'], 192 * 2**30)
        with patch.object(live_storage, 'load', return_value=profile), \
             patch.object(server_workspace, 'observed_bytes', return_value=(76 * 2**30, 10 * 2**30, False)), \
             patch.object(server_workspace.shutil, 'disk_usage', return_value=SimpleNamespace(free=35 * 2**30)):
            with self.assertRaises(OSError):
                server_workspace.admit(profile['root'], 16 * 2**30)


if __name__ == '__main__':
    unittest.main(verbosity=2)
