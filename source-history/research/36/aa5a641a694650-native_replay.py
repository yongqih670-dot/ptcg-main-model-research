"""Exact public native transcript replay, without a native seed-pairing claim."""
import copy,json,time
from pathlib import Path
import runtime as r

def replay(arm,variant,source,spec,value,mapping,net,features,work):
 import torch
 from ptcg_lab.tr17_sampling import cpu_replica,CPUActorRNG
 from ptcg_lab.tr17_collector import collect_series
 from ptcg_lab.tr17_league import FrozenOpponent
 from ptcg_lab.framework_v2_training import semantic_digest
 from ptcg_lab.io import atomic_json
 frozen=json.loads((r.ROOT/'NATIVE_INPUTS.json').read_text())[arm]
 native=r.PROJECT/'engineering'/frozen['case']/'packet/native'
 trace=native/'public-native-transcript.jsonl'
 if r.sha(trace)!=frozen['raw_transcript_sha256']:raise ValueError('Frozen actual native transcript changed')
 class Replay:
  def __init__(self):self.stream=trace.open();self.messages=0;self.example=None
  def take(self,direction):
   row=json.loads(self.stream.readline());self.messages+=1
   if row['direction']!=direction:raise ValueError('Fixed native IPC order changed')
   return row['value']
  def read(self):
   value=self.take('from_native')
   obs=value.get('observation')
   if self.example is None and obs and len(obs.get('select',{}).get('option',[]))>=2:self.example=copy.deepcopy(obs)
   return value
  def send(self,value):
   if self.take('to_native')!=value:raise ValueError('Action/deck/seat/maintenance differed from actual native trace')
  def close(self):
   self.send({'command':'close'})
   if self.stream.read():raise ValueError('Unconsumed native transcript remains')
   self.stream.close()
 engine=Replay();sampler=cpu_replica(net);stream=CPUActorRNG(value['cpu_sampler_rng'])
 if variant=='candidate':
  from ptcg_lab.tr17_candidate_switches import install_model,NAMES
  install_model(sampler,{'framework_candidate_switches':dict.fromkeys(NAMES,True)})
 deck=list(map(int,(source/'control'/spec['config']['bundle_path']/'deck.csv').read_text(encoding='utf-8-sig').split()))
 rows=[];last_guard=0
 def guard():
  nonlocal last_guard
  if time.monotonic()-last_guard>2:r.guard(240);last_guard=time.monotonic()
 for seat,entry in enumerate([value['league']['snapshots'][-1],value['league']['snapshots'][-2]]):
  ref=mapping[entry['path']]
  if r.sha(source/ref['path'])!=entry['sha256']:raise ValueError('Fixed actual native opponent changed')
  model=copy.deepcopy(sampler);model.load_state_dict(torch.load(source/ref['path'],map_location='cpu',weights_only=True));model.freeze_tables()
  opponent=FrozenOpponent(model,features,deck,dict(entry))
  trajectories,summary=collect_series(engine,sampler,features,deck,opponent,seat,seat,str(value['version']),control=guard,actor_chooser=stream.choose)
  for game in trajectories:
   for decision in game['decisions']:decision['decision_namespace']='framework-v4-native-'+arm
  digest=semantic_digest({'sampler':sampler.state_dict(),'CPU_sampler_rng':stream.state(),'trajectories':trajectories})
  if digest!=frozen['actual_native_BO3'][seat]['full_state_semantic_sha256']:raise ValueError('Fixed native full trajectory or RNG differed')
  rows.append({'seat':seat,'full_state_semantic_sha256':digest,'complete_BO3':True,'decisions':sum(len(x['decisions']) for x in trajectories)})
 engine.close()
 # Explicit synthetic overflow coverage on the full production architecture.
 # These duplicated options are a feature/API fixture, not a legal native game.
 from ptcg_lab.tr17_rl_core import merged_scores
 observation=engine.example
 if observation is None:raise ValueError('No public selection fixture in actual native trace')
 options=observation['select']['option'];n=features.b.STOP+2
 observation['select']['option']=[copy.deepcopy(options[i%len(options)]) for i in range(n)]
 tracker=features.Tracker(deck);tracker.update(observation)
 data,indices=features.make(observation,tracker,0,[])
 with torch.no_grad():
  if arm=='B':
   scores,values,_=sampler.forward_step(torch.from_numpy(data),None,advance=True)
  else:
   scores,values=sampler.forward_eval(torch.from_numpy(data))
  distribution=torch.distributions.Categorical(logits=merged_scores(scores,indices,n,features.b.STOP).double())
 if distribution.logits.shape!=(n+1,) or not torch.isfinite(distribution.logits).all():raise ValueError('Full production overflow support malformed')
 overflow={'scope':'synthetic duplicated-option feature/API fixture on actual full model','raw_options':n,'rows':len(data),'one_global_STOP':True,'full_probability':[float(x) for x in distribution.probs],
           'probability_sum':float(distribution.probs.sum()),'value':float(values[0,0]),'no_claim_of_real_native_overflow':True}
 if arm=='B':overflow['recurrent_fixture']='Explicit zero-memory forward_step, advance once across all overflow rows; synthetic API fixture only.'
 report={'status':'PASS','original_native_case':frozen['case'],'raw_transcript_sha256':frozen['raw_transcript_sha256'],'messages':engine.messages,'BO3':rows,
         'all_actions_features_trajectories_sampler_RNG_exact':True,'same_input_replay_not_new_native_seed_pairing':True,'full_model_synthetic_overflow':overflow,'science_credit':0}
 atomic_json(work/'native-replay.json',report)
 return report
