"""Reopen the six exact native branches and record only visible action menus."""
from collections import Counter,defaultdict
import gzip
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.damage_counter_plan import DamageAllocation
from ptcg_lab.hs4_attack_continuity import energy_shortfall
from ptcg_lab.hs4_attack_continuity_events import snapshot
from ptcg_lab.hs4_replay_audit import decision_view
from ptcg_lab.io import atomic_json,read_json,utcnow
from ptcg_lab.opponent_hand_search import Rollout
from scripts.damage_counter_mechanics import components
from scripts.decision_opportunity_probe import clone
from scripts.hs4_register import AUTONOMY,ref,verify
from scripts.ko_guard_worker import serial_map
from scripts.looking_action_worker import BranchOpponent
from scripts.panel_response_worker import branch,native_root,source_context
from scripts.split_ko_public_shadow import public_actor_setup
from scripts.split_ko_trace_analysis import zipped
from scripts.split_ko_trace_worker import log_entries

STUDY=AUTONOMY/'activations/DH6-phantom-energy-continuity-20261206'
PAST=AUTONOMY/'activations/DH6-prize-followup-continuity-20261206'
OLDER=AUTONOMY/'activations/DH6-ko-target-followup-20261205'
COST=(2,5)


def shown_option(view,choice,cards):
    select=view['select']
    cur=view['current']
    seat=cur['yourIndex']
    actor=cur['players'][seat]
    raw=select['option'][choice]
    out={'i':choice,'type':raw.get('type')}
    if raw.get('type')==13:
        return {**out,'attack':raw.get('attackId')}
    source=raw.get('index',-1)
    if raw.get('type') in (7,8,9) and 0<=source<len(actor['hand'] or ()):
        card=cards.get(actor['hand'][source]['id'],{})
        out.update(card_id=card.get('cardId'),energy_type=card.get('energyType'))
    if raw.get('type') in (8,9,10) and raw.get('inPlayArea') in (4,5):
        zone=actor['active' if raw['inPlayArea']==4 else 'bench']
        pos=raw.get('inPlayIndex',-1)
        if 0<=pos<len(zone) and zone[pos]:
            out['target']=zone[pos]['serial']
    if raw.get('type')==3 and raw.get('area') in (4,5) and raw.get('playerIndex')==seat:
        zone=actor['active' if raw['area']==4 else 'bench']
        if 0<=source<len(zone) and zone[source]:
            out['target']=zone[source]['serial']
    if raw.get('type')==10 and out.get('target') is not None:
        card=next((p for p in actor['active']+actor['bench'] if p and p['serial']==out['target']),None)
        if card:
            out['card_id']=card['id']
    return out


class MenuRecorder:
    def __init__(self,engine,origin):
        self.engine=engine
        self.origin=origin
        self.seat=origin['current']['yourIndex']
        self.turn=origin['current']['turn']
        self.path=[]

    def __getattr__(self,n):
        return getattr(self.engine,n)

    def step(self,state,action):
        view=decision_view(state['observation'],self.origin)
        cur=view['current']
        offset=cur['turn']-self.turn
        state=self.engine.step(state,action)
        if 0<=offset<=2:
            selection=view['select']
            who=cur['yourIndex']
            board=snapshot(view,self.seat)
            menu=[shown_option(view,i,self.engine.cards) for i in range(len(selection['option']))] if who==self.seat else []
            next_view=decision_view(state['observation'],self.origin)
            self.path.append({'turn_offset':offset,'actor':who,'context':selection['context'],
                'public_own_board':board,'retreated':cur.get('retreated'),'legal_own_options':menu,
                'chosen_own_options':[menu[i] for i in action] if menu else [],
                'native_public_logs':log_entries(next_view.get('logs'))})
        return state


def own_summary(path,seat):
    rows=[row for row in path if row['actor']==seat and row['turn_offset']==2]
    main=[row for row in rows if row['context']==0]
    def back(row):
        return [p for p in row['public_own_board']['bench'] if p['id']==121 and not energy_shortfall(COST,tuple(p['energy']))]
    availability=[{'front':r['public_own_board']['front'],'ready_bench':back(r),
                   'retreat':any(o['type']==12 for o in r['legal_own_options'])} for r in main]
    attacking=next((row for row in main if any(o['type']==13 for o in row['chosen_own_options'])),None)
    return {'own_main_prompts':len(main),'first_menu':main[0] if main else None,'attack_menu':attacking,
            'fully_powered_back_at_any_main_prompt':any(r['ready_bench'] for r in availability),
            'retreat_and_ready_bench_at_same_prompt':any(r['ready_bench'] and r['retreat'] for r in availability),
            'ready_bench_details':availability}


def run():
    clock=time.monotonic()
    STUDY.mkdir(exist_ok=True)
    focus=PAST/'FOLLOWUP_PRIZE_AUDIT.json'
    earlier=OLDER/'TRACE_PROTOCOL.json'
    chosen=[row for row in read_json(focus)['focus'] if 'original_attack_unavailable' in row['reasons']]
    if len(chosen)!=6:
        raise ValueError('Expected exactly six original missing-Phantom pairs')
    old=read_json(earlier)
    index={(c['source']['task']['id'],c['source']['step']):c['source'] for c in old['cases']}
    plan=STUDY/'REPLAY_PROTOCOL.json'
    atomic_json(plan,{'at':utcnow(),'energy_audit':ref(focus),'prior_roster':ref(earlier),
                      'exact_roots':[(q['task']['id'],q['step'],q['seed']) for q in chosen],
                      'runtime':ref(Path(__file__).resolve()),'scope':'Restore exact native world seeds for all six pairs. Export only the frozen actor’s legal own action options and public opponent logs up to its following turn. Preserve terminal, risk and action counts. No new source outcomes or allocation selection.'})
    calibration=read_json(verify(old['calibration']))
    binding=read_json(verify(calibration['official_formal_binding']))
    runtime,engine,prior=components(calibration)
    audited=[]

    def check():
        if time.monotonic()-clock>1200:
            raise TimeoutError('Six bounded exact replay cases exceeded the local support window')

    for feature in chosen:
        case=index[feature['task']['id'],feature['step']]
        origin,original,actor,token=public_actor_setup(case,runtime,check)
        with gzip.open(verify(case['source']),'rt',encoding='utf-8') as handle:
            episode=json.load(handle)
        _,_,_,_,history=source_context(episode,case['source']['sha256'])
        seat,step=case['task']['seat'],case['step']
        prefix=[(obs,a) for i,who,obs,a in history if i<step and who==1-seat]
        law=prior.proposal(actor.tracker._pf1_belief,origin,actor.deck)
        selector=feature['seed']
        saved=next(r for r in zipped(feature['bank'])['pairs'] if r['seed']==selector)
        key=f"{case['source']['sha256']}:{step}:KO-GUARD-v1"
        found=None
        for i in range(2):
            worlds,seeds=law.bank(f'{key}:independent-public-terminal-bank-{i}','score-terminal',16)
            if selector in seeds:
                found=worlds[seeds.index(selector)]
                break
        if found is None:
            raise ValueError('Exact archived continuation seed not found')
        try:
            root=native_root(engine,origin,token.encode('ascii'),found,selector)
            native=decision_view(root['observation'],origin)
            mapping=serial_map(origin,native)
            traces={}
            for i,tag in enumerate(('base','guarded')):
                policy=clone(actor)
                recipe=case['proof']['programs'].get(tag)
                if recipe:
                    policy=DamageAllocation(policy,native,engine.cards,[mapping[item] for item in recipe])
                choice=policy.override(native,original) if recipe else original
                observed=MenuRecorder(engine,origin)
                opponent=BranchOpponent(case['task'],binding,prefix)
                try:
                    result=branch(observed,root,origin,choice,policy,opponent,Rollout(engine),selector,check,True,())
                finally:
                    opponent.close()
                expect=saved['replayed'][i]
                if (result['terminal'],result['risk'],result['steps'])!=(expect['terminal'],expect['opponent_prize'],expect['steps']):
                    raise ValueError('Recording changed the immutable native counterfactual')
                traces[tag]={'saved_result':expect,'next_own':own_summary(observed.path,seat),'events':observed.path}
            audited.append({'task':case['task'],'step':step,'seed':selector,'trace':traces})
            print(case['task']['id'],selector,'exact matched',flush=True)
        finally:
            engine.end()
    out=STUDY/'SIX_NATIVE_REPLAYS.json'
    atomic_json(out,{'at':utcnow(),'protocol':ref(plan),'exact_world_pairs':len(audited),'new_BO3':0,
                     'seconds':time.monotonic()-clock,'cases':audited})
    print(ref(out),flush=True)


if __name__=='__main__':
    run()
