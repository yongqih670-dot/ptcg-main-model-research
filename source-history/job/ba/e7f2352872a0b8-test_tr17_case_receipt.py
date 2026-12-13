import tempfile,unittest
from pathlib import Path
from ptcg_lab.io import atomic_json,read_json
from scripts.run_TR17_registered_case import case_receipt

class FailedReceipt(unittest.TestCase):
 def test_missing_metrics_preserves_real_failure_fee_without_fake_progress(self):
  with tempfile.TemporaryDirectory() as directory:
   root=Path(directory);run=root/'runs'/'failed';run.mkdir(parents=True)
   attempts=[{'status':'failed','seconds':6170.5,'counted_execution_seconds':6170.5}]
   atomic_json(root/'config.json',{'engineering_only':False});atomic_json(run/'attempts.json',attempts)
   row=case_receipt(root,'case','config.json','failed',1,6200,root/'case.log')
   self.assertTrue(row['metrics_missing']);self.assertFalse(row['complete']);self.assertIsNone(row['actual_unique'])
   self.assertEqual(row['status'],'failed');self.assertEqual(row['charged_seconds'],6170.5)
   self.assertEqual(read_json(run/'attempts.json'),attempts)

if __name__=='__main__':unittest.main()
