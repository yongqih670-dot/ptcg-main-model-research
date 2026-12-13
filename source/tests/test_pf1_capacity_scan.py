from pathlib import Path
import os
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from ptcg_lab import server_workspace
from ptcg_lab.pf1_capacity_scan import scan_logical_bytes
from ptcg_lab.server_workspace import logical_bytes


class PF1CapacityScanTest(unittest.TestCase):
    def test_counts_hardlinks_per_path_without_reading_external_symlink_targets(self):
        with TemporaryDirectory() as temp:
            root = Path(temp) / 'owned'
            outside = Path(temp) / 'foreign'
            (root / 'folder').mkdir(parents=True)
            outside.mkdir()
            (root/'first').write_bytes(b'a'*1024)
            (root/'folder/data').write_bytes(b'b'*513)
            (outside/'untouchable').write_bytes(b'c'*131072)
            os.link(root/'folder/data', root/'copy')
            expected = 1024 + 513 + 513
            if os.name == 'posix':
                (root/'link').symlink_to(outside, target_is_directory=True)
                (root/'broken').symlink_to(outside/'missing')
                os.mkfifo(root/'fifo')
                expected += (root/'link').lstat().st_size + (root/'broken').lstat().st_size
            self.assertEqual(logical_bytes(root), expected)
            self.assertEqual(scan_logical_bytes(root), expected)

    def test_candidate_keeps_completed_scan_cache_and_growth_margin(self):
        with TemporaryDirectory() as temp:
            active = Path(temp) / 'active'
            retained = Path(temp) / 'retained'
            for directory in (active, retained):
                directory.mkdir()
                (directory / 'data').write_bytes(b'a' * 10)
            profile = {'authority_canonical_sha256': 'fixture', 'retained_roots': [retained], 'project_id': 'fixture'}
            paths = []

            def measure(path):
                paths.append(path)
                return scan_logical_bytes(path)

            with (patch.object(server_workspace, 'logical_bytes', side_effect=measure),
                  patch.object(server_workspace, 'owned_root', return_value=retained),
                  patch.object(server_workspace, '_capacity_cache', {}),
                  patch.object(server_workspace.time, 'monotonic', side_effect=[100, 102, 111, 112, 113])):
                first = server_workspace.observed_bytes(active, profile, completion_cache=True)
                cached = server_workspace.observed_bytes(active, profile, completion_cache=True)
                refreshed = server_workspace.observed_bytes(active, profile, completion_cache=True)
            self.assertEqual(first, (20 + 2 * 8 * 2**20 + 256 * 2**20, 10, False))
            self.assertEqual(cached, (*first[:2], True))
            self.assertEqual(refreshed, (20 + 8 * 2**20 + 256 * 2**20, 10, False))
            self.assertEqual(paths, [retained, active, retained, active])
