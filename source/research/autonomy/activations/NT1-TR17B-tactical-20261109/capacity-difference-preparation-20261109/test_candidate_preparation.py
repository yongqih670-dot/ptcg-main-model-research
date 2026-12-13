"""Local preparation tests only; never substitutes for actual Linux acceptance."""
from pathlib import Path
import hashlib,importlib.util,json,os,sys,unittest

ROOT=Path(__file__).resolve().parents[5];sys.path.insert(0,str(ROOT))
from ptcg_lab.fo_v2.durable import Capacity,full_hash
from ptcg_lab.fo_v2.transactional import TransactionalObjects
from ptcg_lab.fo_v2.bridge import DriverCheckpoints
from ptcg_lab.archive_outbox import identity as archive_identity

FOLDER=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('ptcg_lab.nt1_hardlink_checkpoints_candidate',FOLDER/'nt1_hardlink_checkpoints.CANDIDATE.py')
candidate=importlib.util.module_from_spec(spec);spec.loader.exec_module(candidate)
RELATIVE='rollouts/v0122-s000123.pt';DATA=bytes(range(256))*16

class PreparedStageTests(unittest.TestCase):
 def setUp(self):
  self.root=FOLDER/'local-preparation-fixtures'/self._testMethodName
  self.root.mkdir(parents=True,exist_ok=False)
  self.source=self.root/RELATIVE;self.source.parent.mkdir();self.source.write_bytes(DATA)
  self.digest=hashlib.sha256(DATA).hexdigest()
  self.capacity=Capacity(self.root,2**30)
  self.objects=TransactionalObjects(self.root,self.capacity,rate=4*2**20)
  self.bridge=candidate.ImmutableTrajectoryBridge(DriverCheckpoints(self.objects,self.root.name,1))
 def tearDown(self):self.objects.close()
 def stage(self):return self.bridge.stage(RELATIVE,self.source,self.digest,len(DATA))

 def test_exact_original_inode_and_outbox_identity(self):
  before=archive_identity(self.source);ref=self.stage();dest=self.root/ref['path']
  self.assertTrue(os.path.samefile(self.source,dest));self.assertEqual(archive_identity(self.source),before)
  self.assertEqual(full_hash(dest),(self.digest,len(DATA)));self.assertGreaterEqual(self.objects.evidence.bytes_read,2*len(DATA))
  self.assertGreaterEqual(self.capacity.used,2*len(DATA))
 def test_bad_source_digest_rejected(self):
  with self.assertRaises(ValueError):self.bridge.stage(RELATIVE,self.source,'0'*64,len(DATA))
  self.assertEqual(self.source.read_bytes(),DATA)
 def test_existing_corrupt_object_never_overwritten(self):
  dest=self.root/f'objects/data-{self.digest}.bin';dest.parent.mkdir();dest.write_bytes(b'corrupt')
  with self.assertRaises(ValueError):self.stage()
  self.assertEqual(dest.read_bytes(),b'corrupt');self.assertEqual(self.source.read_bytes(),DATA)
 def test_foreign_source_path_rejected(self):
  other=self.root/'other.pt';other.write_bytes(DATA)
  with self.assertRaises(ValueError):self.bridge.stage(RELATIVE,other,self.digest,len(DATA))
 def test_physical_free20_protected(self):
  self.capacity.disk_free=lambda:20*2**30+len(DATA)-1
  with self.assertRaises(OSError):self.stage()
  self.assertFalse((self.root/f'objects/data-{self.digest}.bin').exists())
 def test_other_reference_uses_original_copy_route(self):
  p=self.root/'prefix.json';p.write_bytes(DATA)
  ref=self.bridge.stage('prefix.json',p,self.digest,len(DATA))
  self.assertFalse(os.path.samefile(p,self.root/ref['path']));self.assertEqual(full_hash(self.root/ref['path']),(self.digest,len(DATA)))
 def test_crash_after_publication_restarts_without_new_copy(self):
  def fault(stage):
   if stage=='object_published':raise OSError('injected publication crash')
  self.objects.fault=fault
  with self.assertRaises(OSError):self.stage()
  dest=self.root/f'objects/data-{self.digest}.bin';self.assertTrue(os.path.samefile(self.source,dest))
  self.objects.close();self.capacity=Capacity(self.root,2**30)
  self.objects=TransactionalObjects(self.root,self.capacity,rate=4*2**20)
  self.bridge=candidate.ImmutableTrajectoryBridge(DriverCheckpoints(self.objects,self.root.name,1))
  before=dest.stat().st_ino;self.stage();self.assertEqual(dest.stat().st_ino,before)
 def test_finish_failure_preserves_original_exception(self):
  finish=self.capacity.finish;failed=False
  def injected(token,actual):
   nonlocal failed
   finish(token,actual)
   if not failed:failed=True;raise OSError('injected post-ledger durability failure')
  self.capacity.finish=injected
  with self.assertRaisesRegex(OSError,'post-ledger'):self.stage()
  self.assertEqual(self.source.read_bytes(),DATA)

if __name__=='__main__':unittest.main(verbosity=2)
