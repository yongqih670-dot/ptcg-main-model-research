import json
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

from scripts import pb2_remote_transport as transport
from scripts.ptcg_ssh_transfer import LocalSSHAccessDenied, return_reserve_seconds


class ReturnRecoveryTests(unittest.TestCase):
    def test_resumed_arm_returns_all_410_results(self):
        # 334 inherited results are still present in the cumulative archive.
        reserve = return_reserve_seconds(334+76, 700000, 161560.46256600213)
        self.assertEqual(reserve, 2490)
        self.assertGreater(reserve, 600)

    def test_permissions_do_not_use_network_retry_budget(self):
        calls = []
        def denied(*args, **kwargs):
            calls.append(args)
            return subprocess.CompletedProcess(args, 255, '', 'Load key project_key: Permission denied')
        with tempfile.TemporaryDirectory() as directory, patch.object(transport, 'approved_ssh_command', return_value=['ssh']):
            with self.assertRaises(LocalSSHAccessDenied):
                transport.bounded_rpc({}, 'read_only', Path(directory), time.time()+1200,
                                      retry_safe=True, invoke=denied,
                                      pause=lambda _: self.fail('Permission failure retried'))
        self.assertEqual(len(calls), 1)

    def test_transient_read_only_disconnect_recovers(self):
        results = iter([subprocess.CompletedProcess([], 255, '', 'Connection reset by peer'),
                        subprocess.CompletedProcess([], 0, json.dumps({'same_original': True}), '')])
        delays = []
        with tempfile.TemporaryDirectory() as directory, patch.object(transport, 'approved_ssh_command', return_value=['ssh']):
            result = transport.bounded_rpc({}, 'read_only', Path(directory), time.time()+1200,
                                           retry_safe=True, invoke=lambda *a, **k: next(results),
                                           pause=delays.append)
        self.assertEqual(result, {'same_original': True})
        self.assertEqual(delays, [15])


if __name__ == '__main__':
    unittest.main()
