import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from ptcg_lab.io import sha256,atomic_json
from ptcg_lab.tr17_outbox import TR17Outbox
from ptcg_lab.fo_v2.durable import HashEvidence
from ptcg_lab.framework_v2_checkpoint_cadence import Cadence

class BoundedArchiveQueueTests(unittest.TestCase):
 def test_completion_reserve_covers_actual_low_bandwidth_and_pending_growth(self):
  from ptcg_lab.tr17_outbox import completion_reserve_seconds
  empty=completion_reserve_seconds(0)
  self.assertGreaterEqual(empty,128*2**20/(128*1024)+600)
  self.assertGreater(completion_reserve_seconds(128*2**20),empty)
  self.assertGreater(completion_reserve_seconds(0,64*1024),empty)
  for pending,rate in [(-1,1024),(0,float('nan')),(0,0),(0,float('inf'))]:
   with self.assertRaises(ValueError):completion_reserve_seconds(pending,rate)
 def test_cached_complete_hash_still_rejects_mutated_same_size_bytes(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp)/'owned';root.mkdir();path=root/'league/learner-0107.pt';path.parent.mkdir();path.write_bytes(b'first')
   evidence=HashEvidence(root);digest=sha256(path);evidence.verify({'path':'league/learner-0107.pt','sha256':digest,'bytes':5})
   box=TR17Outbox(root,root.name,1,hash_evidence=evidence)
   path.write_bytes(b'other')
   with self.assertRaises(ValueError):box.queue('league/learner-0107.pt',digest)
 def test_process_local_full_hash_reuse_and_unchanged_fenced_row(self):
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp)/'owned';root.mkdir();path=root/'league/learner-0107.pt';path.parent.mkdir();path.write_bytes(b'actor')
   evidence=HashEvidence(root);digest=sha256(path);evidence.verify({'path':'league/learner-0107.pt','sha256':digest,'bytes':5})
   before=evidence.bytes_read;box=TR17Outbox(root,root.name,1,hash_evidence=evidence)
   row=box.queue('league/learner-0107.pt',digest);self.assertEqual(evidence.bytes_read,before)
   self.assertEqual((row['run_id'],row['lease_epoch'],row['sequence']),(root.name,1,0))
 def test_long_queue_yields_reliable_commit_without_resetting_clock(self):
  clock=[0.];cadence=Cadence(clock=lambda:clock[0]);cadence.committed();commits=[]
  ref=lambda n:{'path':f'object{n}','sha256':str(n),'bytes':1}
  record={'archive_references':[ref(1),ref(2),ref(3)],'prefix':ref(4),'pending':[]}
  class Box:
   def records(self):return []
   def queue(self,name,digest,_records):clock[0]+=250.;return name
  def keepalive(next_seconds):
   if cadence.decision(next_seconds,60)!='continue':
    commits.append(cadence.committed())
   return None
  # Each bounded simulated object operation has a conservative250s estimate.
  def conservative(_):return keepalive(250.)
  TR17Outbox.queue_recovery(Box(),record,keepalive=conservative)
  self.assertTrue(commits);self.assertTrue(all(x['within_maximum_gap'] for x in commits))
  self.assertEqual(clock[0],1000.)
