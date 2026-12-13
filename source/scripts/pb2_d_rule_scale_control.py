"""Finite owner for the 22,400-slot independent PB2-D rule replication."""
from collections import Counter, defaultdict
from math import ceil
from pathlib import Path
import random
import shutil
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

import psutil

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json, read_json, utcnow
from scripts.hs2_early_control import AUTONOMY, LOCK, book
from scripts.hs2_hand_outcome_control import launch
from scripts.hs2_hand_outcome_sort_control import read_lanes
from scripts.hs4_action_loss_control import authorize
from scripts.hs4_register import ref, verify
from scripts.hs4_run_local import save
from scripts.hs4_value_control import JOB_LOCK
from scripts.looking_prior_control import GIB, state_for_study
from scripts.pb2_d_rule_control import D_SHA, STAGE as SMALL, load, rows_for, verify_spec
from scripts.pb2_d_rule_overlay import ARMS
from scripts.pb2_d_rule_scale_worker import attempt_id, classify, record_path, start_path

STAGE='PB2_D_TWO_PUBLIC_RULES_5600'
STUDY=AUTONOMY/'activations/PB2-D-two-public-rules-5600-20261207'
WORKER='scripts/pb2_d_rule_scale_worker.py'
RAW_CAP=42
HARD_SECONDS=7200


def publish(state,phase,status,message):
    phase['status']=status
    state.update(current_phase=f'{STAGE}_{status.upper()}',next_action=message)
    save(state)
    path=AUTONOMY/'latest-continuation.json'
    data=read_json(path); data[STAGE]=phase
    atomic_json(path,data)


def put(state,phase,key,name,data,status,message):
    path=STUDY/name
    if path.exists():
        raise ValueError(f'Immutable file already exists: {name}')
    atomic_json(path,{'at':utcnow(),**data}); phase[key]=ref(path)
    book(state,path); publish(state,phase,status,message)
    print(phase[key],flush=True)


def fixed_schedule(panel):
    cells=[(o,s) for o in sorted(panel['opponents']) for s in (0,1)]
    rng=random.Random(202612075601)
    result=[]
    for block in range(30):
        start=0 if block==0 else 2+12*(block-1)
        stop=2 if block==0 else start+12
        strata=[(i,o,s,r) for i,(o,s) in enumerate(cells) for r in range(start,stop)]
        rng.shuffle(strata)
        for i,o,s,r in strata:
            arms=list(ARMS); rng.shuffle(arms)
            for a in arms:
                result.append({'id':1200000+len(result),'block':block,'arm':a,'opponent':o,'seat':s,
                               'replicate':r,'policy_seed':202612075700+2*(16*r+i)})
    counts=Counter((r['arm'],r['opponent'],r['seat']) for r in result)
    if len(result)!=22400 or len(counts)!=64 or set(counts.values())!={350}:
        raise ValueError('The fixed replication requires four arms with 350 per opponent and physical seat')
    return result


def reserve(state, small_result):
    policy_file=AUTONOMY/'policy.json'
    prior=read_json(policy_file)['budget']
    used=state['budget_used']; cost=small_result['actual_cost']
    scale=22400/1024
    cpu=cost['cpu_job_wall_hours']*scale
    projected_disk=cost['new_workspace_artifacts_gib']*scale
    disk_budget=ceil(projected_disk*1.30+1)
    free=shutil.disk_usage(ROOT).free/GIB
    if free-disk_budget < prior['disk_free_gib_min']:
        raise OSError('The full retained replay projection would consume protected physical space')
    change=authorize(state,RAW_CAP,ceil(cpu*1.30+2)*3600)
    policy=read_json(policy_file)
    policy['budget']['new_workspace_artifacts_gib_max']=max(prior['new_workspace_artifacts_gib_max'],
                                                            ceil(used['new_workspace_artifacts_gib']+disk_budget))
    atomic_json(policy_file,policy)
    return {'initial_policy':prior,'forward_policy':policy['budget'],'current_physical_free_GiB':free,
            'projection_cpu_job_wall_hours':cpu,'projection_workspace_GiB':projected_disk,
            'reserved_workspace_growth_GiB':disk_budget,'initial_cpu_and_count_authorization':change,
            'basis':'Observed 1024-BO3 cost extrapolated to 22400 with 30% runway and two CPU hours for recovery. Original final reserves and physical free floor remain intact.'}


def register(state):
    previous=state['forward_phases'][SMALL]
    if previous['status']!='archived':
        raise ValueError('The 256-per-arm study must already be sealed')
    baseline=load(previous,'result'); base=load(previous,'formal_binding')
    if baseline['complete_BO3']!=1024 or not baseline['formal_all_arms_verified'] or base['D']['model_sha256']!=D_SHA:
        raise ValueError('The accepted four-arm original-D source is required')
    for item in base['runtime']:
        verify(item)
    verify_spec(base['D'])
    for item in read_json(verify(base['official_engine']))['files'].values():
        verify(item)
    verify(base['paired_mechanics_engine']); verify(base['old_guard_rule']); verify(base['old_energy_rule'])
    panel=read_json(verify(base['official_panel']))
    for spec in panel['opponents'].values():
        verify_spec(spec)
    previous_rows=rows_for(previous,'formal')
    if len(previous_rows)!=1024:
        raise ValueError('The original small study replay provenance is incomplete')
    older_public=set(base['excluded_visible_trajectories']); older_actor=set(base['excluded_actor_observation_traces'])
    older_public.update(r['trajectory'] for r in previous_rows)
    older_actor.update(r['series']['policy_diagnostics'][r['task']['seat']][0]['actor_observation_trace_sha256']
                       for r in previous_rows)
    schedule=fixed_schedule(panel)
    STUDY.mkdir(exist_ok=True)
    initial=dict(state['budget_used']); budget=reserve(state,baseline)
    phase={'stage_identity':STAGE,'runs':[],'initial_budget':initial,'matched_normal_completed':0}
    fields=('D','official_panel','paired_mechanics_engine','official_engine','public_donor_decks',
            'public_card_metadata','old_guard_rule','visible_guard_seed','old_energy_rule','native_acceptance')
    state['forward_phases'][STAGE]=phase
    put(state,phase,'protocol','PREREGISTRATION.json',{
        **{k:base[k] for k in fields},'accepted_small_protocol':previous['formal_binding'],
        'sealed_small_results_excluded':previous['result'],'schedule':schedule,'arms':ARMS,
        'excluded_public_trajectories':sorted(older_public),'excluded_actor_traces':sorted(older_actor),
        'excluded_small_episode_ids':sorted(r['episode_id'] for r in previous_rows),
        'native_rng_seed_exposed':False,'per_arm_complete_bo3':5600,'per_arm_panel_seat':350,
        'runtime':[ *base['runtime'],ref(ROOT/WORKER),ref(ROOT/'scripts/pb2_d_rule_scale_control.py')],
        'same_play_and_thinking_pipeline':base['think_budget'],
        'schedule_rule':'Randomize each fresh four-arm block while preserving 350 for each opponent and physical-seat cell. Same fixed policy seeds across the arms of each schedule slot. Official environment future RNG is inaccessible and no paired inference is assumed. The 1024-BO3 small study is excluded entirely.',
        'attempt_rule':'A durable started receipt precedes each game. A committed official result and replay are recovered after interruption even if the lane journal is incomplete. Only an infrastructure failure or an interrupted already-started game with no committed result can get one fixed-slot replacement. That attempt uses the original policy seeds. An illegal action, timeout or unexpected policy-random fallback stays a permanent failed slot. Unstarted slots resume without changing the attempt ordinal. All failed attempts, native data and cost remain.',
        'primary':'Strict complete-BO3 win rate BOTH minus D, equal weight across the sixteen opponent/seat cells. Report a two-sided 95% interval. Draws are nonwins in the strict measure and get half for the descriptive score.',
        'secondary':'Prespecified secondary contrasts KO−D, ENERGY−D, and KO−ENERGY. Report nominal 95% intervals and Bonferroni simultaneous 98.33% per contrast across this three-comparison family. Only the direct contrast can support one single rule outperforming the other. BOTH−KO−ENERGY+D interaction is descriptive.',
        'statistics':'20,000 independent BO3 bootstrap replications by arm×opponent×physical seat with fixed seed 202612075691. Main and ordinary secondary intervals use .025/.975 quantiles; family-adjusted use .05/6 and 1-.05/6. Report direction relative to zero and interval relative to ±5 percentage points. Smaller effects remain unresolved if compatible with the interval. The sample is fixed ahead of outcomes. No promotion or tuning.',
        'operations':{'maximum_registered_raw_including_recovery':RAW_CAP,'per_raw_hard_seconds':HARD_SECONDS,
                      'workers':'First 128 slots use accepted width 8 or lower if admissible memory requires it. Later admit 12 at >=23.5 GiB available, 10 at >=20.5, 8 at >=15, 6 at >=12, 4 at >=8. One owned bounded wave at a time, each CPU model thread fixed at one. Preserve protected disk and final work reserves.'},
        'budget':budget,
    },'ready','Run the first fixed 128-slot block and then continue the entire registered schedule')
    return phase


def alive(item):
    try:
        return abs(psutil.Process(item['pid']).create_time()-item['created'])<1
    except psutil.NoSuchProcess:
        return False


def recover_owner():
    state=read_json(AUTONOMY/'state.json')
    if not JOB_LOCK.exists():
        return
    active=read_json(JOB_LOCK)
    if active['job_kind']!=STAGE+'_formal' or alive(active):
        raise RuntimeError('The lease belongs to a live or different research controller')
    folder=ROOT/'runs'/active['run_id']; proof=read_json(folder/'REGISTRATION.json')
    if proof['identity']!=active or any(alive(read_json(p)) for p in folder.glob('lane-*/PROCESS.json')):
        raise RuntimeError('The previously owned native processes have not fully exited')
    phase=state['forward_phases'][STAGE]
    if state.get('active_job')==active:
        job,=(r for r in phase['runs'] if r['run_id']==active['run_id'])
        fee=folder/'attempts.json'
        if not fee.exists():
            elapsed=max(0,min(time.time(),proof['deadline'])-(proof['deadline']-active['limit_seconds']))
            atomic_json(fee,[{'status':'failed','failure':'orphaned bounded local wave','wall_seconds':elapsed,
                              'time_charge_conservative_to_first_observation_or_deadline':True}])
        charge=sum(r['wall_seconds'] for r in read_json(fee))
        state['budget_used']['cpu_job_wall_hours']+=charge/3600
        state['budget_used']['new_workspace_artifacts_gib']+=sum(p.stat().st_size for p in folder.rglob('*') if p.is_file())/GIB
        job['attempt']=ref(fee)
        state.update(active_job=None,active_run_id=None,last_run_id=active['run_id'])
        publish(state,phase,'formal_failed','Recover only already committed source rows from the closed owned wave')
    elif state.get('active_job') is not None or state.get('last_run_id')!=active['run_id']:
        raise RuntimeError('The active and persisted lease identities differ')
    JOB_LOCK.unlink()


def records(run,plan):
    if 'result' in run:
        return read_lanes(run['result'])
    folder=ROOT/'runs'/run['run_id']
    cached=folder/'RECOVERED_ATTEMPTS.json'
    if cached.exists():
        return read_json(cached)['rows']
    recovered=[]
    for f in sorted(folder.glob('lane-*/PARAMETERS.json')):
        lane=f.parent
        for case in read_json(f)['assignments']:
            s=start_path(lane,case); r=record_path(lane,case)
            if s.exists():
                guard=read_json(s)
                if guard['case']!=case or guard['series_id']!=attempt_id(case):
                    raise ValueError('Recovered started attempt differs from its owned lane schedule')
                recovered.append(read_json(r) if r.exists() else classify(lane,case,plan,interrupted=True))
    atomic_json(cached,{'at':utcnow(),'rows':recovered})
    run['recovered_attempts']=ref(cached)
    return recovered


class Ledger:
    def __init__(self,plan):
        self.plan=plan
        self.attempts=defaultdict(dict)
        self.done={}
        self.ids=set(plan['excluded_small_episode_ids'])
        self.trajectories=set(plan['excluded_public_trajectories'])
        self.prior_actor=set(plan['excluded_actor_traces'])
        self.slots={t['id']:t for t in plan['schedule']}

    def add(self,rows):
        for r in rows:
            t=r['task']; i=t['id']; k=r['attempt']
            if t!=self.slots[i] or k not in (1,2) or k in self.attempts[i] or i in self.done:
                raise ValueError('Recovered attempts duplicate or change fixed slots')
            self.attempts[i][k]=r
            if r['status']=='accepted':
                if r['episode_id'] in self.ids or r['trajectory'] in self.trajectories or r['actor_sha'] in self.prior_actor:
                    raise ValueError('Duplicate or historically excluded complete BO3')
                self.done[i]=r; self.ids.add(r['episode_id']); self.trajectories.add(r['trajectory'])

    def pending(self,tasks):
        pending=[]
        for t in tasks:
            previous=self.attempts[t['id']]
            if t['id'] in self.done or len(previous)==2 or any(
                    r['status']=='policy_protocol_failure' for r in previous.values()):
                continue
            pending.append({'task':t,'attempt':max(previous,default=0)+1})
        return pending


def wait_admission(first):
    memory=psutil.virtual_memory().available/GIB
    while memory<8:
        time.sleep(45)
        memory=psutil.virtual_memory().available/GIB
    policy=read_json(AUTONOMY/'policy.json')['budget']
    if shutil.disk_usage(ROOT).free/GIB<policy['disk_free_gib_min']+1:
        raise OSError('Protected free space prevents dispatch of the next owned wave')
    width=12 if memory>=23.5 else 10 if memory>=20.5 else 8 if memory>=15 else 6 if memory>=12 else 4
    return min(8,width) if first else width


def run():
    with exclusive(LOCK):
        recover_owner()
        state=state_for_study(); phase=state['forward_phases'].get(STAGE) or register(state)
        if phase['status']=='archived':
            return
        plan=load(phase,'protocol'); ledger=Ledger(plan)
        for old in phase['runs']:
            ledger.add(records(old,plan))
        for item in plan['runtime']:
            verify(item)
        for wave in range(30):
            tasks=[t for t in plan['schedule'] if t['block']==wave]
            while pending:=ledger.pending(tasks):
                if len(phase['runs'])>=RAW_CAP:
                    raise RuntimeError('Fixed operational recovery ceiling reached before the full schedule')
                width=wait_admission(wave==0)
                count=len(phase['runs'])
                try:
                    launch(state,phase,'formal',pending,WORKER,HARD_SECONDS,width=width,publisher=publish)
                except RuntimeError:
                    if len(phase['runs'])==count:
                        raise
                    folder=ROOT/'runs'/phase['runs'][-1]['run_id']
                    # A deterministic worker exception is diagnosed before a new ticket.
                    failures=[p for p in folder.glob('lane-*/stderr.log') if p.stat().st_size]
                    if failures and not all('TimeoutError' in p.read_text(encoding='utf-8') for p in failures):
                        raise
                ledger.add(records(phase['runs'][-1],plan))
                phase['matched_normal_completed']=len(ledger.done)
                publish(state,phase,'progress','Continue the remaining fixed balanced slots')
                print({'wave':wave,'accepted':len(ledger.done),'arms':dict(Counter(r['task']['arm'] for r in ledger.done.values())),
                       'observed_started_attempts':sum(map(len,ledger.attempts.values()))},flush=True)
        from scripts.pb2_d_rule_scale_report import archive
        archive(state,phase,plan,ledger)


if __name__=='__main__':
    run()
