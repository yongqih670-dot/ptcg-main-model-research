"""Real native-input parity and disposable next-step cold-process comparisons."""
import argparse,copy,json,math,os,time
from pathlib import Path
import numpy as np
import torch
from .io import atomic_json,read_json,sha256,utcnow
from .framework_v2_training import semantic_digest,NativeCheckpoints
from .nt1_rl_core import load_full_actor,optimizer_for,rng_state,restore_rng,ppo_step,merged_scores
from . import nt1_transaction as transaction

def cpu(value):
 if torch.is_tensor(value):return value.detach().cpu().clone()
 if isinstance(value,dict):return {k:cpu(v) for k,v in value.items()}
 if isinstance(value,list):return [cpu(v) for v in value]
 if isinstance(value,tuple):return tuple(cpu(v) for v in value)
 return copy.deepcopy(value)

def error(left,right):
 if torch.is_tensor(left):
  if not torch.is_tensor(right) or left.shape!=right.shape or left.dtype!=right.dtype:raise ValueError('Next-step tensor schema differs')
  a=left.detach().cpu();b=right.detach().cpu()
  if a.is_floating_point():
   if not torch.isfinite(a).all() or not torch.isfinite(b).all():raise ValueError('Nonfinite next-step state')
   return float((a.double()-b.double()).abs().max()) if a.numel() else 0.
  if not torch.equal(a,b):raise ValueError('Next-step integer state differs')
  return 0.
 if isinstance(left,np.ndarray):
  if not np.array_equal(left,right):raise ValueError('Next-step numpy RNG/cursor differs')
  return 0.
 if isinstance(left,dict):
  if not isinstance(right,dict) or set(left)!=set(right):raise ValueError('Next-step dictionary schema differs')
  return max((error(left[k],right[k]) for k in left),default=0.)
 if isinstance(left,(tuple,list)):
  if type(left)!=type(right) or len(left)!=len(right):raise ValueError('Next-step sequence schema differs')
  return max((error(a,b) for a,b in zip(left,right)),default=0.)
 if type(left) is float:
  if not math.isfinite(left) or not math.isfinite(right):raise ValueError('Nonfinite next-step scalar')
  return abs(left-right)
 if left!=right:raise ValueError('Next-step discrete state differs')
 return 0.

def step(model,optimizer,decisions,partial,settings,stop,implementation=ppo_step):
 chosen=transaction.next_batch(partial,settings['epochs'])
 if chosen is None:raise ValueError('Engineering cut needs an unexecuted next optimizer batch')
 metrics=implementation(model,optimizer,[decisions[i] for i in chosen],partial['advantages'][chosen],partial['returns'][chosen],stop,
  clip=settings['clip'],entropy_coef=settings['entropy_coefficient'],value_coef=settings['value_loss_coefficient'],
  max_grad_norm=settings['max_grad_norm'],target_kl=settings['target_kl'],normalize_advantages=False,
  critic_updates_shared_trunk=settings.get('critic_updates_shared_trunk',True),record_gradient_components=False)
 transaction.acknowledge(partial,chosen,metrics,settings['epochs'],0)
 return {'model':cpu(model.state_dict()),'optimizer':cpu(optimizer.state_dict()),'rng':cpu(rng_state()),
  'partial':cpu(partial),'indices':chosen.copy(),'metrics':metrics}

def before_optimizer(model,decisions,stop,output,version):
 """Full conditional distributions on real complete B games /48 A decisions."""
 recurrent=bool(getattr(model,'recurrent',False));fixture=decisions if recurrent else decisions[:48]
 if not fixture or any(int(d['policy_version'])!=version for d in fixture):raise ValueError('Parity input version differs')
 if recurrent:
  from .nt1_policy_extensions import complete_sequences
  complete_sequences(fixture)
 else:
  from .nt1_sampling import cpu_replica
  replica=cpu_replica(model)
 previous=semantic_digest(rng_state());memory=None;lp_error=0.;value_error=0.;prob_error=0.;full_logit_error=0.;count=0
 with torch.no_grad():
  for decision in fixture:
   if recurrent and decision['sequence_start']:memory=None
   selected=0.
   for j,item in enumerate(decision['steps']):
    hook=getattr(model,'_checkpoint_safe_point',None)
    if hook is not None:hook()
    rows=torch.from_numpy(item['rows']).to(next(model.parameters()).device)
    if recurrent:scores,values,memory=model.forward_step(rows,memory,advance=j==0)
    else:scores,values=model.forward_eval(rows)
    dist=torch.distributions.Categorical(logits=merged_scores(scores,item['mapping'],item['n'],stop).double())
    selected+=float(dist.logits[item['target']])
    if recurrent:old=torch.as_tensor(item['old_full_logp'],device=dist.logits.device)
    else:
     cs,cv=replica.forward_eval(rows.cpu())
     old=torch.distributions.Categorical(logits=merged_scores(cs,item['mapping'],item['n'],stop).double()).logits.to(dist.logits.device)
    if old.shape!=dist.logits.shape or not torch.isfinite(dist.logits).all() or not torch.isfinite(old).all():raise ValueError('Nonfinite/malformed real action distribution')
    if not torch.equal(dist.logits<-1e8,old<-1e8):raise ValueError('Real CPU/GPU legal action support differs')
    if abs(float(old.exp().sum())-1.)>1e-6:raise ValueError('Stored complete old action distribution is not normalized')
    full_logit_error=max(full_logit_error,float((dist.logits-old).abs().max()))
    prob_error=max(prob_error,float((dist.probs-old.exp()).abs().max()))
    if j==0:value_error=max(value_error,abs(float(values[0,0])-decision['old_value']))
    count+=1
   lp_error=max(lp_error,abs(selected-decision['old_logp']))
   if decision['terminal']:memory=None
 if semantic_digest(rng_state())!=previous:raise ValueError('Input parity consumed learner RNG')
 metrics={'complete':False,'version':version,'real_decisions':len(fixture),'conditional_steps':count,
  'all_action_probability_max_abs':prob_error,'full_action_logp_max_abs':full_logit_error,
  'selected_logp_max_abs':lp_error,'value_max_abs':value_error,'tolerance':1e-4,'no_RNG_draws':True,
  'full_complete_game_hidden_replay':recurrent}
 try:validate_parity_metrics(metrics)
 except ValueError:
  atomic_json(Path(output)/'NT1-real-input-parity-failed.json',metrics);raise
 metrics['complete']=True
 atomic_json(Path(output)/'NT1-real-input-parity.json',metrics)
 return metrics

def validate_parity_metrics(metrics):
 """Frozen section4: all action probabilities, selected logp and value,1e-4."""
 keys=('all_action_probability_max_abs','selected_logp_max_abs','value_max_abs')
 if any(not math.isfinite(metrics[k]) or metrics[k]>1e-4 for k in keys):
  raise ValueError('Frozen real CPU/GPU action probability/selected logp/value parity exceeds1e-4: '+json.dumps(metrics))
 if not math.isfinite(metrics['full_action_logp_max_abs']):raise ValueError('Nonfinite full old log distribution')

def capture(model,optimizer,decisions,partial,features,config,output,backend,outbox):
 """After a durable positive cut, compare uninterrupted repeats; restore exactly."""
 if config.get('NT1_public_rule_GPU_mask_replay'):
  from .nt1_public_effect_checks import gpu_mask_replay
  gpu_mask_replay(model,decisions,features,output,partial)
 output=Path(output);original={'model':cpu(model.state_dict()),'optimizer':cpu(optimizer.state_dict()),'rng':cpu(rng_state())}
 before=semantic_digest(original);began=time.monotonic();results=[]
 try:
  for repeat in range(2):
   model.load_state_dict(original['model']);optimizer.load_state_dict(copy.deepcopy(original['optimizer']));restore_rng(original['rng'])
   results.append(step(model,optimizer,decisions,copy.deepcopy(partial),config['ppo'],features.b.STOP))
  baseline=error(results[0],results[1])
  if baseline>5e-6:raise ValueError('Uninterrupted GPU repeatability exceeds frozen5e-6 tolerance')
  original_A=None
  reference=backend.objects.put(lambda stream:torch.save(results[0],stream),128*2**20,'data')
  if outbox:outbox.queue(reference['path'],reference['sha256'])
  atomic_json(output/'NT1-next-step-reference.json',{'at':utcnow(),'arm':config['NT1_arm'],'object':reference,
   'before_model_optimizer_RNG_semantic_sha256':before,'uninterrupted_repeatability_max_abs':baseline,
   'original_A_same_input_max_abs':error(results[0],original_A) if original_A is not None else None,
   'reference_complete_semantic_sha256':semantic_digest(results[0]),'sequence_cursor':{'epoch':partial['epoch'],'offset':partial['offset']},
   'reference_steps_disposable_not_scientific':True,'seconds':time.monotonic()-began})
 finally:
  optimizer.zero_grad(set_to_none=True);model.load_state_dict(original['model']);optimizer.load_state_dict(copy.deepcopy(original['optimizer']));restore_rng(original['rng'])
  if semantic_digest({'model':cpu(model.state_dict()),'optimizer':cpu(optimizer.state_dict()),'rng':cpu(rng_state())})!=before:
   raise ValueError('Engineering reference failed to restore the original positive partial state')


def audit_bptt(model,decisions,features,output):
 from .nt1_policy_extensions import complete_sequences
 from .nt1_rl_core import evaluate_sequences
 groups=complete_sequences(decisions);group=next((g for g in groups if len(g)>1),None)
 if group is None:raise ValueError('Actual recurrent gradient audit needs a multi-decision complete game')
 captured=[];original=model.forward_step
 def tracked(*args,**kwargs):
  scores,values,memory=original(*args,**kwargs)
  if kwargs.get('advance',True):memory.retain_grad();captured.append(memory)
  return scores,values,memory
 model.forward_step=tracked
 try:
  model.zero_grad(set_to_none=True)
  logp,values,_=evaluate_sequences(model,[decisions[i] for i in group],features.b.STOP)
  (logp[1]+.5*values[1]).backward()
  early=captured[0].grad
  norms={name:float(parameter.grad.double().norm()) for name,parameter in model.named_parameters()
   if parameter.grad is not None and (name.startswith('memory.') or name.startswith('zone_attention.'))}
  if early is None or not torch.isfinite(early).all() or not torch.count_nonzero(early):raise ValueError('Gradient did not cross the preceding decision hidden state')
  if not any(v>0 for k,v in norms.items() if k.startswith('memory.')) or not any(v>0 for k,v in norms.items() if k.startswith('zone_attention.')):
   raise ValueError('Real full BPTT did not reach both GRU and zone modules')
  atomic_json(Path(output)/'NT1-real-full-BPTT.json',{'at':utcnow(),'complete':True,'actual_complete_game_decisions':len(group),
   'loss_on_second_decision_reaches_first_hidden':True,'first_hidden_gradient_norm':float(early.double().norm()),
   'GRU_and_zone_gradient_norms':norms,'hidden_detached_or_TBPTT':False,'optimizer_steps_executed':0})
 finally:model.forward_step=original;model.zero_grad(set_to_none=True)


class NativeAdapterComparison:
 """First disposable native BO3 exercises the actual deployment adapter too."""
 def __init__(self,opponent,source,config,seat,output):
  from .public_agent import create_agent
  from .nt1_memory_agent import ZoneMemoryAgent
  spec=read_json(Path(source)/config['bundle_path']/'spec.json')
  self.adapter=create_agent(spec,opponent.deck,seat,config['seed'])
  if not isinstance(self.adapter,ZoneMemoryAgent):raise ValueError('B dispatch did not select ZoneMemoryAgent')
  self.primary=opponent;self.deck=opponent.deck;self.identity=opponent.identity;self.output=Path(output)
  self.rounds=set();self.calls=0;self.nonforced=0;self.hidden_error=0.
  from .nt1_damage_audit import PublicDamageAudit
  self.damage_audit=PublicDamageAudit()
 def choose(self,obs):
  self.damage_audit.observe(obs)
  action=self.primary.choose(obs)
  self.damage_audit.expect(obs,self.primary.tracker,action)
  # These fields are not actor inputs and must have no influence on this API.
  poison=copy.deepcopy(obs);poison.update(visualization={'opponent_hand':[999999]},
   rewards=[9999,-9999],future={'hidden_deck_order':[999999]},oracle={'future_winner':99})
  observed=self.adapter.choose(poison)
  if observed!=action:raise ValueError('Native deployment adapter and frozen greedy policy disagree')
  self.calls+=1;self.rounds.add(obs['current']['round'])
  if self.primary.tracker is self.adapter.tracker:raise ValueError('Adapter and opponent share player memory')
  left=getattr(self.primary.tracker,'_policy_memory',None);right=getattr(self.adapter.tracker,'_policy_memory',None)
  if (left is None)!=(right is None):raise ValueError('Forced action/reset memory differs')
  if left is not None:
   self.nonforced+=1;self.hidden_error=max(self.hidden_error,error(left,right))
   if self.hidden_error>1e-6:raise ValueError('Native adapter hidden state differs')
  return action
 def close(self):
  self.primary.close();self.adapter.close()
  damage=self.damage_audit.result()
  atomic_json(self.output/'NT1-native-public-damage-audit.json',damage)
  if damage['mismatches']:raise ValueError('Actual public dynamic damage/KO differs from native HP logs')
  if self.calls==0 or len(self.rounds)<2 or self.adapter.tracker is not None:raise ValueError('Native BO3 adapter reset proof incomplete')
  atomic_json(self.output/'NT1-native-adapter-comparison.json',{'at':utcnow(),'complete':True,
   'whole_BO3_action_calls':self.calls,'actual_rounds':sorted(self.rounds),'tracked_memory_calls':self.nonforced,
   'maximum_hidden_error':self.hidden_error,'greedy_actions_equal':True,'actual_zone_memory_dispatch':True,
   'opaque_private_future_fields_ignored':True,'player_memory_isolated':True,'round_reset_and_close_verified':True})

def main():
 parser=argparse.ArgumentParser();parser.add_argument('--ticket',required=True);args=parser.parse_args()
 from .server_workspace import owned_root,inside
 from .nt1_framework import admitted_switches,storage_ceiling
 from .nt1_scope import validate_remote
 from .rl_resume import resume_journal
 from .training_control import TrainingControl
 ticket=read_json(args.ticket);root=owned_root(ticket['project_root'],ticket['project_id']);job=inside(root,ticket['job_directory'])
 validate_remote(ticket['TR13_runtime_scope'],ticket['mode'],ticket['new_diagnostic_identity'])
 config=read_json(job/'payload-config.json');switches=admitted_switches(config,job)
 if not config.get('NT1_native_acceptance') or config['NT1_engineering_case'] not in ('cut','check_cut'):raise ValueError('Next-step replay is engineering cut only')
 torch.set_num_threads(2);torch.backends.cuda.matmul.allow_tf32=False
 control=TrainingControl(job,job.name,ticket['lease_epoch'],float(os.environ['PTCG_JOB_DEADLINE_UNIX']),lambda *a,**k:None,optimizations=switches)
 control.wait(150)
 backend=NativeCheckpoints(job,ticket['lease_epoch'],config['framework_v2_checkpoint_cadence'],capacity_root=root,
  hard_bytes=storage_ceiling(ticket),retained_bytes=config.get('readonly_retained_bytes',0),optimizations=switches)
 try:
  value,point=backend.restore();partial=value['partial_ppo']
  if partial is None or partial['positive_optimizer_steps']<1:raise ValueError('Actual positive CUDA partial required')
  model,features,_=load_full_actor(job/'control'/config['bundle_path'],config['parent_model_sha256'],'cuda',reset_value=False,model_extensions=config.get('model_extensions'))
  settings=config['ppo'];optimizer=optimizer_for(model,settings['actor_learning_rate'],settings['value_head_learning_rate'])
  model.load_state_dict(value['model']);optimizer.load_state_dict(value['optimizer']);restore_rng(value['rng'])
  current={'model':cpu(model.state_dict()),'optimizer':cpu(optimizer.state_dict()),'rng':cpu(rng_state())}
  reference=read_json(job/'NT1-next-step-reference.json')
  if semantic_digest(current)!=reference['before_model_optimizer_RNG_semantic_sha256']:raise ValueError('Actual cold pre-step state differs')
  ref=reference['object'];backend.objects.evidence.verify(ref,fresh=True)
  with backend.objects.reader.open(job/ref['path']) as stream:expected=torch.load(stream,map_location='cpu',weights_only=False)
  if semantic_digest(expected)!=reference['reference_complete_semantic_sha256']:raise ValueError('Uninterrupted reference changed')
  resume=resume_journal(job,value,config['archive_restore']);decisions=resume['decisions']
  transaction.validate(partial,len(decisions),settings['epochs'],decisions=decisions)
  # All construction/reading is complete before exact saved streams are restored.
  restore_rng(value['rng']);observed=step(model,optimizer,decisions,copy.deepcopy(partial),settings,features.b.STOP)
  difference=error(expected,observed)
  if difference>5e-6:raise ValueError('Actual cold next-step continuation exceeds5e-6')
  row={'at':utcnow(),'complete':True,'fresh_process':True,'engineering_only':True,'scientific_decision_credit':0,
   'arm':config['NT1_arm'],'real_native_complete_decisions':len(decisions),'source_generation':point['generation'],
   'model_optimizer_all_RNG_before_step_exact':True,'sequence_permutation_cursor_coverage_preserved':True,
   'cold_next_step_max_abs':difference,'tolerance':5e-6,
   'uninterrupted_repeatability_max_abs':reference['uninterrupted_repeatability_max_abs'],
   'original_A_same_input_max_abs':reference['original_A_same_input_max_abs'],'new_scientific_updates':0}
  atomic_json(job/'NT1-cold-next-step-comparison.json',row)
 finally:backend.close()

if __name__=='__main__':main()
