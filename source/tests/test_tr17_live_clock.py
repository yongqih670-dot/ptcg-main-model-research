import json,sys,unittest
from ptcg_lab.tr17_live_clock import HEADER,MAXIMUM,TOTAL,MAGIC

class LiveClockBounds(unittest.TestCase):
 def test_protocol_fits_original_metadata_reservation(self):
  self.assertEqual(HEADER.size,56);self.assertEqual(TOTAL,16440)
  self.assertLess(TOTAL,65536);self.assertEqual(MAXIMUM,16384)
  self.assertEqual(len(MAGIC),8)
 def test_original_stale_gate_remains_literal(self):
  import tempfile
  from pathlib import Path
  from unittest.mock import patch
  from ptcg_lab import active_clock
  with tempfile.TemporaryDirectory() as directory:
   job=Path(directory);(job/'active-clock-live-source.json').write_text('{}')
   (job/'ticket.json').write_text('{"new_diagnostic_identity":"TR17"}')
   row={'run_id':'run','lease_epoch':7,'observed_monotonic':68.1,'remaining_execution_seconds':50}
   with patch('ptcg_lab.tr17_live_clock.read_live_record',return_value=row),patch.object(active_clock.time,'monotonic',return_value=100):
    with self.assertRaisesRegex(RuntimeError,'stale'):active_clock.remaining_from_record(job,'run',7)
    row['observed_monotonic']=99.8
    self.assertAlmostEqual(active_clock.remaining_from_record(job,'run',7),49.8)
    row['lease_epoch']=8
    with self.assertRaisesRegex(RuntimeError,'identity'):active_clock.remaining_from_record(job,'run',7)

if __name__=='__main__':unittest.main()
