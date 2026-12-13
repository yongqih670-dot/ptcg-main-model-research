import tempfile,unittest
from pathlib import Path
from ptcg_lab.io import atomic_json,read_json,sha256
from scripts.run_TR17_registered_case import case_receipt,post_wrapper_CPU_overhead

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

class WrapperAccounting(unittest.TestCase):
 def fixture(self,root,active=False):
  run=root/'runs'/'closed';run.mkdir(parents=True)
  atomic_json(root/'config.json',{'engineering_only':False,'forward_phase':'TR17'})
  atomic_json(run/'attempts.json',[{'seconds':120.,'counted_execution_seconds':90.,'verified_shared_wait_seconds':30.}])
  atomic_json(root/'research/autonomy/state.json',{'active_job':{'pid':1} if active else None,
   'active_run_id':'other' if active else None,'budget_used':{'cpu_job_wall_hours':2.},'forward_phases':{'TR17':{}}})
  receipt=root/'case.json';atomic_json(receipt,{'config':'config.json','run_id':'closed','wrapper_seconds':130.,
   'attempts_sha256':sha256(run/'attempts.json')})
  return receipt
 def test_wait_is_not_recharged_and_posting_is_idempotent(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);receipt=self.fixture(root)
   self.assertEqual(post_wrapper_CPU_overhead(root,receipt)['additional_CPU_seconds'],10.)
   self.assertIsNone(post_wrapper_CPU_overhead(root,receipt))
   state=read_json(root/'research/autonomy/state.json')
   self.assertAlmostEqual(state['budget_used']['cpu_job_wall_hours'],2+10/3600)
   self.assertEqual(len(state['forward_phases']['TR17']['wrapper_CPU_receipts']),1)
 def test_live_runner_ledger_cannot_be_edited(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);receipt=self.fixture(root,True);before=sha256(root/'research/autonomy/state.json')
   with self.assertRaises(ValueError):post_wrapper_CPU_overhead(root,receipt)
   self.assertEqual(sha256(root/'research/autonomy/state.json'),before)
 def test_changed_attempt_cost_is_rejected(self):
  with tempfile.TemporaryDirectory() as d:
   root=Path(d);receipt=self.fixture(root)
   atomic_json(root/'runs/closed/attempts.json',[{'seconds':0}])
   with self.assertRaises(ValueError):post_wrapper_CPU_overhead(root,receipt)

if __name__=='__main__':unittest.main()
