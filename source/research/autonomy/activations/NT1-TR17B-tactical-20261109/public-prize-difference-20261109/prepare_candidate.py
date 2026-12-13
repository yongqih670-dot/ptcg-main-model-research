"""Prepare an isolated forward candidate; never alter a live delivery."""
import hashlib,json,pathlib,shutil

root=pathlib.Path.cwd()
base=pathlib.Path(__file__).resolve().parent
source=root/'ptcg_lab/nt1_tactics.py'
assert hashlib.sha256(source.read_bytes()).hexdigest()=='5674814d9c43e6b7b342cd0ae147fc952d812e1ffc2d973eb4483addd033d1ca'
backup=base/'before-nt1_tactics.py'
if not backup.exists():backup.write_bytes(source.read_bytes())
candidate=base/'candidate/nt1_tactics.py'
candidate.parent.mkdir(exist_ok=True)
public=candidate.parent/'public_cg/metadata.json'
public.parent.mkdir(exist_ok=True)
shutil.copyfile(root/'ptcg_lab/public_cg/metadata.json',public)
text=source.read_text(encoding='utf-8')
old="def public_modifiers(tracker,attacker,target,seat,turn):"
new='''# Forward guard for public effects omitted by the inherited tracker.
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

def public_modifiers(tracker,attacker,target,seat,turn,current=None):'''
assert text.count(old)==1;text=text.replace(old,new)
old=" if fx is None:return 0,0,False,False"
new=" if fx is None:return 0,0,False,False\n if current is not None and untracked_damage_possible(current,tracker):return 0,0,False,False"
assert text.count(old)==1;text=text.replace(old,new)
old=" en=attacker['energies'];result['energy_known']=1.;result['affordable']=float(energy_deficit(a['energies'],en)==0)"
new=""" en=attacker['energies']
 last=getattr(getattr(tracker,'effects',None),'last_attack',[(0,None),(0,None)])
 cost_known=last[1-seat][0]!=112 # Drum Beating's dropped ATTACK_COST_MOD.
 result['energy_known']=float(cost_known);result['affordable']=float(cost_known and energy_deficit(a['energies'],en)==0)"""
assert text.count(old)==1;text=text.replace(old,new)
old="public_modifiers(tracker,attacker,target,seat,cur['turn'])"
assert text.count(old)==1;text=text.replace(old,"public_modifiers(tracker,attacker,target,seat,cur['turn'],current=cur)")
old=" prizes=3 if d['megaEx'] else 2 if d['ex'] else 1"
assert text.count(old)==1;text=text.replace(old,old+"\n prize_known=public_prize_known(tracker,seat)")
old="ko_if_resolved=float(ko),prize_known=1.,prizes_3=prizes/3.,\n  wins_prizes=float(ko and prizes>=len(status['prize']))"
new="ko_if_resolved=float(ko),prize_known=float(prize_known),prizes_3=prizes/3. if prize_known else 0.,\n  wins_prizes=float(prize_known and ko and prizes>=len(status['prize']))"
assert text.count(old)==1;text=text.replace(old,new)
candidate.write_text(text,encoding='utf-8')
print(json.dumps({'candidate':str(candidate),'sha256':hashlib.sha256(candidate.read_bytes()).hexdigest(),'original_unchanged':hashlib.sha256(source.read_bytes()).hexdigest()==hashlib.sha256(backup.read_bytes()).hexdigest()}))
