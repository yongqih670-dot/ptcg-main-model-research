import tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch,Mock
from ptcg_lab import active_clock as ac
from ptcg_lab.io import atomic_json

class ClockRoute(unittest.TestCase):
 def test_NT1_service_uses_NT1_health_publisher(self):
  with tempfile.TemporaryDirectory() as d:
   job=Path(d);now=time.time();scope={'spec':ac.SPEC,'execution_limit_seconds':120,'job_started_unix':now-10,'hard_deadline_unix':now+170,'hard_window_seconds':180,'startup_wait_seconds':0}
   atomic_json(job/'ticket.json',{'new_diagnostic_identity':'NT1'})
   marker=object()
   with patch('ptcg_lab.nt1_clock_health.ReservedHealthPublisher',return_value=marker) as new,patch('ptcg_lab.tr17_clock_health.ReservedHealthPublisher',side_effect=AssertionError('old identity route')):
    clock=ac.ServiceClock(job,'run',7,scope,health_publication={})
    self.assertIs(clock.health_publisher,marker);new.assert_called_once()
 def test_NT1_live_reader_uses_matching_identity_and_keeps_stale_guard(self):
  with tempfile.TemporaryDirectory() as d:
   job=Path(d);atomic_json(job/'ticket.json',{'new_diagnostic_identity':'NT1'});atomic_json(job/'active-clock-live-source.json',{})
   row={'run_id':'run','lease_epoch':7,'remaining_execution_seconds':100,'observed_monotonic':time.monotonic()}
   with patch('ptcg_lab.nt1_live_clock.read_live_record',return_value=row) as new,patch('ptcg_lab.tr17_live_clock.read_live_record',side_effect=AssertionError('old identity reader')):
    self.assertGreater(ac.remaining_from_record(job,'run',7),99);new.assert_called_once()
    row['observed_monotonic']-=31
    with self.assertRaises(RuntimeError):ac.remaining_from_record(job,'run',7)

if __name__=='__main__':unittest.main()
