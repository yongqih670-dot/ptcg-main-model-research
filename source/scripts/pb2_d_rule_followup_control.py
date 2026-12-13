"""Single-controller forensic study of the two frozen PB2-D rules."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json, read_json, utcnow
from scripts.hs2_early_control import AUTONOMY, LOCK, book, state_for_study
from scripts.hs2_hand_outcome_control import launch
from scripts.hs2_hand_outcome_sort_control import read_lanes
from scripts.hs4_action_loss_control import authorize
from scripts.hs4_register import ref, verify
from scripts.hs4_run_local import save
from scripts.pb2_d_rule_control import load
from scripts.pb2_d_rule_followup_trace import live_events
from scripts.pb2_d_rule_scale_control import STAGE as PARENT

STAGE='PB2_D_PUBLIC_RULES_MECHANISM'
STUDY=AUTONOMY/'activations/PB2-D-public-rule-mechanisms-20261208'
FACT_WORKER='scripts/pb2_d_rule_followup_trace.py'


def publish(state,phase,status,message):
    phase['status']=status
    state.update(current_phase=f'{STAGE}_{status.upper()}',next_action=message)
    save(state)
    index=AUTONOMY/'latest-continuation.json'; latest=read_json(index); latest[STAGE]=phase
    atomic_json(index,latest)


def put(state,phase,key,name,data,status,message):
    dst=STUDY/name
    if dst.exists(): raise ValueError(f'Immutable artifact exists: {name}')
    atomic_json(dst,{'at':utcnow(),**data}); phase[key]=ref(dst); book(state,dst)
    publish(state,phase,status,message); print(phase[key],flush=True)


def rows(phase,mode):
    return [r for a in phase['runs'] if a['mode']==mode and a.get('result') for r in read_lanes(a['result'])]


def job(state,phase,mode,assignments,plan,worker,limit=7200):
    phase['protocol']=phase[plan]
    launch(state,phase,mode,assignments,worker,limit,publisher=publish)


def register(state):
    parent=state['forward_phases'][PARENT]
    if parent['status']!='archived': raise ValueError('The 22,400-game comparison must be sealed')
    result=load(parent,'result'); protocol=load(parent,'protocol')
    if result['complete_BO3']!=22400 or not result['all_normal_slots_complete']:
        raise ValueError('The completed full comparison is required')
    for r in protocol['runtime']: verify(r)
    chosen={r['slot']:r for r in result['realized_action_replays']['sources']}
    cases=[]; arm_attempted=Counter(); unique=set(); all_sources=[]
    with gzip.open(verify(result['per_attempt_index']),'rt',encoding='utf8') as stream:
        for r in map(json.loads,stream):
            if r['status']!='accepted': continue
            t=r['task']; arm_attempted[t['arm'],t['opponent'],t['seat']]+=1
            all_sources.append({'id':t['id'],'episode_id':r['episode_id'],'trajectory':r['trajectory'],'actor_sha':r['actor_sha']})
            if t['arm'] not in ('KO','ENERGY') or t['id'] not in chosen:
                continue
            if r['source']!=chosen[t['id']]['source'] or t['id'] in unique:
                raise ValueError('The actual intervention source is not the accepted full replay')
            actual=read_json(verify(r['series'])); es=live_events(actual,t['seat'],t['arm'])
            if not es:
                raise ValueError('A registered edited source has no scoped intervention')
            unique.add(t['id'])
            cases.append({**{k:r[k] for k in ('task','series','source','episode_id','trajectory')},'effects':len(es)})
    series=Counter(c['task']['arm'] for c in cases)
    effects=Counter(); coverage=[]
    for c in cases: effects[c['task']['arm']]+=c['effects']
    for (a,o,s),n in sorted(arm_attempted.items()):
        if a not in ('KO','ENERGY'):continue
        selected=[c for c in cases if (c['task']['arm'],c['task']['opponent'],c['task']['seat'])==(a,o,s)]
        coverage.append({'arm':a,'opponent':o,'seat':s,'normal_complete_BO3':n,
                         'actual_changed_BO3':len(selected),'actual_changed_effects':sum(c['effects'] for c in selected)})
    if series!=Counter(KO=281,ENERGY=217) or effects!=Counter(KO=287,ENERGY=225) or len(all_sources)!=22400:
        raise ValueError('The recorded intervention populations changed')
    STUDY.mkdir(exist_ok=True)
    initial=state['budget_used'].copy(); budget=authorize(state,15,7*3600)
    phase={'stage_identity':STAGE,'runs':[],'initial_budget':initial}
    state['forward_phases'][STAGE]=phase
    inventory=STUDY/'EXCLUDED_COMPARISON_SOURCES.json'
    atomic_json(inventory,{'previous_preregistration':parent['protocol'],'source_count':len(all_sources),'complete_sources':all_sources})
    book(state,inventory); phase['prior_sources']=ref(inventory)
    put(state,phase,'facts','FACTUAL_REPLAY_BINDING.json',{
        'frozen_larger_preregistration':parent['protocol'],'larger_terminal_receipt':parent['result'],
        'cases':cases,'fixed_factual_source_count':dict(series),'fixed_factual_effects':dict(effects),
        'overlap_exclusion':phase['prior_sources'],'panel_and_seat_census':coverage,
        'runtime':[ref(ROOT/f) for f in (FACT_WORKER,'scripts/panel_response_worker.py','ptcg_lab/hs1_replay_labels.py',
                    'scripts/split_ko_trace_worker.py','ptcg_lab/damage_counter_plan.py')],
        'method':'Audit every actual override in the ENERGY-only and KO-only arms by exact aligned game and official native action. Confirm attack-menu availability, selected Phantom Dive and actual native attack logs. Record critical targets and three consecutive prize windows from observed play. The original D alternative is not inferred from factual win/loss.',
        'budget':budget,
    },'facts_ready','Start native fact readout for all 498 actual edited complete BO3')
    print({'complete_changed_sources':dict(series),'changed_effects':dict(effects)},flush=True)
    return phase


def factual_job():
    with exclusive(LOCK):
        state=state_for_study(); phase=state['forward_phases'].get(STAGE) or register(state)
        if phase['status'] in ('facts_ready','fact_failed'):
            job(state,phase,'fact',load(phase,'facts')['cases'],'facts',FACT_WORKER,7200)


if __name__=='__main__':
    factual_job()
