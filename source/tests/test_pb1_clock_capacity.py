import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from ptcg_lab.io import atomic_json
from ptcg_lab.pb1_scope import AUTH, SERVER_PHASE_HARD_BYTES
from ptcg_lab.pb1_framework import storage_ceiling
from ptcg_lab.pb1_clock_health import ReservedHealthPublisher, SPEC


class ClockCapacity(unittest.TestCase):
    def ticket(self, root, job):
        return {'run_id': 'run', 'lease_epoch': 7, 'job_directory': str(job), 'project_root': str(root),
            'project_id': 'fixture', 'mode': 'derived_scientific', 'new_diagnostic_identity': 'PB1',
            'workspace_hard_max_bytes': SERVER_PHASE_HARD_BYTES, 'TR13_runtime_scope': {
                'authorization': AUTH, 'learning_role': 'BC', 'engineering_only': True, 'absolute_unique_target': 0,
                'CPU_quota_cores': 4, 'memory_max_bytes': 48*2**30,
                'maximum_reliable_commit_gap_seconds': 800, 'commit_reserve_seconds': 60,
                'total_new_server_growth_ceiling_bytes': 12*2**30, 'reserved_future_growth_bytes': 2*2**30,
                'frozen_input_manifest_sha256': 'a'*64, 'execution_limit_seconds': 1800}}

    def test_signed_smaller_phase_boundary_is_not_replaced_by_global_marker(self):
        ticket = self.ticket(Path('/fixture'), Path('/fixture/run'))
        with patch('ptcg_lab.storage_profile.ticket_ceiling', return_value=304*2**30):
            self.assertEqual(storage_ceiling(ticket), SERVER_PHASE_HARD_BYTES)
            with self.assertRaises(ValueError):
                storage_ceiling({**ticket, 'workspace_hard_max_bytes': 304*2**30})

    def test_real_publisher_constructor_admits_64KiB_at_phase_ceiling(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            job = root/'run'
            job.mkdir()
            ticket = self.ticket(root, job)
            atomic_json(job/'ticket.json', ticket)
            with patch.dict(os.environ, PTCG_JOB_RUN_ID='run', PTCG_JOB_LEASE_EPOCH='7'), \
                    patch('ptcg_lab.storage_profile.ticket_ceiling', return_value=304*2**30), \
                    patch('ptcg_lab.pb1_clock_health.owned_root', return_value=root), \
                    patch('ptcg_lab.pb1_clock_health.inside', side_effect=lambda root, path: path), \
                    patch('ptcg_lab.pb1_clock_health.admit', return_value={'fixture': True}) as admit, \
                    patch('ptcg_lab.pb1_live_clock.LiveClock'), \
                    patch('ptcg_lab.pb1_clock_health.threading.Thread'):
                ReservedHealthPublisher(job, 'run', 7, time.time()+1800, SPEC)
                admit.assert_called_once_with(root, 65536, hard_max=SERVER_PHASE_HARD_BYTES)


if __name__ == '__main__':
    unittest.main()
