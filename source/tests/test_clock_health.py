import copy,os,shutil,tempfile,time,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from ptcg_lab import active_clock as ac,clock_health as health
from ptcg_lab.io import atomic_json,read_json

class ClockHealthTests(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name).resolve();self.job=self.root/'run';self.job.mkdir()
  assert self.root.is_relative_to(Path(tempfile.gettempdir()).resolve())
  now=time.time();self.scope={'spec':copy.deepcopy(ac.SPEC),'execution_limit_seconds':120,
   'job_started_unix':now-5,'hard_deadline_unix':now+175,'hard_window_seconds':180,'startup_wait_seconds':0}
  atomic_json(self.job/'ticket.json',{'run_id':'run','lease_epoch':7,'job_directory':str(self.job),
   'project_root':str(self.root),'project_id':'fixture','TR13_runtime_scope':{},'mode':'derived_scientific','new_diagnostic_identity':'TR16'})
  self.patches=[patch.dict(os.environ,{'PTCG_JOB_RUN_ID':'run','PTCG_JOB_LEASE_EPOCH':'7'}),
   patch.object(health,'owned_root',return_value=self.root),patch.object(health,'admit',return_value={'hard_max_bytes':192*2**30}),
   patch('ptcg_lab.storage_profile.ticket_ceiling',return_value=192*2**30),patch('ptcg_lab.tr16_scope.validate_remote')]
  for p in self.patches:p.start()
 def tearDown(self):
  for p in reversed(self.patches):p.stop()
  assert self.root.is_relative_to(Path(tempfile.gettempdir()).resolve());self.tmp.cleanup()
 def clock(self):return ac.ServiceClock(self.job,'run',7,self.scope,notifier=lambda _:None,health_publication=health.SPEC)
 def test_one_initial_admission_no_periodic_bulk_tree_scan(self):
  clock=self.clock();self.assertEqual(health.admit.call_count,1)
  for _ in range(3):clock.sample()
  self.assertEqual(health.admit.call_count,1)
  self.assertEqual(read_json(self.job/'active-clock-server.json')['verified_wait_seconds'],0)
  self.assertLessEqual((self.job/'active-clock-server.json').stat().st_size,16384)
  self.assertFalse((self.job/'.active-clock-health.partial').exists())
 def test_signed240_ticket_uses_exact240_initial_admission(self):
  with patch('ptcg_lab.storage_profile.ticket_ceiling',return_value=240*2**30),patch.object(health,'admit',return_value={'hard_max_bytes':240*2**30}) as gate:
   clock=self.clock();clock.sample();clock.sample()
   gate.assert_called_once_with(self.root,65536,hard_max=240*2**30)
   self.assertEqual(read_json(self.job/'clock-health-publication-reservation.json')['initial_admission']['hard_max_bytes'],240*2**30)
 def test_unrelated80_ticket_cannot_borrow_TR16_mailbox(self):
  with patch('ptcg_lab.storage_profile.ticket_ceiling',return_value=80*2**30):
   with self.assertRaisesRegex(ValueError,'capacity'):self.clock()
 def test_same_scan_delay_reproduces_old_failure_new_mailbox_is_independent(self):
  old=ac.ServiceClock(self.job,'run',7,self.scope,notifier=lambda _:None)
  fake=[time.monotonic()]
  def delayed(path,row):fake[0]+=31;atomic_json(path,row)
  with patch.object(ac.time,'monotonic',side_effect=lambda:fake[0]),patch.object(ac,'atomic_json',side_effect=delayed):
   old.sample()
   with self.assertRaisesRegex(RuntimeError,'stale'):ac.remaining_from_record(self.job,'run',7)
  new=self.clock()
  with patch.object(ac,'atomic_json',side_effect=AssertionError('Bulk path must not publish periodic health')):
   new.sample()
   self.assertGreater(ac.remaining_from_record(self.job,'run',7),0)
 def test_stale_health_still_fails_at_30_seconds(self):
  clock=self.clock();row=clock.sample();row['observed_monotonic']-=31
  clock.health_publisher(row)
  with self.assertRaisesRegex(RuntimeError,'stale'):ac.remaining_from_record(self.job,'run',7)
 def test_identity_and_failure_still_fail_closed(self):
  clock=self.clock();row=clock.sample();row['lease_epoch']=8
  with self.assertRaises(ValueError):clock.health_publisher(row)
  row['lease_epoch']=7;row['failure']='injected';clock.health_publisher(row)
  with self.assertRaisesRegex(RuntimeError,'health'):ac.remaining_from_record(self.job,'run',7)
 def test_physical_reserve_is_not_relaxed(self):
  clock=self.clock()
  with patch.object(health.shutil,'disk_usage',return_value=SimpleNamespace(free=20*2**30+65535)):
   with self.assertRaises(OSError):clock.sample()
 def test_fixed_slot_does_not_discard_failed_partial(self):
  clock=self.clock();partial=self.job/'.active-clock-health.partial';partial.write_bytes(b'preserve')
  with self.assertRaises(FileExistsError):clock.sample()
  self.assertEqual(partial.read_bytes(),b'preserve')
 def test_record_bound_and_spec_are_enforced(self):
  clock=self.clock();row=clock.sample();row['huge']='x'*16384
  with self.assertRaises(ValueError):clock.health_publisher(row)
  bad=dict(health.SPEC,maximum_age_seconds=60)
  with self.assertRaises(ValueError):health.ReservedHealthPublisher(self.job,'run',7,time.time()+10,bad)
 def test_hard_deadline_still_wins_without_earned_wait(self):
  clock=self.clock();clock.scope['hard_deadline_unix']=time.time()+1;row=clock.sample()
  self.assertLessEqual(row['remaining_execution_seconds'],1)
  self.assertEqual(row['verified_wait_seconds'],0)

if __name__=='__main__':unittest.main()
