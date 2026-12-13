import tempfile,unittest
from pathlib import Path
from scripts.tr17_science_pipeline import next_training_sequence

class TrainingCaseAllocation(unittest.TestCase):
 def test_failed_before_registration_is_preserved_and_skipped(self):
  with tempfile.TemporaryDirectory() as folder:
   base=Path(folder);cases=base/'case-execution';cases.mkdir()
   failed=cases/'tr17-b-science-005.json';raw='{"run_id":null,"exit_code":1}'
   failed.write_text(raw,encoding='utf-8')
   phase={'B_training_run_ids':['one','two','three','four']}
   self.assertEqual(next_training_sequence(phase,'B',base),6)
   self.assertEqual(failed.read_text(encoding='utf-8'),raw)
   self.assertEqual(len(phase['B_training_run_ids']),4)
 def test_next_segment_after_recovered_registration_does_not_reuse_six(self):
  with tempfile.TemporaryDirectory() as folder:
   base=Path(folder);cases=base/'case-execution';cases.mkdir()
   for n in [5,6]:(cases/f'tr17-b-science-{n:03d}.json').write_text('{}')
   self.assertEqual(next_training_sequence({'B_training_run_ids':list(range(5))},'B',base),7)
 def test_other_arms_and_support_receipts_do_not_consume_B_labels(self):
  with tempfile.TemporaryDirectory() as folder:
   base=Path(folder);cases=base/'case-execution';cases.mkdir()
   for name in ['tr17-a-science-099.json','tr17-b-science-005-CPU-overhead.json']:(cases/name).write_text('{}')
   self.assertEqual(next_training_sequence({'B_training_run_ids':list(range(4))},'B',base),5)
 def test_registered_count_protects_label_without_a_case_receipt(self):
  with tempfile.TemporaryDirectory() as folder:
   self.assertEqual(next_training_sequence({'B_training_run_ids':list(range(7))},'B',Path(folder)),8)

if __name__=='__main__':unittest.main()
