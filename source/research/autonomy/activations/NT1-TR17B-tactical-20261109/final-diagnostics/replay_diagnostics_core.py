"""Descriptive public-only diagnostics of predetermined completed BO3 replays.

Never loads a policy, invokes an engine/search, changes outcomes, or creates
episodes. This module is outside the frozen training/evaluation delivery.
"""
from collections import Counter
from pathlib import Path
import gzip,json
from ptcg_lab.replay_data import extract_episode
from ptcg_lab.bc_features import load_encoder
from ptcg_lab.nt1_tactics import attack_result,tables
from ptcg_lab.io import sha256

class DamageResolution:
 def __init__(self):self.pending=None;self.resolved=[];self.unresolved=[]
 def observe(self,observation):
  p=self.pending
  if p is None:return
  if observation['current']['round']!=p['round']:
   self.unresolved.append({**p,'reason':'new_round_before_unambiguous_public_resolution'});self.pending=None;return
  for log in observation.get('logs') or []:
   if log.get('type')==15 and log.get('playerIndex')==p['seat'] and log.get('serial')==p['attacker_serial'] and log.get('attackId')==p['attack_id']:
    p['attack_log_seen']=True
   if not p['attack_log_seen']:continue
   if log.get('type')==16 and log.get('playerIndex')==1-p['seat'] and log.get('serial')==p['target_serial'] and not log.get('putDamageCounter') and log.get('value',0)<0:
    self.finish(abs(int(log['value'])));return
   if log.get('type')==3:
    if p['predicted_damage']==0:self.finish(0)
    else:self.unresolved.append({**p,'reason':'no_unambiguous_public_target_HP_log_before_turn_end'});self.pending=None
    return
 def finish(self,native):
  p=self.pending;predicted=p['predicted_damage'];actual_KO=native>=p['target_hp']
  self.resolved.append({**p,'native_raw_HP_damage':native,'integer_damage_error':predicted-native,
   'predicted_KO':predicted>=p['target_hp'],'native_HP_damage_implies_KO':actual_KO})
  self.pending=None
 def expect(self,record,result,option):
  if not result['exact'] or not result['immediate_legal']:return
  if self.pending:self.unresolved.append({**self.pending,'reason':'next_attack_before_unambiguous_resolution'})
  cur=record['observation']['current'];seat=record['seat'];a=cur['players'][seat]['active'][0];b=cur['players'][1-seat]['active'][0]
  self.pending={'decision_id':record['decision_id'],'round':cur['round'],'turn':cur['turn'],'seat':seat,
   'attack_id':option['attackId'],'attacker_serial':a['serial'],'target_serial':b['serial'],
   'predicted_damage':round(result['damage_300']*300),'target_hp':b['hp'],'attack_log_seen':False,
   'prize_known':bool(result['prize_known']),'predicted_prizes':round(result['prizes_3']*3) if result['prize_known'] else None}
 def close(self):
  if self.pending:self.unresolved.append({**self.pending,'reason':'end_of_saved_actor_calls_without_resolution'});self.pending=None

def analyze_replay(path,candidate_seat,group_id,tracker_factory):
 path=Path(path);episode=json.loads(gzip.decompress(path.read_bytes()))
 records,metadata=extract_episode(episode,group_id)
 if candidate_seat not in (0,1):raise ValueError('Physical candidate seat must be0 or1')
 cards,_=tables();tracker=None;current_round=None;coverage=Counter();draws=Counter();opportunities={}
 audit=DamageResolution();previous_deck=None;candidate_decisions=0;selected_attack_coverage=Counter()
 for record in records:
  if record['seat']!=candidate_seat:continue
  obs=record['observation'];cur=obs['current'];seat=record['seat'];candidate_decisions+=1
  audit.observe(obs)
  if cur['round']!=current_round:
   tracker=tracker_factory(record['own_deck']);current_round=cur['round'];previous_deck=None
  tracker.update(obs)
  me=cur['players'][seat];opponent=cur['players'][1-seat]
  own_draws=sum(log.get('type')==4 and log.get('playerIndex')==seat for log in obs.get('logs') or [])
  draws['public_own_DRAW_logs']+=own_draws
  if previous_deck is not None and previous_deck>0 and me['deckCount']==0:
   draws['observed_own_deck_positive_to_zero_transitions']+=1
   if own_draws:draws['empty_transition_accompanied_by_own_DRAW_logs']+=1
  previous_deck=me['deckCount']
  if me['deckCount']==0:draws['actor_decisions_with_public_empty_own_deck']+=1
  active=me['active'];enemy=opponent['active']
  if not active or not enemy or active[0] is None or enemy[0] is None:continue
  a=active[0];b=enemy[0];options=obs['select']['option'];results={}
  legal_ids={option.get('attackId') for option in options if option.get('attackId') is not None}
  for aid in cards[a['id']]['attacks']:
   result=attack_result(cur,tracker,seat,a,aid,b,legal=aid in legal_ids);results[aid]=result
   coverage['own_active_attack_relations']+=1
   coverage['covered_relations']+=int(bool(result['covered']))
   if result['covered']:
    coverage['exact_damage_relations']+=int(bool(result['exact']))
    coverage['unknown_damage_relations']+=int(not result['exact'])
    coverage['known_energy_cost_relations']+=int(bool(result['energy_known']))
    coverage['unknown_energy_cost_relations']+=int(not result['energy_known'])
    if result['exact']:
     coverage['known_prize_relations_with_exact_damage']+=int(bool(result['prize_known']))
     coverage['unknown_prize_relations_with_exact_damage']+=int(not result['prize_known'])
   if aid in legal_ids:
    coverage['native_direct_attack_options']+=1
    coverage['native_direct_attack_options_covered']+=int(bool(result['covered']))
    coverage['native_direct_attack_options_exact_damage']+=int(bool(result['exact']))
  key=(cur['round'],cur['turn']);ko=[aid for aid in legal_ids if aid in results and results[aid]['exact'] and results[aid]['immediate_legal'] and results[aid]['ko_if_resolved']]
  if ko:
   entry=opportunities.setdefault(key,{'round':cur['round'],'turn':cur['turn'],'observations_with_precise_legal_KO':0,
    'direct_precise_KO_attack_selected':False,'immediate_prize_win_available':False,'immediate_prize_win_selected':False,
    'first_public_opportunity_decision':record['decision_id']})
   entry['observations_with_precise_legal_KO']+=1
   entry['immediate_prize_win_available']|=any(bool(results[aid]['wins_prizes']) for aid in ko)
  chosen=[options[i] for i in record['action']]
  if len(chosen)==1 and chosen[0].get('attackId') is not None:
   aid=chosen[0]['attackId'];selected_attack_coverage['selected_direct_attacks']+=1
   if aid not in results:selected_attack_coverage['selected_direct_attack_unrepresented_by_own_active_metadata']+=1;continue
   result=results[aid];selected_attack_coverage['selected_direct_attacks_covered']+=int(bool(result['covered']))
   selected_attack_coverage['selected_direct_attacks_exact_reliable']+=int(bool(result['exact'] and result['immediate_legal']))
   if aid in ko:
    opportunities[key]['direct_precise_KO_attack_selected']=True
    opportunities[key]['immediate_prize_win_selected']|=bool(result['wins_prizes'])
   audit.expect(record,result,chosen[0])
 audit.close()
 resolved=audit.resolved;errors=[row['integer_damage_error'] for row in resolved]
 false_positive=sum(row['predicted_KO'] and not row['native_HP_damage_implies_KO'] for row in resolved)
 false_negative=sum(not row['predicted_KO'] and row['native_HP_damage_implies_KO'] for row in resolved)
 return {'replay_sha256':sha256(path),'candidate_seat':candidate_seat,'candidate_actor_decisions':candidate_decisions,
  'source_complete_BO3_validated':True,'actor_observation_alignment_invalid_actions':metadata['invalid_actions'],
  'prediction_inputs':'current/select/logs and recorded own submitted deck; no search/visualize/reward/future inputs',
  'coverage_denominator':'own active attacks versus opposing active at saved candidate actor calls; repeat calls are descriptive observations, not independent samples',
  'coverage':dict(coverage),'selected_attack_coverage':dict(selected_attack_coverage),
  'damage':{'resolved_records':len(resolved),'unresolved_records':len(audit.unresolved),
   'integer_mismatches':sum(value!=0 for value in errors),'mean_absolute_integer_error':sum(abs(value) for value in errors)/len(errors) if errors else None,
   'maximum_absolute_integer_error':max(map(abs,errors),default=None),'KO_false_positive':false_positive,'KO_false_negative':false_negative},
  'resolved_damage_records':resolved,'unresolved_damage_records':audit.unresolved,
  'direct_legal_KO_turns':list(opportunities.values()),'draw_to_empty_descriptive':dict(draws),
  'no_strength_test_or_optimality_claim':True,'new_native_episodes_or_optimizer_steps':0}

def tracker_factory(root):
 _,_,factory=load_encoder(Path(root)/'agents/learned/nt1-d0-fork-v120')
 return factory
