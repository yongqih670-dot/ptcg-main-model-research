import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from ptcg_lab import active_clock as ac
from ptcg_lab.io import atomic_json
from ptcg_lab.pb1_scope import AUTH


class PB1ProtectedRoutes(unittest.TestCase):
    def test_scope_is_disjoint_from_paused_stages(self):
        from ptcg_lab.pb1_scope import scoped, validate_remote
        self.assertFalse(scoped({'forward_phase': 'NT1'}))
        scope = {'authorization': AUTH, 'learning_role': 'BC', 'engineering_only': True,
            'absolute_unique_target': 0, 'CPU_quota_cores': 4, 'memory_max_bytes': 48*2**30,
            'maximum_reliable_commit_gap_seconds': 800, 'commit_reserve_seconds': 60,
            'total_new_server_growth_ceiling_bytes': 12*2**30,
            'reserved_future_growth_bytes': 2*2**30, 'frozen_input_manifest_sha256': 'a'*64,
            'execution_limit_seconds': 1800}
        self.assertEqual(validate_remote(scope, 'derived_scientific', 'PB1'), 1800)
        for field, value in [('absolute_unique_target', 1), ('maximum_reliable_commit_gap_seconds', 801),
                             ('reserved_future_growth_bytes', 3*2**30), ('execution_limit_seconds', 1801)]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                validate_remote({**scope, field: value}, 'derived_scientific', 'PB1')
        with self.assertRaises(ValueError):
            validate_remote(scope, 'derived_scientific', 'NT1')

    def test_live_reader_retains_identity_and_stale_guards(self):
        with tempfile.TemporaryDirectory() as name:
            job = Path(name)
            atomic_json(job/'ticket.json', {'new_diagnostic_identity': 'PB1'})
            atomic_json(job/'active-clock-live-source.json', {})
            row = {'run_id': 'run', 'lease_epoch': 7, 'remaining_execution_seconds': 100,
                   'observed_monotonic': time.monotonic()}
            with patch('ptcg_lab.pb1_live_clock.read_live_record', return_value=row) as reader, \
                    patch('ptcg_lab.nt1_live_clock.read_live_record', side_effect=AssertionError('wrong stage')):
                self.assertGreater(ac.remaining_from_record(job, 'run', 7), 99)
                reader.assert_called_once()
                row['observed_monotonic'] -= 31
                with self.assertRaisesRegex(RuntimeError, 'stale'):
                    ac.remaining_from_record(job, 'run', 7)
                row['observed_monotonic'] = time.monotonic()
                row['lease_epoch'] = 8
                with self.assertRaisesRegex(RuntimeError, 'identity'):
                    ac.remaining_from_record(job, 'run', 7)

    def test_service_clock_uses_same_stage_publisher(self):
        with tempfile.TemporaryDirectory() as name:
            job = Path(name)
            now = time.time()
            scope = {'spec': ac.SPEC, 'execution_limit_seconds': 120, 'job_started_unix': now-10,
                'hard_deadline_unix': now+170, 'hard_window_seconds': 180, 'startup_wait_seconds': 0}
            atomic_json(job/'ticket.json', {'new_diagnostic_identity': 'PB1'})
            marker = object()
            with patch('ptcg_lab.pb1_clock_health.ReservedHealthPublisher', return_value=marker) as publisher, \
                    patch('ptcg_lab.nt1_clock_health.ReservedHealthPublisher', side_effect=AssertionError('wrong stage')):
                clock = ac.ServiceClock(job, 'run', 7, scope, health_publication={})
                self.assertIs(clock.health_publisher, marker)
                publisher.assert_called_once()

    def test_outbox_passes_scope_to_same_stage_validator(self):
        from ptcg_lab.archive_outbox import ArchiveOutbox
        with tempfile.TemporaryDirectory() as name:
            job = Path(name)/'run'
            job.mkdir()
            scope = {'specific': 'frozen-PB1-scope'}
            atomic_json(job/'ticket.json', {'new_diagnostic_identity': 'PB1', 'mode': 'derived_scientific',
                'run_id': 'run', 'lease_epoch': 7, 'TR13_runtime_scope': scope})
            box = ArchiveOutbox(job, 'run', 7)
            with patch('ptcg_lab.pb1_scope.validate_remote', return_value=1800) as validate, \
                    patch('ptcg_lab.nt1_scope.validate_remote', side_effect=AssertionError('wrong stage')):
                self.assertTrue(box._allowed('objects/data-'+'a'*64+'.bin'))
                validate.assert_called_once_with(scope, 'derived_scientific', 'PB1')


if __name__ == '__main__':
    unittest.main()
