"""Exact full B/Adam inheritance and complete-sequence zero-update CPU proof."""
from pathlib import Path
import copy,gzip,hashlib,io,random,time
import numpy as np
import torch
from .io import read_json,atomic_json,sha256,utcnow
from .tensor_io import atomic_torch_save
from .framework_v2_training import semantic_digest
from .nt1_rl_core import load_full_actor,optimizer_for,merged_scores
from .nt1_tactics import GLOBAL_WIDTH,WIDTH

def cpu_rng(seed):
 random.seed(seed);np.random.seed(seed);torch.manual_seed(seed)
 return {'python':random.getstate(),'numpy':np.random.get_state(),'torch':torch.get_rng_state().clone(),'cuda':[]}

def load_original(root,row):
 ack=row['ack'];path=(root/row['archive_root']/ack['archive_relative']).resolve()
 if not path.is_relative_to(root) or path.is_symlink():raise ValueError('Archive path escaped')
 if path.stat().st_size!=ack['storage']['bytes'] or sha256(path)!=ack['storage']['sha256']:raise ValueError('Encoded source hash differs')
 raw=gzip.decompress(path.read_bytes())
 if len(raw)!=ack['bytes'] or hashlib.sha256(raw).hexdigest()!=ack['sha256']:raise ValueError('Original source hash differs')
 return torch.load(io.BytesIO(raw),map_location='cpu',weights_only=False)

def inherit_optimizer(optimizer,parent):
 current=optimizer.state_dict()
 if len(parent['param_groups'])!=2 or len(current['param_groups'])!=4:raise ValueError('Unexpected Adam group schema')
 for old,new in zip(parent['param_groups'],current['param_groups'][:2]):
  if old['params']!=new['params']:raise ValueError('Inherited Adam tensor IDs differ')
 combined={'state':copy.deepcopy(parent['state']),'param_groups':copy.deepcopy(parent['param_groups'])+current['param_groups'][2:]}
 optimizer.load_state_dict(combined)
 actual=optimizer.state_dict()
 if semantic_digest(actual['state'])!=semantic_digest(parent['state']) or semantic_digest(actual['param_groups'][:2])!=semantic_digest(parent['param_groups']):raise ValueError('Inherited Adam changed')
 if any(index in actual['state'] for group in actual['param_groups'][2:] for index in group['params']):raise ValueError('New Adam groups are not empty')

def run(config,output):
 started=time.monotonic();root=Path(config['project_path']).resolve();output=Path(output);torch.set_num_threads(1)
 if config.get('engineering_only') is not True or config.get('forward_phase')!='NT1':raise ValueError('CPU engineering only')
 for name in ('parent_full_state_audit','parent_archive_catalog','parent_binding'):
  reference=config[name]
  if sha256(root/reference['path'])!=reference['sha256']:raise ValueError('Bound parent input changed')
 proof=read_json(root/config['parent_full_state_audit']['path']);catalog=read_json(root/config['parent_archive_catalog']['path']);binding=read_json(root/config['parent_binding']['path'])
 if not proof['complete'] or proof['actual_unique']!=939244 or proof['latest_point']!=binding['latest_point'] or proof['latest_pending_decisions']!=0:raise ValueError('Latest ORIGINAL B v120 required')
 if not catalog['all_full_raw_and_encoded_SHA256_verified'] or not proof['two_recovery_points_retained']:raise ValueError('Parent archive proof incomplete')
 rows={r['sha256']:r for r in catalog['objects']};point=proof['latest_point']
 state=load_original(root,rows[point['model']['object']['sha256']]);tail=load_original(root,rows[point['tail']['sha256']])
 if tail.get('partial_ppo') or tail['unique_PPO_trained_decisions']!=939244 or len(tail['updates'])!=120 or tail['model_state_revision']!=657 or tail['archive_state']['live_expected']:raise ValueError('Parent state counters or pending differ')
 from .tr17_rl_core import load_full_actor as original_load
 bundle=root/config['bundle_path'];parent,features,_=original_load(bundle,config['parent_model_sha256'],reset_value=False,model_extensions={'zone_readout':True,'memory_size':128,'heads':4})
 if semantic_digest(parent.state_dict())!=semantic_digest(state['model']):raise ValueError('Inference export differs from complete B model')
 arms={};models={};initial_new=None;settings=config['ppo']
 for arm,mode in [('D0','zero'),('D1','public')]:
  options={'zone_readout':True,'memory_size':128,'heads':4,'tactical_mode':mode,'hidden_width':128}
  with torch.random.fork_rng(devices=[]):
   torch.manual_seed(2026110902)
   model,_,_=load_full_actor(bundle,config['parent_model_sha256'],reset_value=False,model_extensions=options)
  model.eval();inherited={k:v for k,v in model.state_dict().items() if k in state['model']}
  if semantic_digest(inherited)!=semantic_digest(state['model']):raise ValueError('Any inherited B tensor changed')
  new={k:v for k,v in model.state_dict().items() if k not in state['model']}
  if initial_new is not None and semantic_digest(new)!=initial_new:raise ValueError('D0/D1 new initial parameters differ')
  initial_new=semantic_digest(new)
  optimizer=optimizer_for(model,settings['actor_learning_rate'],settings['value_head_learning_rate']);inherit_optimizer(optimizer,state['optimizer'])
  rng=cpu_rng(2026110901)
  value={'model':model.state_dict(),'optimizer':optimizer.state_dict(),'rng':rng,'cpu_sampler_rng':rng['torch'].clone(),
   'version':120,'trained_decisions':tail['trained_decisions'],'unique_PPO_trained_decisions':939244,'decision_accounting':tail['decision_accounting'],
   'next_series_id':0,'updates':copy.deepcopy(tail['updates']),'partial_ppo':None,'inherited_pending_remaining':0,'model_state_revision':657,
   'model_extensions':options,'NT1_arm':arm,'decision_namespace':'NT1-'+arm+'-science','fork_pending_excluded':0,
   'fork_parent_proof':config['parent_full_state_audit'],'fork_parent_model_object':point['model']['object'],'fork_parent_rng_semantic_sha256':semantic_digest(tail['rng']),
   'GPU_rng_initialized_from_frozen_seed_on_first_admitted_GPU_start':True,'new_sampling_seed':2026110901,'model_schema':model.metadata()}
  path=output/f'fork-{arm}.pt';atomic_torch_save(path,value)
  if semantic_digest(torch.load(path,map_location='cpu',weights_only=False))!=semantic_digest(value):raise ValueError('Full fork roundtrip differs')
  models[arm]=model
  arms[arm]={'path':str(path),'sha256':sha256(path),'bytes':path.stat().st_size,'complete_CPU_state_semantic_sha256':semantic_digest(value),
   'actor_value_semantic_sha256':semantic_digest(model.state_dict()),'optimizer_semantic_sha256':semantic_digest(optimizer.state_dict()),'parent_actor_value_exact':True,
   'parent_Adam_exact':True,'new_Adam_groups_empty':True,'new_parameters_semantic_sha256':initial_new,'pending_decisions':0,'new_namespace':value['decision_namespace'],
   'CPU_rng_seed':2026110901,'new_modules_seed':2026110902,'optimizer_steps_executed':0,'model_schema':model.metadata(),'GPU_state_not_yet_accepted':True}
 # One actual full BO3 of inherited rows, including every conditional pick.
 fixture=next(r for r in catalog['objects'] if r['ack']['object'].startswith('rollouts/'))
 trajectory=load_original(root,fixture);decisions=trajectory['decisions']
 from .nt1_policy_extensions import complete_sequences
 games=complete_sequences(decisions);maxima={arm:{'probability':0.,'selected_logp':0.,'value':0.,'memory':0.} for arm in models};memories={arm:None for arm in models};memory=None;count=0
 generator=np.random.default_rng(2026110902)
 with torch.no_grad():
  for decision in decisions:
   if decision['sequence_start']:memory=None;memories={arm:None for arm in models}
   for j,item in enumerate(decision['steps']):
    old=torch.from_numpy(item['rows']);bs,bv,memory=parent.forward_step(old,memory,advance=j==0)
    bd=torch.distributions.Categorical(logits=merged_scores(bs,item['mapping'],item['n'],features.b.STOP).double())
    for arm,model in models.items():
     extra=np.zeros((len(old),GLOBAL_WIDTH+features.b.MAX_OPTIONS*WIDTH),np.float32)
     if arm=='D1':extra[:]=generator.normal(size=extra.shape).astype(np.float32)
     extended=torch.cat([old,torch.from_numpy(extra)],1);scores,values,memories[arm]=model.forward_step(extended,memories[arm],advance=j==0)
     dist=torch.distributions.Categorical(logits=merged_scores(scores,item['mapping'],item['n'],features.b.STOP).double())
     differences={'probability':float((dist.probs-bd.probs).abs().max()),'selected_logp':abs(float(dist.logits[item['target']]-bd.logits[item['target']])),'value':float((values-bv).abs().max()),'memory':float((memories[arm]-memory).abs().max())}
     for key,value in differences.items():maxima[arm][key]=max(maxima[arm][key],value)
    count+=1
 if not count or any(v>1e-6 or not np.isfinite(v) for arm in maxima.values() for v in arm.values()):raise ValueError('Initial full-sequence parent parity failed')
 if torch.cuda.is_initialized():raise ValueError('CPU proof initialized CUDA')
 result={'at':utcnow(),'complete':True,'engineering_only':True,'CPU_only':True,'CUDA_initialized':False,'source_run_id':proof['source_run_id'],
  'parent_version':120,'parent_effective_unique':939244,'parent_commit':point['commit_id'],'parent_model_revision':657,'arms':arms,'same_real_complete_games':len(games),
  'same_real_decisions':len(decisions),'same_real_conditional_steps':count,'full_sequence_initial_absolute_errors':maxima,'initial_new_parameters_equal':True,
  'all_parent_model_value_GRU_residual_and_Adam_fields_exact':True,'fork_CPU_states_roundtrip_exact':True,'scientific_decision_credit':0,'optimizer_steps_executed':0,
  'both_native_GPU_and_sequence_PPO_runtime_acceptance_still_pending':True,'seconds':time.monotonic()-started}
 atomic_json(output/'NT1-CPU-FORK-ACCEPTED.json',result);atomic_json(output/'metrics.json',result)
