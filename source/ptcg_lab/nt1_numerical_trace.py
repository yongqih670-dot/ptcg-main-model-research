"""Zero-update source localization; every intervention retains the frozen gate."""
import argparse,copy,time,types
from pathlib import Path
import torch
from .io import read_json,atomic_json,utcnow
from .framework_v2_training import semantic_digest
from .ppo_accounting import checkpoint_decisions
from .nt1_rl_core import load_full_actor,optimizer_for,restore_rng,rng_state,merged_scores
from .nt1_gpu_checks import before_optimizer
from .nt1_sampling import cpu_replica
from .training_checkpoint import load_training_checkpoint
from .rl_resume import resume_journal
from .training_control import TrainingControl

def map_tensors(value,device):
 if torch.is_tensor(value):return value.to(device)
 if isinstance(value,dict):return {k:map_tensors(v,device) for k,v in value.items()}
 if isinstance(value,tuple):return tuple(map_tensors(v,device) for v in value)
 if isinstance(value,list):return [map_tensors(v,device) for v in value]
 return value

def tensors(value):
 if torch.is_tensor(value):return [value.detach().cpu().clone()]
 if isinstance(value,dict):return [t for v in value.values() for t in tensors(v)]
 if isinstance(value,(tuple,list)):return [t for v in value for t in tensors(v)]
 return []

def max_error(left,right):
 if len(left)!=len(right) or any(a.shape!=b.shape for a,b in zip(left,right)):
  raise ValueError('Layer trace schema differs')
 return max((float((a.double()-b.double()).abs().max()) if a.numel() else 0. for a,b in zip(left,right)),default=0.)

def selected_trace(model,decisions,stop):
 original=model.forward_step;flat=[(i,j,s) for i,d in enumerate(decisions) for j,s in enumerate(d['steps'])]
 record={'calls':0,'selected':0.,'worst':None,'conditional':[]}
 def wrapped(rows,memory=None,*,advance=True):
  scores,values,memory=original(rows,memory,advance=advance)
  i,j,item=flat[record['calls']];record['calls']+=1
  dist=torch.distributions.Categorical(logits=merged_scores(scores,item['mapping'],item['n'],stop).double())
  selected=float(dist.logits[item['target']]);old=float(item['old_full_logp'][item['target']])
  record['selected']+=selected;record['conditional'].append(abs(selected-old))
  if j==len(decisions[i]['steps'])-1:
   error=abs(record['selected']-decisions[i]['old_logp'])
   if record['worst'] is None or error>record['worst']['selected_error']:
    d=decisions[i];record['worst']={'decision_index':i,'conditional_index':max(range(len(record['conditional'])),key=record['conditional'].__getitem__),
     'selected_error':error,'new_selected_logp':record['selected'],'old_selected_logp':d['old_logp'],
     'series_id':d['series_id'],'round':d['round'],'sequence_index':d['sequence_index'],
     'conditional_errors':list(record['conditional'])}
   record['selected']=0.;record['conditional']=[]
  return scores,values,memory
 model.forward_step=wrapped
 return record,lambda:setattr(model,'forward_step',original)

def norm_on_CPU(model):
 originals=[]
 def forward(module,value):
  if value.dtype!=torch.float32:raise ValueError('FP32 intervention only')
  return torch.nn.functional.layer_norm(value.cpu(),module.normalized_shape,
   module.weight.cpu() if module.weight is not None else None,
   module.bias.cpu() if module.bias is not None else None,module.eps).to(value.device)
 for module in model.modules():
  if isinstance(module,torch.nn.LayerNorm):
   originals.append((module,module.forward));module.forward=types.MethodType(forward,module)
 return lambda:[setattr(module,'forward',original) for module,original in originals]

def layer_trace(GPU,CPU,decisions,worst,control):
 from .nt1_policy_extensions import complete_sequences
 group=next(g for g in complete_sequences(decisions) if worst['decision_index'] in g)
 selected_names={'base.attack_mlp','base.skill_mlp','base.card_mlp','base.token_proj','base.global_mlp','base.dec_mlp',
  'base.bcast','base.ln_f','base.q_mlp','base.score_mlp','base.value_mlp','zone_projection','memory','memory_projection',
  'option_projection','policy_residual','value_residual'}
 rows={};snapshots={};active={'value':False};handles=[]
 for label,model in [('CPU',CPU),('GPU',GPU)]:
  snapshots[label]={}
  for name,module in model.named_modules():
   if name not in selected_names and not (name.startswith('base.blocks.') and name.count('.')==3):continue
   def hook(module,inputs,output,_name=name,_label=label):
    if active['value']:snapshots[_label][_name]={'input':tensors(inputs),'output':tensors(output)}
   handles.append(module.register_forward_hook(hook))
  memory=None
  try:
   with torch.no_grad():
    for i in group:
     if i>worst['decision_index']:break
     for j,step in enumerate(decisions[i]['steps']):
      control.wait(90);active['value']=(i,j)==(worst['decision_index'],worst['conditional_index'])
      inp=torch.from_numpy(step['rows']).to(next(model.parameters()).device)
      _,_,memory=model.forward_step(inp,memory,advance=j==0)
      if active['value']:break
     if active['value']:break
  finally:
   active['value']=False
   for handle in handles:handle.remove()
   handles=[]
 for name in snapshots['CPU']:
  c=snapshots['CPU'][name];g=snapshots['GPU'][name]
  rows[name]={'input_max_abs':max_error(c['input'],g['input']),'output_max_abs':max_error(c['output'],g['output']),
   'output_shapes':[list(t.shape) for t in c['output']]}
 return {'worst':worst,'complete_game_length':len(group),'replayed_from_game_start':True,'layers':rows}

def main():
 parser=argparse.ArgumentParser();parser.add_argument('--ticket',required=True);args=parser.parse_args()
 ticket=read_json(args.ticket);job=Path(ticket['job_directory']);cfg=read_json(job/'payload-config.json')
 if cfg.get('NT1_native_acceptance') is not True or cfg.get('NT1_engineering_case')!='parity_diagnosis' or cfg['NT1_arm']!='D1':
  raise ValueError('Registered isolated B zero-update diagnostic only')
 from .nt1_framework import admitted_switches
 switches=admitted_switches(cfg,job)
 control=TrainingControl(job,job.name,ticket['lease_epoch'],float(__import__('os').environ['PTCG_JOB_DEADLINE_UNIX']),lambda *a,**k:None,optimizations=switches)
 control.wait(180);torch.set_num_threads(2)
 saved=load_training_checkpoint(job,cfg['archive_restore'],ticket['lease_epoch'])['saved']
 if saved.get('partial_ppo'):raise ValueError('This root trace requires a pre-optimizer latest full input')
 actual=checkpoint_decisions(saved);version=saved['version']
 if actual!=cfg['segment_start_actual_unique']:raise ValueError('Latest scientific source identity differs')
 model,features,_=load_full_actor(job/'control'/cfg['bundle_path'],cfg['parent_model_sha256'],'cuda',reset_value=False,
  device_guard=lambda:control.wait(180),model_extensions=cfg['model_extensions'])
 settings=cfg['ppo'];optimizer=optimizer_for(model,settings['actor_learning_rate'],settings['value_head_learning_rate'])
 model.load_state_dict(saved['model']);optimizer.load_state_dict(saved['optimizer']);restore_rng(saved['rng'])
 def digest():return semantic_digest({'model':model.state_dict(),'optimizer':optimizer.state_dict(),'rng':rng_state()})
 expected=semantic_digest({'model':saved['model'],'optimizer':saved['optimizer'],'rng':saved['rng']})
 if digest()!=expected:raise ValueError('Exact latest GPU model/Adam/all-RNG restore failed')
 replay=resume_journal(job,saved,cfg['archive_restore']);decisions=replay['decisions'];cursor=replay['next_series_id']
 if not decisions:raise ValueError('Nonempty complete failing input required')
 atomic_json(job/'training-updates.json',saved['updates']);CPU=cpu_replica(model);restore_rng(saved['rng'])
 model._checkpoint_safe_point=lambda:control.wait(90)
 CPU._checkpoint_safe_point=lambda:control.wait(90,gpu_required=False)
 cases=[];worst=None
 def measure(name,subject):
  control.wait(180);out=job/name;out.mkdir();began=time.monotonic()
  atomic_json(job/'progress.json',{'at':utcnow(),'stage':'zero_update_source_trace','case':name,'actual_unique':actual,'pending_decisions':len(decisions),'optimizer_steps_executed':0})
  try:metrics=before_optimizer(subject,decisions,features.b.STOP,out,version)
  except ValueError:
   p=out/'NT1-real-input-parity-failed.json'
   if not p.exists():raise
   metrics=read_json(p)
  if digest()!=expected:raise ValueError('Diagnostic altered source weights/Adam/RNG')
  cases.append({'case':name,'seconds':time.monotonic()-began,'metrics':metrics})
  atomic_json(job/'NT1-numerical-parity-diagnosis-progress.json',{'at':utcnow(),'cases':cases})
 measure('original_CPU',CPU)
 trace,undo=selected_trace(model,decisions,features.b.STOP)
 try:measure('current_FP32_GPU',model)
 finally:undo()
 worst=trace['worst']
 traced=layer_trace(model,CPU,decisions,worst,control)
 atomic_json(job/'NT1-layer-source-trace.json',traced)
 with torch.no_grad():static=map_tensors(CPU.base._card_table(),'cuda')
 original=model.base._card_table;model.base._card_table=lambda:static
 try:measure('CPU_static_tables_GPU_remainder',model)
 finally:model.base._card_table=original
 undo=norm_on_CPU(model)
 try:measure('CPU_normalization_GPU_remainder',model)
 finally:undo()
 original=model.base._core
 def CPU_core(rows):return map_tensors(CPU.base._core(rows.cpu()),rows.device)
 model.base._core=CPU_core
 try:measure('CPU_inherited_core_GPU_extensions',model)
 finally:model.base._core=original
 if digest()!=expected:raise ValueError('Source state/RNG changed')
 report={'at':utcnow(),'complete':True,'engineering_only':True,'scientific_decision_credit':0,
  'source_run_id':cfg['segment_source_run_id'],'source_version':version,'source_actual_unique':actual,
  'source_model_Adam_all_RNG_exact_and_unchanged':True,'pending_decisions':len(decisions),'cursor':cursor,
  'new_sampled_decisions':0,'optimizer_steps_executed':0,'frozen_tolerance':1e-4,'model_parameters_FP32':True,'AMP_enabled':False,
  'cases':cases,'worst_current_GPU':worst,'layer_source_trace':traced,
  'interventions_are_no_gradient_counterfactuals_not_production_or_PPO_acceptance':True,'promotion_eligible':False}
 atomic_json(job/'NT1-numerical-parity-diagnosis.json',report)
 atomic_json(job/'latest-exact-GPU-restore.json',{'at':utcnow(),'complete':True,'source_run_id':cfg['segment_source_run_id'],
  'version':version,'actual_unique':actual,'model_optimizer_all_RNG_exact':True,'optimizer_steps_executed':0})

if __name__=='__main__':main()
