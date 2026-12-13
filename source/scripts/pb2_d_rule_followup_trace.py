"""Audit what the two PB2-D interventions actually did on native replays."""
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.damage_counter_plan import effect_identity
from ptcg_lab.io import append_series, atomic_json, read_json, utcnow
from ptcg_lab.phantom_reserve_energy import has_phantom
from scripts.hs4_register import ref, verify
from scripts.panel_response_worker import source_context
from scripts.pb2_d_rule_worker import load_gzip
from scripts.split_ko_trace_worker import log_entries

ATTACK=154


def prize_counts(cur):
    return [len(p['prize']) for p in cur['players']]


def belongs(view, key, seat):
    menu=view.get('select')
    if not menu or view['current']['yourIndex']!=seat:
        return False
    return (effect_identity(view)==key or (menu['context']==7 and bool(menu['option']) and
                all(o.get('area')==6 and o.get('playerIndex')==seat for o in menu['option'])))


def score_terminal(cur,seat):
    return None if cur['result']<0 else .5 if cur['result']==2 else int(cur['result']==seat)


class Timeline:
    def __init__(self,origin):
        cur=origin['current']; self.seat=cur['yourIndex']; self.opponent=1-self.seat; self.t=cur['turn']
        self.initial=prize_counts(cur); self.last=self.initial.copy()
        self.prizes=[[0,0] for _ in range(3)]; self.entered=[True,False,False]
        self.completed=[False,False,False]; self.legal=False; self.selected=False; self.attack=False
        self.damaging_attack=False; self.next_attack=False; self.alternate_attacks=[]
        self.post_first=None; self.first_actions=[]; self.result=None

    def step(self,before,action,after,logs):
        cur=before['current']; phase=cur['turn']-self.t; our=cur['yourIndex']==self.seat
        if not 0<=phase<3:
            return
        self.entered[phase]=True
        menu=before['select']['option']
        choices=[a for a in (menu[i] for i in action) if a['type']==13]
        norm=log_entries(logs)
        performed=[e for e in norm if e['event']=='attack' and e.get('playerIndex')==self.seat and e.get('attackId')==ATTACK]
        if phase==0 and our:
            self.legal|=any(x['type']==13 and x.get('attackId')==ATTACK for x in menu)
            self.selected|=any(x.get('attackId')==ATTACK for x in choices)
            if choices:
                self.alternate_attacks.extend(x['attackId'] for x in choices if x.get('attackId')!=ATTACK)
        if phase==0:
            self.attack|=bool(performed)
            self.damaging_attack|=bool((self.attack or self.selected) and any(e['event']=='hp_change' and e.get('playerIndex')==self.opponent for e in norm))
        elif phase==2:
            self.next_attack|=bool(performed)
        counts=prize_counts(after)
        self.prizes[phase]=[a+b-c for a,b,c in zip(self.prizes[phase],self.last,counts,strict=True)]
        self.last=counts
        if after['result']>=0 or after['turn']>cur['turn']:
            self.completed[phase]=True
        self.result=score_terminal(after,self.seat)
        if self.post_first is None:
            front=next((p for p in after['players'][self.seat]['active'] if p),None)
            self.post_first={'front_serial':front['serial'] if front else None,'can_pay_phantom':bool(front and has_phantom(front))}

    def finish(self):
        o,s=self.opponent,self.seat
        return {'root_turn':self.t,'post_first':self.post_first,'same_turn_phantom_menu_legal':self.legal,
                'same_turn_phantom_selected':self.selected,'same_turn_native_phantom_attack':self.attack,
                'same_turn_phantom_damage_observed':self.damaging_attack,'next_own_turn_phantom':self.next_attack,
                'other_same_turn_attacks':self.alternate_attacks,'prizes_physical_by_window':self.prizes,
                'own_current':self.prizes[0][s],'opponent_next':self.prizes[1][o],'own_next':self.prizes[2][s],
                'net_exchange_through_own_next':sum(x[s]-x[o] for x in self.prizes),
                'window_entered':self.entered,'window_closed':self.completed,'terminal_in_window':self.result}


def observed_effect(aligned,frames,start,seat):
    actor,label=aligned[start]; origin=actor['observation']; key=effect_identity(origin)
    first=prize_counts(origin['current'])[seat]; logs=[]; picks=[]; stop=None
    for a,t in aligned[start:]:
        view=a['observation']
        if t['terminal_visual_index']!=label['terminal_visual_index'] or not belongs(view,key,seat):
            break
        nxt=frames[t['visual_index']+1]; stop=nxt['current']; logs.extend(log_entries(nxt.get('logs')))
        picks.append({'step':a['step'],'context':view['select']['context'],'sent':nxt['selected']})
        if stop['result']>=0: break
    if stop is None:
        raise ValueError('No native effect appeared at the recorded guard root')
    countered={l['serial'] for l in logs if l['event']=='hp_change' and l.get('putDamageCounter') and 'serial' in l}
    discarded={l['serial'] for l in logs if l['event']=='move_card' and l.get('fromArea') in (4,5)
               and l.get('toArea')==3 and l.get('playerIndex')==1-seat and 'serial' in l}
    return {'native_KO':sorted(countered&discarded),'prizes':first-prize_counts(stop)[seat],
            'terminal_winner':stop['result'],'complete_program_submissions':picks}


def live_events(series,seat,arm):
    diag,=series['policy_diagnostics'][seat]
    return [e for e in diag['rule_events'] if e['kind']==arm and
            (e.get('changed') if arm=='ENERGY' else bool(e['overrides']))]


def factual(case,check):
    src=case['source']; task=case['task']; seat=task['seat']; arm=task['arm']
    replay=load_gzip(verify(src)); series=read_json(verify(case['series']))
    aligned,_,_,frames,_=source_context(replay,src['sha256'])
    todo=live_events(series,seat,arm); assigned=[]; cursor=0
    for index,event in enumerate(todo):
        check(); found=False
        for i in range(cursor,len(aligned)):
            a,t=aligned[i]; view=a['observation']; cur=view['current']
            if a['seat']!=seat or [cur['round'],cur['turn'],cur['turnActionCount']]!=event['at']:
                continue
            if arm=='ENERGY':
                found=(view['select']['context']==0 and frames[t['visual_index']+1]['selected']==event['offer']['action'])
            else:
                # The root is the first prompt of the whole effect, including
                # allocations whose first override only occurs at a later prompt.
                found=view['select']['context']==14 and (i==0 or aligned[i-1][0]['seat']!=seat or
                    effect_identity(aligned[i-1][0]['observation'])!=effect_identity(view))
            if found:
                cursor=i+1; break
        if not found:
            raise ValueError(f'The original engine did not align the {arm} decision {task["id"]}:{index}')
        horizon=Timeline(view)
        for n,y in aligned[i:]:
            if y['terminal_visual_index']!=t['terminal_visual_index'] or n['observation']['current']['turn']>cur['turn']+2:
                break
            nxt=frames[y['visual_index']+1]
            horizon.step(n['observation'],nxt['selected'],nxt['current'],nxt.get('logs'))
        details=horizon.finish()
        item={'root_step':a['step'],'index':index,'at':event['at'],'registered_event':event,
              'factual_small_game_score':score_terminal(frames[t['terminal_visual_index']]['current'],seat),'window':details}
        if arm=='KO':
            effect=observed_effect(aligned,frames,i,seat); item['actual_effect']=effect
            proof=event['proof']; base,guard=(proof['arms'][k] for k in ('base','guarded'))
            must=set(proof['critical']) & set(base['KO'])
            item['required_critical_original_KOs']=sorted(must)
            item['critical_original_KOs_retained']=must.issubset(effect['native_KO'])
            item['actual_matches_native_short_proof']=effect['native_KO']==guard['KO'] and effect['prizes']==guard['prizes']
            sent=[x['sent'] for x in event['overrides']]
            held=iter(x['sent'] for x in effect['complete_program_submissions'])
            if not all(any(y==action for y in held) for action in sent):
                raise ValueError('Logged guard overrides do not occur across the original full allocation')
        assigned.append(item)
    if len(assigned)!=case['effects']:
        raise ValueError('The independent raw replay audit did not cover all registered changed decisions')
    return {'case':case,'series_result':series['result'],'events':assigned}


def run(path):
    cfg=read_json(path); plan=read_json(verify(cfg['protocol']))
    for x in plan['runtime']: verify(x)
    dest=path.parent/'JOURNAL.jsonl'

    def check():
        if time.time()>=cfg['deadline']-50:
            raise TimeoutError('The owned fact audit cannot admit another source')

    for i,item in enumerate(cfg['assignments'],1):
        row=factual(item,check); append_series(dest,row)
        atomic_json(path.parent/'PROGRESS.json',{'completed':i,'scheduled':len(cfg['assignments'])})
    atomic_json(path.parent/'RESULT.json',{'at':utcnow(),'attempted':len(cfg['assignments']),'journal':ref(dest)})


if __name__=='__main__':
    run(Path(sys.argv[1]).resolve())
