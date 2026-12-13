import copy,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from scripts import tr17_science_pipeline as pipeline
from ptcg_lab.io import atomic_json,read_json,sha256

class BranchAccounting(unittest.TestCase):
 def test_target_reaching_commit_exports_identical_actor_without_another_training_step(self):
  import torch
  from ptcg_lab.tr17_archive_audit import export_committed_actor
  with tempfile.TemporaryDirectory() as directory:
   root=Path(directory);source=root/'run';source.mkdir();model={'weights':torch.tensor([.25,-.5])}
   first=export_committed_actor(root,source,{'model':model},{'commit_id':'verified-full-state'})
   second=export_committed_actor(root,source,{'model':model},{'commit_id':'verified-full-state'})
   self.assertEqual(first,second);self.assertEqual(first['scientific_optimizer_steps_executed'],0)
   self.assertTrue(torch.equal(torch.load(root/first['path'],weights_only=True)['weights'],model['weights']))
   with self.assertRaises(ValueError):export_committed_actor(root,source,{'model':{'weights':torch.tensor([0.,1.])}},{'commit_id':'other'})

 def test_two_forks_add_only_new_coverage_and_repeated_publication_is_idempotent(self):
  with tempfile.TemporaryDirectory() as directory:
   root=Path(directory);base=root/'research/autonomy'
   original={'families':[{'hypothesis_id':'TR16','trained_unique_decisions':431968}],
    'actual_unique_training_decisions':1477812,'goal_unique_actual_PPO_training_decisions':10000000}
   backup=base/'activations/TR17-full-scheme-AB-20261104/before-activation/research/autonomy/CURRENT_VOLUME.json'
   backup.parent.mkdir(parents=True);atomic_json(backup,original);atomic_json(base/'CURRENT_VOLUME.json',original)
   arms={a:{'actual_new_unique':n,'latest_full_state_proof':{'path':a,'sha256':'x'},'training_finished':False}
    for a,n in [('A',100001),('B',50000)]}
   state={'forward_phases':{'TR17':{'arms':arms}}}
   with patch.object(pipeline,'root',root):
    pipeline.update_volume(state);pipeline.update_volume(state)
   result=read_json(base/'CURRENT_VOLUME.json')
   self.assertEqual(result['actual_unique_training_decisions'],1627813)
   self.assertEqual({r['hypothesis_id']:r['trained_unique_decisions'] for r in result['families']},
    {'TR16':431968,'TR17-A':100001,'TR17-B':50000})
   self.assertEqual(read_json(backup),original)

 def test_remaining_cost_uses_accepted_actual_rate_and_excludes_completed_evaluation_groups(self):
  with tempfile.TemporaryDirectory() as directory:
   root=Path(directory);report={'arms':{a:{'forecast_seconds_per_effective_decision':5.} for a in ('A','B')},
    'per_future_segment_restore_archive_seconds':600,'CPU_evaluation_forecast_hours':10}
   atomic_json(root/'forecast.json',report)
   atomic_json(root/'protocol.json',{'cells':[{'role':'C','purpose':'reliability','series_count':50},
    {'role':'B','purpose':'primary_panel','series_count':9700}]})
   phase={'engineering_cost_forecast':{'path':'forecast.json','sha256':sha256(root/'forecast.json')},
    'protocol':{'path':'protocol.json'},'completed_evaluation_groups':{'C-reliability':'actual-run'},
    'raw_limits':{'A_training_run_ids':3,'B_training_run_ids':8},'A_training_run_ids':['one'],'B_training_run_ids':[],
    'arms':{'A':{'actual_new_unique':50000,'accepted_segments':[{'new_decisions_this_segment':50000,'charged_GPU_seconds':3600}]},
     'B':{'actual_new_unique':100000,'accepted_segments':[]}}}
   with patch.object(pipeline,'root',root):gpu,cpu,raw=pipeline.remaining_forecast(phase)
   self.assertAlmostEqual(gpu,1+600/3600);self.assertAlmostEqual(cpu,10*9700/9750);self.assertEqual(raw,{})

if __name__=='__main__':unittest.main()
