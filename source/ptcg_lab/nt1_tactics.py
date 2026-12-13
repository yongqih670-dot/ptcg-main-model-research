"""Public-only, conservative current damage arithmetic. No engine/search access.

Energy arrays are effective energy units, never energyCards counts. Unsupported
interactions carry explicit unknown masks; hypothetical bench targets do not
claim legality. Metadata and this contract are frozen before scientific samples.
"""
from functools import lru_cache
from pathlib import Path
from collections import Counter
import re
import numpy as np

VERSION='NT1-public-tactics-v1'
FIELDS=('covered','exact','energy_known','affordable','damage_300','hp_gap_300',
        'ko_if_resolved','prize_known','prizes_3','wins_prizes','immediate_legal','attached_cards_8')
WIDTH=len(FIELDS); BOARD=9; ATTACKS=4
GLOBAL_WIDTH=2*BOARD*ATTACKS*WIDTH
# These abilities do not alter damage/prizes/types/attack costs. Wild Growth
# already changes the public effective energies, and is deliberately not applied.
SAFE_OWN_IDS={92,93,96,140,150,709,710,917,920,1071}
SAFE_SKILLS={'Teal Dance','Ripening Charge','Wild Growth','Flip the Script',
 'Last-Ditch Catch','Festival Lead'}

@lru_cache(maxsize=1)
def tables():
 import json
 d=json.loads((Path(__file__).parent/'public_cg/metadata.json').read_text(encoding='utf-8'))
 return {x['cardId']:x for x in d['cards']},{x['attackId']:x for x in d['attacks']}

def board(player):
 return [p for p in player['active']+player['bench'] if p is not None]

def energy_deficit(cost,energies):
 """Exact matching for ordinary, Rainbow(10), and Team Rocket(11) units."""
 need=Counter(cost);have=Counter(energies);typed=0;used=0
 for kind,n in need.items():
  if kind==0:continue
  got=min(have[kind],n);typed+=n-got;used+=got
 rocket=min(have[11],sum(max(0,need[k]-have[k]) for k in (5,7)))
 wild=min(have[10],typed-rocket);typed-=rocket+wild;used+=rocket+wild
 return typed+max(0,need[0]-(len(energies)-used))

def resolve_damage(base,*,dealt=0,weak=False,resist=False,taken=0,prevent=False):
 """Native CalcDamage ordering: source modifiers, weakness, resistance, target."""
 if base<=0:return 0
 d=base+dealt
 if d<=0:return 0
 if weak:d*=2
 if resist:d-=30
 if d<=0:return 0
 return 0 if prevent else max(0,d+taken)

def safe_static_world(cur):
 cards,_=tables()
 # Unparsed stadium/tool/special-energy effects may change damage, typing,
 # costs, protection or prize amounts. Fail closed rather than infer absence.
 if any(c['id']!=1261 for c in cur.get('stadium',[])):return False
 for player in cur['players']:
  for p in board(player):
   if p.get('tools') or any(e['id'] not in range(1,10) for e in p.get('energyCards',[])):return False
   c=cards.get(p['id'])
   if c is None or any(s['name'] not in SAFE_SKILLS for s in c['skills']):return False
 return True

# Forward guard for public effects omitted by the inherited tracker.
# A visible discarded item may have been discarded rather than played. It
# therefore masks conservatively; absence is never inferred from hidden zones.
UNTRACKED_DAMAGE_PLAY_IDS={1140,1228}
UNTRACKED_PRIZE_SUPPORTER_IDS={1201,1234}
RULES_FORWARD_PATCH='public-untracked-effects-20261109'

def untracked_damage_possible(cur,tracker):
 fx=getattr(tracker,'effects',None)
 visible={card['id'] for player in cur['players'] for card in player.get('discard',[])}
 visible.update(getattr(fx,'supporter_now',[]));visible.update(getattr(fx,'supporter_prev',[]))
 public=getattr(tracker,'_last_obs',None) or {}
 effect=public.get('select',{}).get('effect')
 if effect:visible.add(effect.get('id'))
 visible.update(log.get('cardId') for log in public.get('logs',[]) if log.get('type')==10)
 return bool(visible & UNTRACKED_DAMAGE_PLAY_IDS)

def public_prize_known(tracker,seat):
 # This public tracker clears supporter_now at TURN_END. Prev is deliberately
 # ignored for SAME_TURN prize boosts. Missing tracking cannot prove no boost.
 now=getattr(getattr(tracker,'effects',None),'supporter_now',None)
 return isinstance(now,(list,tuple)) and len(now)==2 and now[seat] not in UNTRACKED_PRIZE_SUPPORTER_IDS

def public_modifiers(tracker,attacker,target,seat,turn,current=None):
 """Use only exact unconditional tracked public modifiers; soft records mask."""
 fx=getattr(tracker,'effects',None)
 if fx is None:return 0,0,False,False
 if current is not None and untracked_damage_possible(current,tracker):return 0,0,False,False
 # Tracker flag magnitudes are heuristically softened; never use token_flags
 # as exact damage. Only unambiguous raw records with no extra conditions pass.
 dealt=taken=0;prevent=False
 for pk,is_attacker in ((attacker,True),(target,False)):
  for inst in fx.serial_fx.get(pk.get('serial'),[]):
   if turn<inst['from'] or inst['to'] is not None and turn>inst['to']:continue
   rec=inst['rec']
   kind=rec['effect_class']
   if kind not in ('BOOST_DAMAGE_DEALT','REDUCE_DAMAGE_DEALT','REDUCE_DAMAGE_TAKEN','INCREASE_DAMAGE_TAKEN','PREVENT_DAMAGE','PREVENT_ALL_DAMAGE_AND_EFFECTS'):continue
   if inst.get('soft') or rec.get('condition') not in ('NONE','COIN_HEADS') or rec.get('target_condition'):return 0,0,False,False
   text=rec['clause_text'].lower().replace('’',"'").strip()
   if text.startswith('if heads, '):text=text[len('if heads, '):]
   magnitude=rec.get('magnitude')
   dealt_match=re.fullmatch(r"during your opponent's next turn, attacks used by the defending pokémon do (\d+) less damage \(before applying weakness and resistance\)\.",text)
   taken_match=re.fullmatch(r"during your (?:opponent's )?next turn, (?:this|the defending) pokémon takes (\d+) (less|more) damage from attacks \(after applying weakness and resistance\)\.",text)
   prevent_match=text in ("during your opponent's next turn, prevent all damage done to this pokémon by attacks.","during your opponent's next turn, prevent all damage from and effects of attacks done to this pokémon.")
   if kind=='REDUCE_DAMAGE_DEALT' and dealt_match and int(dealt_match[1])==magnitude:
    if is_attacker:dealt-=magnitude
   elif kind in ('REDUCE_DAMAGE_TAKEN','INCREASE_DAMAGE_TAKEN') and taken_match and int(taken_match[1])==magnitude and taken_match[2]==('less' if kind=='REDUCE_DAMAGE_TAKEN' else 'more'):
    if not is_attacker:taken+=magnitude*(-1 if kind=='REDUCE_DAMAGE_TAKEN' else 1)
   elif kind in ('PREVENT_DAMAGE','PREVENT_ALL_DAMAGE_AND_EFFECTS') and prevent_match and magnitude is None:
    if not is_attacker:prevent=True
   else:return 0,0,False,False
 if any(x for x in fx.dmg_boost[seat] if x['from']<=turn and (x['to'] is None or turn<=x['to'])):return 0,0,False,False
 return dealt,taken,prevent,True

def attack_result(cur,tracker,seat,attacker,aid,target,*,target_active=True,legal=False):
 cards,attacks=tables();a=attacks.get(aid);c=cards.get(attacker['id']);d=cards.get(target['id'])
 result=dict(zip(FIELDS,[0.]*WIDTH));result['attached_cards_8']=len(attacker.get('energyCards',[]))/8.
 if not a or not c or not d or aid not in c['attacks']:return result
 # Pure fixed-damage attacks and the two audited dynamic formulas. Effects
 # with randomness, damage counters, variable targets or hidden inputs unknown.
 supported=aid in (120,195) or not a['text']
 result['covered']=float(supported)
 if not supported:return result
 en=attacker['energies']
 last=getattr(getattr(tracker,'effects',None),'last_attack',[(0,None),(0,None)])
 cost_known=last[1-seat][0]!=112 # Drum Beating's dropped ATTACK_COST_MOD.
 result['energy_known']=float(cost_known);result['affordable']=float(cost_known and energy_deficit(a['energies'],en)==0)
 damage=a['damage']
 if aid==120:
  # Both ACTIVES, even for a hypothetical different target.
  actives=[p for q in cur['players'] for p in q['active'] if p is not None]
  damage+=30*sum(len(p['energies']) for p in actives)
 elif aid==195:damage+=30*sum(p['energies'].count(1) for p in board(cur['players'][seat]))
 dealt,taken,prevent,known=public_modifiers(tracker,attacker,target,seat,cur['turn'],current=cur)
 if not known or not safe_static_world(cur):return result
 # Tera's bench immunity is public; hypothetical attacks at bench ignore WR.
 prevent=prevent or bool(not target_active and d['tera'])
 damage=resolve_damage(damage,dealt=dealt,weak=target_active and d['weakness']==c['energyType'],
  resist=target_active and d['resistance']==c['energyType'],taken=taken,prevent=prevent)
 ko=damage>=target['hp'] and target['hp']>0
 prizes=3 if d['megaEx'] else 2 if d['ex'] else 1
 prize_known=public_prize_known(tracker,seat)
 status=cur['players'][seat]
 reliable=not(status['asleep'] or status['paralyzed'] or status['confused'])
 result.update(exact=1.,damage_300=damage/300.,hp_gap_300=(damage-target['hp'])/300.,
  ko_if_resolved=float(ko),prize_known=float(prize_known),prizes_3=prizes/3. if prize_known else 0.,
  wins_prizes=float(prize_known and ko and prizes>=len(status['prize'])),
  immediate_legal=float(legal and result['affordable'] and reliable))
 return result

def feature_table(obs,tracker):
 """All public attacker/attack/target relations, both directions, no hidden data."""
 cur=obs['current'];cards,_=tables();relations=[]
 for seat in (0,1):
  for ai,a in enumerate(board(cur['players'][seat])):
   for aid in cards.get(a['id'],{}).get('attacks',[])[:ATTACKS]:
    for ti,t in enumerate(board(cur['players'][1-seat])):
     active=t in cur['players'][1-seat]['active']
     legal=any(o.get('attackId')==aid for o in obs['select']['option']) and seat==cur['yourIndex'] and a in cur['players'][seat]['active'] and active
     relations.append({'seat':seat,'attacker':ai,'attackId':aid,'target':ti,'target_active':active,
      'features':attack_result(cur,tracker,seat,a,aid,t,target_active=active,legal=legal)})
 return relations

def encode_tactics(obs,tracker,mapping,mode):
 if mode not in ('zero','public'):raise ValueError('Frozen tactical mode required')
 cur=obs['current'];seat=cur['yourIndex'];cards,_=tables();rels=feature_table(obs,tracker)
 state=np.zeros((2,BOARD,ATTACKS,WIDTH),np.float32)
 candidate=np.zeros((len(mapping),WIDTH),np.float32)
 for r in rels:
  # Per side: every attacker versus opposing active; retain the full raw
  # all-target table for diagnostics, not a claim of bench attack legality.
  side=0 if r['seat']==seat else 1
  if r['attacker']>=BOARD or not r['target_active']:continue
  pk=board(cur['players'][r['seat']])[r['attacker']]
  j=cards[pk['id']]['attacks'].index(r['attackId'])
  state[side,r['attacker'],j]=list(r['features'].values())
 for j,raw in enumerate(mapping):
  if not 0<=raw<len(obs['select']['option']):continue
  opt=obs['select']['option'][raw];aid=opt.get('attackId')
  vals=[]
  if aid:
   vals=[r for r in rels if r['seat']==seat and r['attacker']==0 and r['target']==0 and r['attackId']==aid]
  elif opt.get('area') in (3,4) and opt.get('playerIndex')==1-seat:
   enemy=cur['players'][1-seat];items=enemy['active'] if opt['area']==3 else enemy['bench'];index=opt.get('index')
   if isinstance(index,int) and 0<=index<len(items) and items[index] is not None:
    ti=board(enemy).index(items[index]);vals=[r for r in rels if r['seat']==seat and r['attacker']==0 and r['target']==ti and r['features']['exact']]
    vals.sort(key=lambda r:r['features']['damage_300'],reverse=True)
  if vals:candidate[j]=list(vals[0]['features'].values())
 if mode=='zero':state.fill(0);candidate.fill(0)
 return state.reshape(-1),candidate.reshape(-1)
