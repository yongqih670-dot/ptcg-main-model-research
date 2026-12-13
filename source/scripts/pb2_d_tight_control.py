"""Own the narrowed-guard BO3 preregistration and finite formal workload."""
from collections import Counter,defaultdict
from math import ceil
from pathlib import Path
import gzip
import json
import random
import shutil
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

import psutil

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json,read_json,utcnow
from scripts.hs2_early_control import AUTONOMY,LOCK,book
from scripts.hs2_hand_outcome_control import launch
from scripts.hs2_hand_outcome_data import order
from scripts.hs2_hand_outcome_sort_control import read_lanes
from scripts.hs4_action_loss_control import authorize
from scripts.hs4_register import ref,verify
from scripts.hs4_run_local import save
from scripts.hs4_value_control import JOB_LOCK
from scripts.looking_prior_control import GIB,state_for_study
from scripts.pb2_d_rule_control import load,verify_spec
from scripts.pb2_d_rule_followup_control import STAGE as MECHANISMS
from scripts.pb2_d_rule_scale_control import Ledger,STAGE as PARENT,alive
from scripts.pb2_d_tight_power import sizing
from scripts.pb2_d_tight_worker import attempt_files,classify,series_number

STAGE='PB2_D_TIGHT_KO_FORMAL'
STUDY=AUTONOMY/'activations/PB2-D-tight-KO-formal-20261208'
WORKER='scripts/pb2_d_tight_worker.py'


def publish(state,phase,status,message):
    phase['status']=status
    state.update(current_phase=f'{STAGE}_{status.upper()}',next_action=message)
    save(state)
    path=AUTONOMY/'latest-continuation.json'; latest=read_json(path); latest[STAGE]=phase
    atomic_json(path,latest)


def put(state,phase,key,name,data,status,message):
    p=STUDY/name
    if p.exists(): raise ValueError(f'An immutable report already exists: {name}')
    atomic_json(p,{'at':utcnow(),**data}); phase[key]=ref(p); book(state,p)
    publish(state,phase,status,message); print(phase[key],flush=True)


def frozen_tasks(opponents,n,stage):
    # No shared native randomness. Matched policy seeds are only a nuisance control.
    seeds={'smoke':202612088100,'formal':202612088500}
    numbers={'smoke':1490000,'formal':1500000}
    counts=n//32
    if counts*32!=n: raise ValueError('Exactly equal opponent, physical-seat and arm counts required')
    sequence=[(o,s) for o in sorted(opponents) for s in (0,1)]
    rng=random.Random(seeds[stage]); result=[]
    for wave,begin in enumerate(range(0,counts,48)):
        blocks=[(i,o,s,r) for i,(o,s) in enumerate(sequence) for r in range(begin,min(counts,begin+48))]
        rng.shuffle(blocks)
        for i,o,s,r in blocks:
            arms=['D','TIGHT']; rng.shuffle(arms)
            for arm in arms:
                ident=numbers[stage]+len(result)
                result.append({'id':ident,'block':wave,'opponent':o,'seat':s,'arm':arm,'replicate':r,
                    'policy_seed':seeds[stage]+2*(r*16+i),'raw_audit':stage=='smoke' or int(order('tight-ko-raw-audit-v1',ident)[:8],16)%256==0})
    if len(result)!=n or set(Counter((t['arm'],t['opponent'],t['seat']) for t in result).values())!={counts}:
        raise ValueError('Frozen schedule balance failed')
    return result


def lane_order(assignments,width):
    # Keep different opponent models isolated while reducing repeated module loads.
    jobs=sorted(assignments,key=lambda a:(a['task']['opponent'] if 'task' in a else a['opponent']))
    slots=[(len(jobs)//width)+(i<len(jobs)%width) for i in range(width)]
    groups=[]; j=0
    for n in slots:
        groups.append(jobs[j:j+n]); j+=n
    return [g[i] for i in range(max(slots)) for g in groups if i<len(g)]


def start(state):
    old=state['forward_phases'][PARENT]; prior=state['forward_phases'][MECHANISMS]
    if old['status']!='archived' or prior['status']!='archived':
        raise ValueError('Require the sealed larger BO3 and independent mechanism studies')
    data=load(old,'result'); main=load(old,'protocol'); mechanism=load(prior,'decision'); held=load(prior,'holdout')
    if mechanism['retained_public_condition']!='ko_keep_all_and_extra_prize' or not mechanism['independent_gate_passed']:
        raise ValueError('Original all-target-and-extra-prize condition lacks independent adjudication')
    verify_spec(main['D']); panel=read_json(verify(main['official_panel']))
    for spec in panel['opponents'].values(): verify_spec(spec)
    for x in main['runtime']: verify(x)
    for x in read_json(verify(main['official_engine']))['files'].values():verify(x)
    power=sizing(held,mechanism['confirm_result'],data,data['actual_cost']['cpu_job_wall_hours']*3600/data['complete_BO3'])
    n=power['sample_sizes']['pivotality_weighted_scenario']['first_trigger_adjusted_total_at_80pct']
    counts=defaultdict(list); fill=defaultdict(list); sources=[]
    for c in held['cases']:
        t=c['task']; counts[t['opponent'],t['seat']].append({'task':t,'source':c['source']})
    with gzip.open(verify(data['per_attempt_index']),'rt',encoding='utf8') as f:
        for v in map(json.loads,f):
            if v['status']!='accepted':continue
            t=v['task']; sources.append({k:v[k] for k in ('episode_id','trajectory','actor_sha')})
            if t['arm']=='D': fill[t['opponent'],t['seat']].append({'task':t,'source':v['source']})
    fixtures=[]
    for k,v in sorted(fill.items()):
        key=lambda c:order('tight-native-fixture-v1',c['source']['sha256'])
        primary=sorted(counts[k],key=key)[:2]; used={x['task']['id'] for x in primary}
        fixtures+=primary+sorted((x for x in v if x['task']['id'] not in used),key=key)[:2-len(primary)]
    if len(sources)!=22400 or len(fixtures)!=32:
        raise ValueError('The prior official source and both-seat technical reference archive changed')
    STUDY.mkdir(exist_ok=True)
    initial=dict(state['budget_used']); budget=authorize(state,4,5*3600)
    phase={'stage_identity':STAGE,'runs':[],'initial_budget':initial,'complete_BO3':0}
    state['forward_phases'][STAGE]=phase
    p=STUDY/'PRIOR_COMPLETE_SOURCE_IDENTITIES.json'
    atomic_json(p,{'at':utcnow(),'parent':old['result'],'rows':sources}); phase['historical_exclusion']=ref(p); book(state,p)
    put(state,phase,'power','BO3_SAMPLE_SIZE_AND_TRIGGER_CENSUS.json',{
        'previous_sealed_mechanism':prior['decision'],'old_source_cohort':prior['holdout'],**power,
        'chosen_fixed_official_total':n,'chosen_target_BO3_effect_fraction':power['sample_sizes']['pivotality_weighted_scenario']['BO3_effect_fraction'],
        'primary_design':'Use fixed balanced complete actual BO3s. The two arms are identical until the first eligible public root. The unbiased full-population contrast is signed residual H*(Y-m(X)) within matched cell assignment, with zero contribution if no root occurs. m(X) is frozen from old bare D only; it enters analysis and never drives the live actor. These conditional wins are true full BO3 outcomes and synthetic labels never enter the endpoint.',
        'decision_limit':'0.155pp scales the observed small-game magnitude by coverage only, an illustrative conversion. The approximate series leverage 0.571 gives a planning scenario, 0.089pp. These values do not assert BO3 effects. Compute required ordinary and adjusted N before opening the technical smoke.'
    },'power_recorded','Test the exact original frozen runtime and narrower activation on old sources')
    files=('scripts/pb2_d_tight_actor.py','scripts/pb2_d_tight_power.py','scripts/pb2_d_tight_opponent.py',WORKER)
    inherit=('D','official_panel','official_engine','paired_mechanics_engine','public_donor_decks','public_card_metadata','old_guard_rule','visible_guard_seed')
    put(state,phase,'engineering','NATIVE_ACCEPTANCE_BINDING.json',{
        **{k:main[k] for k in inherit},'runtime':[*main['runtime'],*(ref(ROOT/f) for f in files)],
        'sizing':phase['power'],'prior_formal':old['protocol'],'fixtures':fixtures,'zero_science_fixture_and_smoke':True,
        'technical_smoke':frozen_tasks(panel['opponents'],128,'smoke'),'budget':budget,
    },'fixture_ready','Run native original-D and all eight frozen opponent parity before any official scientific source')
    print({'q':power['coverage_fraction'],'planned':n,'MDE':power['sample_sizes']['pivotality_weighted_scenario']['BO3_effect_fraction']},flush=True)
    return phase


def episodes(phase,mode):
    return [r for j in phase['runs'] if j['mode']==mode and j.get('result') for r in read_lanes(j['result'])]


def dispatch(state,phase,plan,mode,cases,limit,*,formal=False):
    phase['protocol']=phase[plan]
    width=min(len(cases),8 if psutil.virtual_memory().available/GIB>=15 else 6 if psutil.virtual_memory().available/GIB>=12 else 4)
    while psutil.virtual_memory().available/GIB<8:
        time.sleep(45)
    if formal:
        free=psutil.virtual_memory().available/GIB
        width=min(len(cases),12 if free>=23.5 else 10 if free>=20.5 else 8 if free>=15 else 6 if free>=12 else 4)
    return launch(state,phase,mode,lane_order(cases,width),WORKER,limit,width=width,publisher=publish)


def smoke_acceptance(state,phase):
    b=load(phase,'engineering'); f=episodes(phase,'fixture')
    if len(f)!=32 or len({r['case']['task']['opponent'] for r in f})!=8 or sum(bool(r['first_guard']) for r in f)<8:
        raise ValueError('Old native parity must cover the eight frozen opponents and positive narrow guard')
    if not any(r['first_guard'] and r['first_guard']['first_prompt_differs'] for r in f):
        raise ValueError('No actual narrow first-arm adaptation was exercised in technical fixtures')
    dispatch(state,phase,'engineering','smoke',[{'task':t,'attempt':1} for t in b['technical_smoke']],7200)


def run(stage):
    with exclusive(LOCK):
        if JOB_LOCK.exists() and stage=='all':
            from scripts.pb2_d_tight_formal import recover_owned
            recover_owned()
        state=state_for_study(); phase=state['forward_phases'].get(STAGE) or start(state)
        if phase['status'] in ('fixture_ready','fixture_failed'):
            dispatch(state,phase,'engineering','fixture',load(phase,'engineering')['fixtures'],7200)
        if phase['status'] in ('fixture_complete','smoke_failed'):
            smoke_acceptance(state,phase)
        if stage=='engineering': return
        from scripts.pb2_d_tight_formal import study
        study(state,phase)


if __name__=='__main__': run(sys.argv[1] if len(sys.argv)>1 else 'engineering')
