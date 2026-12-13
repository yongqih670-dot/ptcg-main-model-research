"""Full original A/B input distributions; original frozen numerical gates.
Derived exactly from accepted before_optimizer except A uses all decisions.
"""
from pathlib import Path
import torch
from ptcg_lab.tr17_rl_core import rng_state,merged_scores
from ptcg_lab.framework_v2_training import semantic_digest
from ptcg_lab.tr17_gpu_checks import validate_parity_metrics
from ptcg_lab.io import atomic_json
def before_optimizer(model,decisions,stop,output,version):
 """Full conditional distributions on real complete B games /48 A decisions."""
 recurrent=bool(getattr(model,'recurrent',False));fixture=decisions
 if not fixture or any(int(d['policy_version'])!=version for d in fixture):raise ValueError('Parity input version differs')
 if recurrent:
  from ptcg_lab.tr17_policy_extensions import complete_sequences
  complete_sequences(fixture)
 else:
  from ptcg_lab.tr17_sampling import cpu_replica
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
  atomic_json(Path(output)/'TR17-real-input-parity-failed.json',metrics);raise
 metrics['complete']=True
 atomic_json(Path(output)/'TR17-real-input-parity.json',metrics)
 return metrics
