import base64,copy,hashlib,json,unittest,zlib,tempfile,shutil
from pathlib import Path
from unittest.mock import patch
from ptcg_lab.tr17_server_agent import pack_initialization,unpack_initialization,SOURCE_ENVELOPE_MAX,runtime_checker_hashes
from ptcg_lab.tr17_scope import validate_remote,AUTH,TARGET
from ptcg_lab.tr17_prepare import validate_training
from ptcg_lab.io import read_json

class NativeEnvelope(unittest.TestCase):
 def test_parity_gate_uses_exact_frozen_metrics_and_keeps_rare_logp_diagnostic(self):
  from ptcg_lab.tr17_gpu_checks import validate_parity_metrics
  metrics={'all_action_probability_max_abs':1.3745792211694585e-5,'full_action_logp_max_abs':.00014686313481249158,
   'selected_logp_max_abs':3.97553430211417e-5,'value_max_abs':9.5367431640625e-6}
  validate_parity_metrics(metrics)
  for name in ('all_action_probability_max_abs','selected_logp_max_abs','value_max_abs'):
   with self.subTest(metric=name),self.assertRaises(ValueError):validate_parity_metrics(dict(metrics,**{name:.00010001}))
  with self.assertRaises(ValueError):validate_parity_metrics(dict(metrics,full_action_logp_max_abs=float('nan')))
 def test_new_adapter_dispatch_preserves_original_string_agents(self):
  from ptcg_lab.public_agent import create_agent
  original=create_agent('first',list(range(60)),0,1)
  self.assertEqual(original.name,'first')
  with patch('ptcg_lab.tr17_memory_agent.ZoneMemoryAgent') as expected:
   create_agent({'kind':'zone_memory_rl'},None,1,2)
   expected.assert_called_once_with({'kind':'zone_memory_rl'},1,2)
 def test_actual_parent_fork_native_prepare_and_journal_origin(self):
  from ptcg_lab.tr17_prepare import prepare
  from ptcg_lab.training_checkpoint import load_training_checkpoint
  from ptcg_lab.rl_resume import resume_journal
  from ptcg_lab.io import sha256
  from ptcg_lab.framework_v2_checkpoint_cadence import load_profile
  project=Path(__file__).resolve().parents[1]
  state=read_json(project/'research/autonomy/state.json')['forward_phases']['TR17']
  for arm in ('A','B'):
   with self.subTest(arm=arm),tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp).resolve();job=root/'actual_parent_CPU_only';(job/'control/inputs').mkdir(parents=True)
    ref=state['arms'][arm]['CPU_fork_candidate'];src=project/ref['path'];dest=job/'control/inputs/TR17-fork.pt'
    shutil.copyfile(src,dest)
    training=read_json(project/state['arms'][arm]['training_template']['path'])
    manifest={'TR13_runtime_scope':{'authorization':AUTH,'arm':arm,'absolute_unique_target':TARGET,'CPU_quota_cores':4,
      'memory_max_bytes':48*2**30,'maximum_reliable_commit_gap_seconds':800,'commit_reserve_seconds':60,'execution_limit_seconds':3600},
     'mode':'derived_scientific','new_diagnostic_identity':'TR17','TR17_arm':arm,'training_config':training,'reserved_future_bytes':2*2**30,
     'TR17_fork_input':{**ref,'bytes':src.stat().st_size},'engineering_only':True,'TR17_native_acceptance':True,
     'TR17_engineering_case':'cut','framework_v2_checkpoint_cadence':load_profile(project),
     'framework_v3_manifest_sha256':'f'*64,'framework_v3_optimizations':{},'shared_capacity':state['resource_profile']}
    with patch('ptcg_lab.server_workspace.admit'):
     config=prepare(root,job,{'lease_epoch':1},manifest,training['engine_manifest_sha256'])
    loaded=load_training_checkpoint(job,config['archive_restore'],1);value=loaded['saved']
    resume=resume_journal(job,value,config['archive_restore'],loaded['digest'])
    self.assertEqual(value['unique_PPO_trained_decisions'],839120)
    self.assertEqual(value['version'],107)
    self.assertEqual(resume['decisions'],[]);self.assertEqual(resume['next_series_id'],0)
    self.assertEqual(value['inherited_pending_remaining'],0)
    self.assertIn('-engineering-',value['decision_namespace'])
    self.assertEqual(sha256(src),ref['sha256'])
 def test_next_step_comparison_rejects_nan_and_discrete_drift(self):
  import torch
  from ptcg_lab.tr17_gpu_checks import error
  self.assertLess(error({'x':torch.tensor([1.])},{'x':torch.tensor([1.000001])}),5e-6)
  for left,right in [(torch.tensor([float('nan')]),torch.tensor([0.])),({'step':1},{'step':2})]:
   with self.assertRaises(ValueError):error(left,right)
 def test_bounded_lossless_realistic_payload_and_corruption(self):
  value={'files':{'ptcg_lab/module.py':{'sha256':'a'*64,'base64':base64.b64encode(b'x'*1048600).decode()}},'keep':17}
  packed=pack_initialization(value)
  self.assertEqual(unpack_initialization(packed),value)
  corrupt=copy.deepcopy(packed);corrupt['files_zlib']['sha256']='0'*64
  with self.assertRaises(ValueError):unpack_initialization(corrupt)
  corrupt=copy.deepcopy(packed);corrupt['files_zlib']['base64']=base64.b64encode(zlib.compress(b'x'*(SOURCE_ENVELOPE_MAX+1))).decode()
  with self.assertRaises(ValueError):unpack_initialization(corrupt)
  corrupt=copy.deepcopy(packed);corrupt['files_zlib']['base64']=base64.b64encode(base64.b64decode(corrupt['files_zlib']['base64'])+b'trailing').decode()
  with self.assertRaises(ValueError):unpack_initialization(corrupt)
 def test_exact_checker_binding(self):
  raw=json.dumps({'runtime_sources':{'ptcg_lab/a.py':'a'*64}}).encode()
  manifest={'framework_v3_manifest_base64':base64.b64encode(raw).decode(),'framework_v3_manifest_sha256':hashlib.sha256(raw).hexdigest()}
  self.assertEqual(runtime_checker_hashes(manifest),{'ptcg_lab/a.py':'a'*64})
  manifest['framework_v3_manifest_sha256']='0'*64
  with self.assertRaises(ValueError):runtime_checker_hashes(manifest)
 def test_remote_arm_resources_and_target_are_not_relaxable(self):
  scope={'authorization':AUTH,'arm':'B','absolute_unique_target':TARGET,'CPU_quota_cores':4,'memory_max_bytes':48*2**30,
    'maximum_reliable_commit_gap_seconds':800,'commit_reserve_seconds':60,'execution_limit_seconds':3600}
  self.assertEqual(validate_remote(scope,'derived_scientific','TR17'),3600)
  for key,value in [('arm','C'),('absolute_unique_target',TARGET+1),('CPU_quota_cores',8),('maximum_reliable_commit_gap_seconds',900),('execution_limit_seconds',float('inf'))]:
   with self.subTest(key=key),self.assertRaises(ValueError):validate_remote(dict(scope,**{key:value}),'derived_scientific','TR17')
 def test_frozen_arm_configuration_including_B_schema(self):
  for arm in ('A','B'):
   state=read_json('research/autonomy/state.json')['forward_phases']['TR17']
   config=read_json(state['arms'][arm]['training_template']['path'])
   validate_training(config,arm)
   for key,value in [('seed',10),('amp',True),('target_decisions',TARGET+1)]:
    with self.subTest(arm=arm,key=key),self.assertRaises(ValueError):validate_training(dict(config,**{key:value}),arm)
   config['ppo']['epochs']=3
   with self.assertRaises(ValueError):validate_training(config,arm)

if __name__=='__main__':unittest.main()
