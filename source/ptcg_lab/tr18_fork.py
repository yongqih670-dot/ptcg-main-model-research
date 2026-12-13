"""Real v107 CPU fork preparation: no optimizer step, native game or science."""
from pathlib import Path
import copy,gzip,hashlib,io,json,random,time
import numpy as np
import torch
from .io import read_json,atomic_json,sha256,utcnow
from .tensor_io import atomic_torch_save
from .framework_v2_training import semantic_digest
from .tr18_rl_core import load_full_actor,optimizer_for,merged_scores
from .tr18_policy_extensions import ZoneMemoryPolicy

def cpu_rng(seed):
 random.seed(seed);np.random.seed(seed);torch.manual_seed(seed)
 return {'python':random.getstate(),'numpy':np.random.get_state(),'torch':torch.get_rng_state().clone(),'cuda':[]}

def load_original(root,row):
 ack=row['ack'];path=(root/row['archive_root']/ack['archive_relative']).resolve()
 if not path.is_relative_to(root) or path.is_symlink():raise ValueError('Compressed input escaped project')
 if path.stat().st_size!=ack['storage']['bytes'] or sha256(path)!=ack['storage']['sha256']:
  raise ValueError('Encoded accepted source changed')
 raw=gzip.decompress(path.read_bytes())
 if len(raw)!=ack['bytes'] or hashlib.sha256(raw).hexdigest()!=ack['sha256']:
  raise ValueError('Original accepted bytes changed')
 return torch.load(io.BytesIO(raw),map_location='cpu',weights_only=False)

def run(config,output):
 output=Path(output);root=Path(config['project_path']).resolve();started=time.monotonic()
 if config.get('engineering_only') is not True or config.get('forward_phase')!='TR18':raise ValueError('CPU fork case is engineering only')
 torch.set_num_threads(1)
 for field in ('parent_full_state_audit','parent_archive_catalog'):
  reference=config[field]
  if sha256(root/reference['path'])!=reference['sha256']:raise ValueError('Accepted source binding changed')
 proof=read_json(root/config['parent_full_state_audit']['path']);catalog=read_json(root/config['parent_archive_catalog']['path'])
 if not proof['complete'] or proof['actual_unique']!=839120 or proof['latest_point']['cursor']['version']!=107:
  raise ValueError('Only complete accepted v107 is the new fork parent')
 if not catalog['all_full_raw_and_encoded_SHA256_verified'] or not proof['two_recovery_points_retained']:
  raise ValueError('Original full recovery proof incomplete')
 rows={x['sha256']:x for x in catalog['objects']};point=proof['latest_point']
 state=load_original(root,rows[point['model']['object']['sha256']]);tail=load_original(root,rows[point['tail']['sha256']])
 if tail.get('partial_ppo') is not None or tail['unique_PPO_trained_decisions']!=839120:
  raise ValueError('Fork parent has a partial PPO or different effective count')
 if len(tail['updates'])!=107:raise ValueError('Parent complete-update prefix differs')
 model_hash=config['parent_model_sha256'];bundle=Path(__file__).resolve().parents[1]/config['bundle_path']
 parent,features,_=load_full_actor(bundle,model_hash,device='cpu',reset_value=False)
 if semantic_digest(parent.state_dict())!=semantic_digest(state['model']):raise ValueError('Export differs from complete actor/value')
 settings=config['ppo'];arms={};models={};optimizers={}
 for arm in ('D0','D1'):
  model,_,_=load_full_actor(bundle,model_hash,device='cpu',reset_value=False)
  if arm=='D1':
   with torch.random.fork_rng(devices=[]):
    torch.manual_seed(2026110602);model=ZoneMemoryPolicy(model,features.b,{'zone_readout':True,'heads':4,'memory_size':128})
  model.eval();optimizer=optimizer_for(model,settings['actor_learning_rate'],settings['value_head_learning_rate'])
  if arm=='D0':
   optimizer.load_state_dict(state['optimizer'])
   if semantic_digest(model.state_dict())!=semantic_digest(state['model']) or semantic_digest(optimizer.state_dict())!=semantic_digest(state['optimizer']):
    raise ValueError('A actor/value/Adam inherited values differ')
  elif optimizer.state_dict()['state']:raise ValueError('B must begin with a new empty Adam')
  if arm=='D1' and semantic_digest(model.base.state_dict())!=semantic_digest(state['model']):raise ValueError('B base actor/value differs')
  rng=cpu_rng(2026110600)
  value={'model':model.state_dict(),'optimizer':optimizer.state_dict(),'rng':rng,'cpu_sampler_rng':rng['torch'].clone(),
   'version':107,'trained_decisions':tail['trained_decisions'],'unique_PPO_trained_decisions':839120,
   'decision_accounting':tail['decision_accounting'],'next_series_id':0,'updates':copy.deepcopy(tail['updates']),
   'partial_ppo':None,'inherited_pending_remaining':0,
   'model_state_revision':tail['model_state_revision'] if arm=='D0' else 0,
   'model_extensions':None if arm=='D0' else model.options,'TR18_arm':arm,
   'decision_namespace':'TR18-'+arm+'-science','fork_pending_excluded':4174,
   'fork_parent_proof':config['parent_full_state_audit'],'fork_parent_model_object':point['model']['object'],
   'fork_parent_rng_semantic_sha256':semantic_digest(tail['rng']),
   'GPU_rng_initialized_from_frozen_seed_on_first_admitted_GPU_start':True,
   'new_sampling_seed':2026110600,'model_schema':model.metadata() if arm=='D1' else {'version':'full-inherited-blind-conditional-v3'}}
  path=output/f'fork-{arm}.pt';atomic_torch_save(path,value)
  roundtrip=torch.load(path,map_location='cpu',weights_only=False)
  if semantic_digest(roundtrip)!=semantic_digest(value):raise ValueError('Complete CPU fork serialization differs')
  models[arm]=model;optimizers[arm]=optimizer
  arms[arm]={'path':str(path),'sha256':sha256(path),'bytes':path.stat().st_size,
   'complete_CPU_state_semantic_sha256':semantic_digest(value),
   'actor_value_semantic_sha256':semantic_digest(model.state_dict()),'optimizer_semantic_sha256':semantic_digest(optimizer.state_dict()),
   'parent_actor_value_exact':True,'parent_Adam_exact':arm=='D0','new_empty_Adam':arm=='D1',
   'pending_decisions':0,'excluded_preserved_parent_pending':4174,'new_namespace':value['decision_namespace'],
   'CPU_rng_seed':2026110600,'new_modules_seed':2026110602 if arm=='D1' else None,'optimizer_steps_executed':0,
   'model_schema':value['model_schema'],'GPU_state_not_yet_accepted':True}
 # Reuse representative real parent rollout rows for same-input zero-update
 # parity only. These old pending trajectories never become TR18 rollout data.
 expected=tail['archive_state']['live_expected'][0]
 trajectory=load_original(root,rows[expected['trajectory_sha256']]);decisions=trajectory['decisions']
 maxima={arm:{'all_action_probability_abs':0.,'selected_logp_abs':0.,'value_abs':0.} for arm in ('D0','D1')}
 memory=None;steps=0
 for decision in decisions[:16]:
  for conditional,item in enumerate(decision['steps']):
   tensor=torch.from_numpy(item['rows']);mapping=item['mapping'];n=item['n'];target=item['target']
   with torch.no_grad():
    base_scores,base_values=parent.forward_eval(tensor)
    base_logits=merged_scores(base_scores,mapping,n,features.b.STOP)
    baseline=torch.distributions.Categorical(logits=base_logits.double())
    for arm in ('D0','D1'):
     if arm=='D0':scores,values=models[arm].forward_eval(tensor)
     else:scores,values,memory=models[arm].forward_step(tensor,memory,advance=conditional==0)
     distribution=torch.distributions.Categorical(logits=merged_scores(scores,mapping,n,features.b.STOP).double())
     deltas={'all_action_probability_abs':float((distribution.probs-baseline.probs).abs().max()),
      'selected_logp_abs':float((distribution.logits[target]-baseline.logits[target]).abs()),
      'value_abs':float((values-base_values).abs().max())}
     if not all(np.isfinite(v) for v in deltas.values()):raise ValueError('Nonfinite real-input parity')
     for name,value in deltas.items():maxima[arm][name]=max(maxima[arm][name],value)
   steps+=1
  if decision['terminal']:memory=None
 if not steps or any(value>1e-6 for metrics in maxima.values() for value in metrics.values()):
  raise ValueError('Real v107 same-input CPU FP32 action/value parity failed')
 if torch.cuda.is_initialized():raise ValueError('CPU fork preparation unexpectedly initialized CUDA')
 result={'at':utcnow(),'complete':True,'engineering_only':True,'CPU_only':True,'CUDA_initialized':False,
  'source_run_id':proof['source_run_id'],'parent_version':107,'parent_effective_unique':839120,
  'parent_original_full_hash_proof_reused':config['parent_full_state_audit'],'parent_objects_new_full_hash_checked':2,
  'old_pending_only_used_as_read_only_inference_fixture':True,'arms':arms,'same_real_input_steps':steps,
  'same_input_FP32_absolute_errors':maxima,'CPU_tolerance':1e-6,
  'all_parent_model_value_and_A_Adam_fields_exact':True,'fork_CPU_states_roundtrip_exact':True,
  'scientific_decision_credit':0,'optimizer_steps_executed':0,'new_sampled_decisions':0,
  'both_native_GPU_and_sequence_PPO_runtime_acceptance_still_pending':True,'seconds':time.monotonic()-started}
 atomic_json(output/'TR18-CPU-FORK-ACCEPTED.json',result);atomic_json(output/'metrics.json',result)

