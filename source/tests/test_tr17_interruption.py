import tempfile,unittest
from pathlib import Path
from ptcg_lab.io import atomic_json,sha256
from ptcg_lab.tr17_prepare import stage_interruption

class InterruptedNativeCursor(unittest.TestCase):
 def test_original_unfinished_bytes_staged_and_completed_series_never_discarded(self):
  with tempfile.TemporaryDirectory() as directory:
   root=Path(directory);source=root/'old';source.mkdir();job=root/'new';job.mkdir();(source/'series').mkdir()
   atomic_json(source/'inflight.json',{'series_id':463,'policy_version':117,'learner_seat':1})
   point={'generation':76,'cursor':{'next_series_id':463,'version':117}}
   descriptor={'source_run_id':'old','source_index_sha256':'bound','source_generation':76,
    'inflight_sha256':sha256(source/'inflight.json'),'series_id':463,'next_series_id_after_exclusion':464}
   self.assertTrue(stage_interruption(source,job,descriptor,point,'bound'))
   self.assertEqual((source/'inflight.json').read_bytes(),(job/'inflight.json').read_bytes())
   (job/'inflight.json').unlink()
   with self.assertRaises(ValueError):stage_interruption(source,job,dict(descriptor,inflight_sha256='wrong'),point,'bound')
   atomic_json(source/'series/000463.json',{'statuses':['DONE','DONE']})
   with self.assertRaises(ValueError):stage_interruption(source,job,descriptor,point,'bound')

if __name__=='__main__':unittest.main()
