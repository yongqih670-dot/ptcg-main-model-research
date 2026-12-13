"""Same-root paired counterfactuals with full original D and opponent continuation."""
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

import torch

from ptcg_lab.agents import validate_action
from ptcg_lab.damage_counter_plan import DamageAllocation, effect_identity
from ptcg_lab.hs2_examples import IndexedHandBelief
from ptcg_lab.hs4_replay_audit import decision_view
from ptcg_lab.io import append_series, atomic_json, read_json, utcnow
from ptcg_lab.phantom_active_energy import choose_active_energy
from ptcg_lab.tr17_memory_agent import ZoneMemoryAgent
from scripts.decision_opportunity_probe import clone
from scripts.hs2_judge_trial import ReplayOpponent
from scripts.hs4_register import ref, verify
from scripts.ko_guard_worker import serial_map
from scripts.panel_response_worker import native_root, source_context
from scripts.pb2_d_rule_followup_trace import Timeline, belongs, prize_counts, score_terminal
from scripts.pb2_d_rule_overlay import native_guard, resources
from scripts.pb2_d_rule_worker import load_gzip
from scripts.split_ko_trace_worker import log_entries


def public_conditions(view, arm, event):
    cur=view['current']; seat=cur['yourIndex']; other=cur['players'][1-seat]
    if arm=='ENERGY':
        active=next((c for c in other['active'] if c),None)
        result=['energy_all']
        if active and 0<active['hp']<=200:
            result.append('energy_low_hp_active')
        if any(c and 0<c['hp']<=60 for c in other['bench']):
            result.append('energy_low_hp_bench')
        return result
    proof=event['proof']; a,b=(proof['arms'][k] for k in ('base','guarded'))
    original=set(a['KO']); alternative=set(b['KO']); critical=set(proof['critical'])
    result=['ko_all']
    if original and original.issubset(alternative) and b['prizes']>a['prizes']:
        result.append('ko_keep_all_and_extra_prize')
    if original&critical and (alternative-original)&critical and b['prizes']>=a['prizes']:
        result.append('ko_keep_and_remove_critical')
    return result


def recovered_snapshots(case,plan,shared,cache,check):
    task=case['task']; seat=task['seat']; arm=case['study_arm']; src=case['source']
    episode=load_gzip(verify(src)); _,_,steps,_,history=source_context(episode,src['sha256'])
    expected={x['root_step']:x for x in case['roots']}
    engine,prior,decks=shared; actor=ZoneMemoryAgent(plan['D'],seat,task['policy_seed']+seat)
    if cache: actor.model,actor.features=cache
    belief=IndexedHandBelief(decks)
    for step,who,view,fact in history:
        if not expected: break
        if who!=seat: continue
        check(); original=actor.choose(view)
        if not view.get('select'):
            if original!=fact: raise ValueError('Original D deck differs from the factual prefix')
            continue
        if not cache: cache.extend((actor.model,actor.features))
        belief.update(view)
        if step not in expected: continue
        root=expected.pop(step); event=root['registered_event']; token=steps[step][seat]['observation'].get('search_begin_input')
        conditions=public_conditions(view,arm,event)
        try:
            if arm=='ENERGY':
                expected_action=choose_active_energy(view,original)
                if original!=event['D'] or expected_action!=event['offer']:
                    raise ValueError('Frozen D baseline or active energy offer differs from the actual root')
            else:
                tested=native_guard(view,original,actor,token,engine,prior,belief,task['policy_seed'])
                # JSON stores programs as lists. All other proof data, including
                # the complete original D allocation, must also reproduce.
                if tested.get('programs') is not None:
                    tested['programs']={k:list(v) for k,v in tested['programs'].items()}
                if tested!=event['proof']:
                    raise ValueError('Frozen D guard no longer proves the exact registered complete allocation')
            law=prior.proposal(belief,view,actor.deck)
            if not token or law is None:
                raise ValueError('The registered same-state root lacks a public native reconstruction')
            prefix=[(v,a) for i,w,v,a in history if i<step and w!=seat]
            yield root,{'origin':view,'token':token.encode('ascii'),'actor':clone(actor),'D':original,'law':law,
                        'conditions':conditions,'opponent_prefix':prefix}
        except (KeyError,ValueError) as exc:
            yield root,{'reason':str(exc),'conditions':conditions}
    if expected: raise ValueError('At least one root could not be recovered from the original acting-seat prefix')


def run_branch(engine,root,origin,first,actor,opponent,seed,arm,check):
    engine.reset_branch_rng(seed); state=root; action=first
    seat=origin['current']['yourIndex']; turn=origin['current']['turn']; timeline=Timeline(origin)
    root_view=decision_view(root['observation'],origin)
    first_prizes=prize_counts(root_view['current'])[seat]; key=effect_identity(root_view)
    effect_open=arm=='KO'; countered=set(); discarded=set(); effect=None
    for steps in range(650):
        if steps%24==0: check()
        view=decision_view(state['observation'],origin); cur=view['current']
        if cur['result']>=0 or not view.get('select') or cur['turn']>=turn+36:
            break
        if steps:
            if cur['players'][1-cur['yourIndex']]['hand'] is not None:
                raise ValueError('A continuation policy would receive the nonacting hidden hand')
            action=(actor if cur['yourIndex']==seat else opponent).choose(view)
        validate_action(view,action)
        state=engine.step(state,action)
        raw=state['observation']; after=decision_view(raw,origin)
        if cur['turn']<=turn+2:
            timeline.step(view,action,after['current'],raw.get('logs'))
        if effect_open:
            logs=log_entries(raw.get('logs'))
            countered.update(e['serial'] for e in logs if e['event']=='hp_change' and e.get('putDamageCounter') and 'serial' in e)
            discarded.update(e['serial'] for e in logs if e['event']=='move_card' and e.get('playerIndex')==1-seat
                             and e.get('fromArea') in (4,5) and e.get('toArea')==3 and 'serial' in e)
            if after['current']['result']>=0 or not belongs(after,key,seat):
                effect_open=False
                effect={'KO':sorted(countered&discarded),'prizes':first_prizes-prize_counts(after['current'])[seat]}
    last=decision_view(state['observation'],origin)['current']
    return {'terminal':score_terminal(last,seat),'steps':steps+1,'windows':timeline.finish(),'effect_after_allocation':effect}


def match(engine,x,arm,event,opponent,world,seed,check):
    origin=x['origin']; got={}
    try:
        root=native_root(engine,origin,x['token'],world,seed)
        view=decision_view(root['observation'],origin)
        original=clone(x['actor']); changed=clone(x['actor'])
        if arm=='ENERGY':
            offer=choose_active_energy(view,x['D'])
            if not offer or offer['action']!=event['offer']['action'] or offer['color']!=event['offer']['color']:
                raise ValueError('The reconstructed public attachment differs from the registered effect')
            action=offer['action']
        else:
            mapping=serial_map(origin,view); inverse={v:k for k,v in mapping.items()}
            changed=DamageAllocation(changed,view,engine.cards,[mapping[s] for s in event['proof']['programs']['guarded']])
            action=changed.override(view,x['D'])
        for name,first,actor in (('D',x['D'],original),('rule',action,changed)):
            opponent.reset()
            result=run_branch(engine,root,origin,first,actor,opponent,seed,arm,check)
            if arm=='KO' and result['effect_after_allocation']:
                effect=result['effect_after_allocation']; effect['KO']=sorted(inverse[s] for s in effect['KO'])
            got[name]=result
    except (KeyError,ValueError) as exc:
        for a in ('D','rule'): got.setdefault(a,{'terminal':None,'reason':str(exc)})
    finally:
        engine.end()
    return {'seed':seed,'arms':got}


def score(case,plan,shared,panel,cache,check,role):
    arm=case['study_arm']; engine=shared[0]; out=[]
    for root,x in recovered_snapshots(case,plan,shared,cache,check):
        event=root['registered_event']; item={'root_step':root['root_step'],'index':root['index']}
        cond=x['conditions']
        if 'reason' in x:
            out.append({**item,'status':'uncovered','reason':x['reason'],'conditions':cond}); continue
        if role=='confirm' and plan['selected_condition'] not in cond:
            raise ValueError('A fresh root differs from the pre-action registered condition')
        key=f"PB2-D-RULE-PAIRED-20261208:{case['trajectory']}:{root['root_step']}"
        worlds,seeds=x['law'].bank(key,f'{role}-score-v1',plan['worlds_per_root'])
        opponent=ReplayOpponent(case['task'],panel,x['opponent_prefix'])
        try:
            pairs=[match(engine,x,arm,event,opponent,w,s,check) for w,s in zip(worlds,seeds,strict=True)]
        finally:
            opponent.close()
        out.append({**item,'status':'scored','conditions':cond,'pairs':pairs})
    return {'case':case,'roots':out}


def run(path):
    cfg=read_json(path); plan=read_json(verify(cfg['protocol']))
    for r in plan['runtime']: verify(r)
    torch.set_num_threads(1)
    shared=resources(plan); panel=read_json(verify(plan['official_panel'])); cache=[]
    role=cfg['mode']; dest=path.parent/'JOURNAL.jsonl'
    def check():
        if time.time()>=cfg['deadline']-45:
            raise TimeoutError('Owned PB2-D paired mechanism tranche reached its deadline')

    for i,case in enumerate(cfg['assignments'],1):
        check()
        row=score(case,plan,shared,panel,cache,check,role)
        append_series(dest,row); atomic_json(path.parent/'PROGRESS.json',{'completed':i,'scheduled':len(cfg['assignments'])})
    atomic_json(path.parent/'RESULT.json',{'at':utcnow(),'attempted':len(cfg['assignments']),'journal':ref(dest)})


if __name__=='__main__':
    run(Path(sys.argv[1]).resolve())
