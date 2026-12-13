"""Read-only native damage evidence from actor-visible observations and logs."""
from .nt1_tactics import attack_result

class PublicDamageAudit:
 def __init__(self):self.pending=None;self.records=[];self.unresolved=[]
 def observe(self,obs):
  pending=self.pending
  if pending is None:return
  if obs['current']['round']!=pending['round']:
   self.unresolved.append({**pending,'reason':'next_round_before_complete_public_resolution'});self.pending=None;return
  for log in obs.get('logs') or []:
   if log.get('type')==15 and log.get('serial')==pending['attacker_serial'] and log.get('attackId')==pending['attack_id']:pending['attack_log_seen']=True
   if not pending['attack_log_seen']:continue
   if log.get('type')==16 and log.get('serial')==pending['target_serial'] and not log.get('putDamageCounter'):
    native=abs(log['value']);predicted=pending['predicted_damage'];capped=min(predicted,pending['target_hp'])
    self.records.append({**pending,'native_HP_change_abs':native,'predicted_HP_change_abs':capped,
     'matches_native_damage_or_HP_clamp':native in (predicted,capped),'predicted_KO':predicted>=pending['target_hp'],
     'native_HP_change_implies_KO':native>=pending['target_hp']})
    self.pending=None;return
   if log.get('type')==3:
    if pending['predicted_damage']==0:
     self.records.append({**pending,'native_HP_change_abs':0,'predicted_HP_change_abs':0,'matches_native_damage_or_HP_clamp':True,'predicted_KO':False,'native_HP_change_implies_KO':False})
    else:self.unresolved.append({**pending,'reason':'no_unambiguous_target_HP_log_before_turn_end'})
    self.pending=None;return
 def expect(self,obs,tracker,action):
  options=obs['select']['option'];chosen=[options[i] for i in action if 0<=i<len(options)]
  if len(chosen)!=1 or chosen[0].get('attackId') not in (120,195):return
  cur=obs['current'];seat=cur['yourIndex'];active=cur['players'][seat]['active'];enemy=cur['players'][1-seat]['active']
  if not active or not enemy or active[0] is None or enemy[0] is None:return
  result=attack_result(cur,tracker,seat,active[0],chosen[0]['attackId'],enemy[0],legal=True)
  if not result['exact'] or not result['immediate_legal']:return
  if self.pending:self.unresolved.append({**self.pending,'reason':'next_attack_before_unambiguous_resolution'})
  self.pending={'round':cur['round'],'turn':cur['turn'],'attacker_serial':active[0]['serial'],'target_serial':enemy[0]['serial'],
   'attack_id':chosen[0]['attackId'],'predicted_damage':round(result['damage_300']*300),'target_hp':enemy[0]['hp'],
   'public_effective_attacker_energies':list(active[0]['energies']),'attached_energy_cards':len(active[0]['energyCards']),
   'prize_known':bool(result['prize_known']),'predicted_prizes':round(result['prizes_3']*3) if result['prize_known'] else None,'attack_log_seen':False}
 def result(self):
  return {'actor_visible_only':True,'no_search_or_hidden_engine_inputs':True,'native_damage_records':self.records,
   'unresolved_excluded_from_error_denominator':self.unresolved+([self.pending] if self.pending else []),
   'covered_attack_ids':sorted({row['attack_id'] for row in self.records}),
   'native_records':len(self.records),'mismatches':sum(not row['matches_native_damage_or_HP_clamp'] or row['predicted_KO']!=row['native_HP_change_implies_KO'] for row in self.records),
   'HP_log_semantics':'Report raw native magnitude and both predicted attack damage and HP-clamped change; never treat unresolved events as zero errors.'}
