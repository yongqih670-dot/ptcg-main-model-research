from pathlib import Path
import sys,unittest
from unittest.mock import Mock
import psutil
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'source'))
from lm.supervisor import live_rss


class MonitorRaceTests(unittest.TestCase):
    def test_normally_exited_descendant_does_not_invalidate_complete_job(self):
        present=Mock();present.is_running.return_value=True;present.memory_info.return_value.rss=1024
        gone=Mock();gone.is_running.return_value=True;gone.memory_info.side_effect=psutil.NoSuchProcess(1234)
        self.assertEqual(live_rss([present,gone]),1024)
    def test_unreadable_live_process_still_fails_closed(self):
        unknown=Mock();unknown.is_running.return_value=True;unknown.memory_info.side_effect=psutil.AccessDenied(1234)
        with self.assertRaises(psutil.AccessDenied):live_rss([unknown])


if __name__=='__main__':unittest.main()
