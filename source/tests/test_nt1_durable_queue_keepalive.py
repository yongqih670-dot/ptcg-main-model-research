import json,random,tempfile,unittest
from pathlib import Path
import numpy as np
import torch
from ptcg_lab.io import atomic_json,read_json,sha256
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.archive_state import initial_state
from ptcg_lab.framework_v2_training import NativeCheckpoints,semantic_digest
from ptcg_lab.framework_v2_checkpoint_cadence import Cadence
from ptcg_lab.nt1_outbox import NT1Outbox

class DurableQueueKeepalive(unittest.TestCase):
 def test_long_publication_commits_actual_recoverable_files_before800_virtual_seconds(self):
  with tempfile.TemporaryDirectory() as tmp:
   output=Path(tmp)/'controlled_cpu_fixture';output.mkdir();clock=[0.]
   prefix={'schema_version':1,'origin_run_id':output.name,'checkpoint':{'sha256':'a'*64,'version':0,'trained_decisions':0,'next_series_id':0},
    'consumed':[],'tail':[],'consumed_records_root':canonical_hash([]),'consumed_fixed_statistics':{},'full_fixed_statistics':{}}
   atomic_json(output/'archive-prefix.json',prefix)
   spec={'prefix_path':'archive-prefix.json','prefix_sha256':sha256(output/'archive-prefix.json'),'initial_checkpoint_sha256':'a'*64}
   state=initial_state(prefix,spec['prefix_sha256'])
   value={'model':{'weight':torch.tensor([1.])},'optimizer':{},'rng':{'python':random.getstate(),'numpy':np.random.get_state(),'torch':torch.get_rng_state(),'cuda':[]},
    'version':0,'trained_decisions':0,'next_series_id':0,'updates':[],'unique_PPO_trained_decisions':0,
    'archive_state':state,'archive_origin_prefix_sha256':spec['prefix_sha256']}
   profile={'schema':'framework_v2_reliable_checkpoint_v1','maximum_reliable_commit_gap_seconds':800,'commit_reserve_seconds':60,'trigger_after_seconds':740,'semantics':'completed_commit_to_completed_commit'}
   backend=NativeCheckpoints(output,1,profile,capacity_root=output,hard_bytes=2**30)
   backend.cadence=Cadence(clock=lambda:clock[0]);commits=[]
   def save():
    record=backend.save(value,spec,{'snapshots':[]},model_revision=0);commits.append(record);return record
   try:
    first=save()
    class Queue:
     def records(self):return []
     def queue(self,name,digest,_records):
      clock[0]+=1. if '/manifest-' in name else 250.
      return name
    def keepalive(_):
     if backend.cadence.must_checkpoint(250,60):return save()
     return None
    NT1Outbox.queue_recovery(Queue(),first,keepalive=keepalive)
    self.assertGreater(clock[0],800)
    self.assertGreaterEqual(len(commits),2)
    index=read_json(output/'recovery-v2.json');self.assertEqual(len(index['points']),2)
    restored,_=backend.restore();expected=restored.pop('state_semantic_sha256')
    self.assertEqual(semantic_digest(restored),expected)
    events=[json.loads(line) for line in (output/'framework-v2-cadence.jsonl').read_text().splitlines()]
    self.assertTrue(all(e['within_maximum_gap'] is not False for e in events))
    self.assertLessEqual(clock[0]-backend.cadence.last,800)
   finally:backend.close()

if __name__=='__main__':unittest.main()
