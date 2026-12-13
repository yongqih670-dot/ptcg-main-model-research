"""Disposable real-GPU replay of synthetic unknown-mask variants of native rows.

These tensor stress cases are not new native episodes or scientific samples.
Rule truth is checked separately against actor-visible public observations.
"""
from pathlib import Path
import numpy as np
import torch
from .io import atomic_json,utcnow
from .framework_v2_training import semantic_digest
from .nt1_tactics import GLOBAL_WIDTH,WIDTH,FIELDS
from .nt1_rl_core import rng_state,merged_scores
from .nt1_sampling import cpu_replica

def gpu_mask_replay(model,decisions,features,output,partial):
 if model.options['tactical_mode']!='public':raise ValueError('Forward rule delta replay requires the affected D1 branch')
 if partial is None or partial['positive_optimizer_steps']<1:raise ValueError('An actual committed positive engineering step is required')
 before=semantic_digest(rng_state());replica=cpu_replica(model)
 def useful(item):
  extra=np.asarray(item['rows'])[:,model.observation_size:].reshape(-1,WIDTH)
  return bool((extra[:,FIELDS.index('prize_known')]>0).any() and (extra[:,FIELDS.index('energy_known')]>0).any())
 item=next(item for decision in decisions for item in decision['steps'] if useful(item))
 if not any(torch.count_nonzero(layer[-1].weight) for layer in (model.tactical_policy_residual,model.tactical_value_residual)):
  raise ValueError('Post-positive mask stress requires a genuinely changed tactical output head')
 original=np.asarray(item['rows']);rows=original.copy();base=model.observation_size
 if rows.shape[1]!=base+GLOBAL_WIDTH+model.b.MAX_OPTIONS*WIDTH:raise ValueError('Rule delta changed actor row dimensions')
 variants={'native_row_unchanged':(),
  'unknown_prize_bonus':('prize_known','prizes_3','wins_prizes'),
  'unknown_shield':('exact','damage_300','hp_gap_300','ko_if_resolved','prize_known','prizes_3','wins_prizes','immediate_legal'),
  'unknown_attack_cost':('energy_known','affordable','immediate_legal')}
 checks=[]
 with torch.no_grad():
  for name,fields in variants.items():
   rows=original.copy();extra=rows[:,base:]
   state=extra[:,:GLOBAL_WIDTH].reshape(-1,2,9,4,WIDTH)
   options=extra[:,GLOBAL_WIDTH:].reshape(-1,model.b.MAX_OPTIONS,WIDTH)
   for field in fields:state[...,FIELDS.index(field)]=0.;options[...,FIELDS.index(field)]=0.
   if not np.array_equal(rows[:,:base],original[:,:base]):raise ValueError('Unknown mask probe changed an inherited input channel')
   changed=int(np.count_nonzero(rows[:,base:]!=original[:,base:]))
   if fields and changed==0:raise ValueError('Unknown-mask stress variant did not change any actual tactical input')
   cs,cv,ch=replica.forward_step(torch.from_numpy(rows),None)
   gs,gv,gh=model.forward_step(torch.from_numpy(rows).to(next(model.parameters()).device),None)
   c=torch.distributions.Categorical(logits=merged_scores(cs,item['mapping'],item['n'],features.b.STOP).double())
   g=torch.distributions.Categorical(logits=merged_scores(gs,item['mapping'],item['n'],features.b.STOP).double())
   probability=float((c.probs-g.probs.cpu()).abs().max())
   selected=abs(float(c.logits[item['target']])-float(g.logits[item['target']]))
   value=float((cv-gv.cpu()).abs().max());hidden=float((ch-gh.cpu()).abs().max())
   if not all(np.isfinite(v) for v in (probability,selected,value,hidden)) or max(probability,selected,value)>1e-4 or hidden>1e-6:
    raise ValueError('Actual rule-mask CPU/GPU replay exceeds frozen numerical gates')
   checks.append({'case':name,'changed_tactical_values':changed,'probability_max_abs':probability,'selected_logp_max_abs':selected,'value_max_abs':value,'hidden_max_abs':hidden})
 if semantic_digest(rng_state())!=before:raise ValueError('Rule-mask replay consumed learner RNG')
 result={'at':utcnow(),'complete':True,'real_GPU_execution':True,'actor_variant':'D1','native_base_rows_preserved':True,
  'synthetic_mask_tensor_stress_only':True,'new_native_BO3':0,'scientific_decision_credit':0,'optimizer_steps_executed':0,
  'after_actual_positive_engineering_step':True,'new_tactical_output_head_observed_nonzero':True,'no_RNG_draws':True,'cases':checks}
 atomic_json(Path(output)/'NT1-public-rule-GPU-mask-replay.json',result)
 return result
