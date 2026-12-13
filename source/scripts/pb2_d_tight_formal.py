"""Fixed, resumable 221k-scale complete BO3 evaluation with protected storage."""
from collections import Counter
from math import ceil
from pathlib import Path
import gzip
import json
import shutil
import time

from ptcg_lab.io import atomic_json,read_json,utcnow
from scripts.hs2_hand_outcome_sort_control import read_lanes
from scripts.hs2_hand_outcome_data import public_digest
from scripts.hs4_action_loss_control import authorize
from scripts.hs4_register import ref,verify
from scripts.pb2_d_rule_scale_control import Ledger,alive
from scripts.pb2_d_tight_control import AUTONOMY,GIB,JOB_LOCK,PARENT,ROOT,STAGE,STUDY,book,dispatch,episodes,frozen_tasks,load,publish,put
from scripts.pb2_d_tight_worker import attempt_files,classify,series_number
from scripts.panel_response_worker import source_context
from scripts.pb2_d_rule_worker import load_gzip


def recover_owned():
    lease=read_json(JOB_LOCK)
    if lease['job_kind']!=STAGE+'_formal' or alive(lease):
        raise RuntimeError('The project lease is owned by a live or different controller')
    folder=ROOT/'runs'/lease['run_id']; opened=read_json(folder/'REGISTRATION.json')
    if opened['identity']!=lease or any(alive(read_json(f)) for f in folder.glob('lane-*/PROCESS.json')):
        raise RuntimeError('The bounded owned wave still has a live worker or different identity')
    state=read_json(AUTONOMY/'state.json'); phase=state['forward_phases'][STAGE]
    if state.get('active_job')==lease:
        item,=(r for r in phase['runs'] if r['run_id']==lease['run_id'])
        fee=folder/'attempts.json'
        if not fee.exists():
            start=opened['deadline']-lease['limit_seconds']
            charge=max(0.,min(time.time(),opened['deadline'])-start)
            atomic_json(fee,[{'status':'failed','failure':'orphaned local formal wave','wall_seconds':charge,
                              'conservative_bound_on_unobserved_exit':True}])
        state['budget_used']['cpu_job_wall_hours']+=sum(r['wall_seconds'] for r in read_json(fee))/3600
        state['budget_used']['new_workspace_artifacts_gib']+=sum(r.stat().st_size for r in folder.rglob('*') if r.is_file())/GIB
        item['attempt']=ref(fee); state.update(active_job=None,active_run_id=None,last_run_id=lease['run_id'])
        publish(state,phase,'formal_failed','Verify only the originally owned complete and interrupted receipts')
    elif state.get('active_job') is not None or state.get('last_run_id')!=lease['run_id']:
        raise ValueError('Cannot reconcile the existing lease to the exact closed source')
    JOB_LOCK.unlink()


def allocate(state,phase,n,observed):
    anchor=phase['runs'][-1]; folder=ROOT/'runs'/anchor['run_id']; live_files=[p for p in folder.rglob('*') if p.is_file()]
    raw=[verify(r['source']) for r in observed]; replay_bytes=sum(p.stat().st_size for p in raw)
    measured_cpu=sum(x['wall_seconds'] for x in read_json(verify(anchor['attempt'])))
    power=load(phase,'power'); q=power['coverage_fraction']
    per_raw=replay_bytes/len(raw)
    physical_other=sum(4096*ceil(p.stat().st_size/4096) for p in live_files if p.suffix!='.gz' and not p.name.startswith('agent-logs-'))
    expected_physical=(per_raw*(q+1/256)+physical_other/len(observed))*n/GIB
    # Allow for extra triggered replays, compact per-series status files, and
    # minimal raw failures. Existing original archives remain accounted for.
    space=ceil(expected_physical*1.25+1.0)
    policy_path=AUTONOMY/'policy.json'; existing=read_json(policy_path)['budget']
    free=shutil.disk_usage(ROOT).free/GIB
    if free-space<existing['disk_free_gib_min']:
        raise OSError(f'Full independent workload requires {space} GiB above the protected {existing["disk_free_gib_min"]} GiB disk floor; available {free:.2f} GiB')
    projected=measured_cpu/len(observed)*n/3600
    waves=ceil(n/(32*48))
    cpu=ceil(projected*1.3+3)
    quota=authorize(state,waves+12,cpu*3600)
    policy=read_json(policy_path); used=state['budget_used']['new_workspace_artifacts_gib']
    policy['budget']['new_workspace_artifacts_gib_max']=max(existing['new_workspace_artifacts_gib_max'],ceil(used+space))
    atomic_json(policy_path,policy)
    return {'technical_full_BO3':len(observed),'technical_CPU_wall_seconds':measured_cpu,
            'projected_new_CPU_job_hours':projected,'reserved_new_CPU_job_hours':cpu,
            'average_technical_raw_replay_bytes':per_raw,'projected_new_physical_GiB':expected_physical,
            'reserved_new_physical_GiB':space,'physical_free_GiB':free,'protected_final_policy':policy['budget'],
            'authorizations':quota,'normal_waves':waves,'max_formal_raws':waves+12,'per_wave_hard_seconds':10800}


def preregister(state,phase):
    engineer=load(phase,'engineering'); old=load(phase,'power'); n=old['chosen_fixed_official_total']
    smoke=episodes(phase,'smoke'); fixture=episodes(phase,'fixture')
    if len(smoke)!=128 or any(r['status']!='accepted' or not r.get('source') for r in smoke):
        raise ValueError('Complete technical official fixture must pass before new scientific enrollment')
    if len({r['episode_id'] for r in smoke})!=128 or len({r['trajectory'] for r in smoke})!=128:
        raise ValueError('Fresh technical source identifiers failed uniqueness')
    reps={}
    for r in smoke:
        t=r['task']; reps.setdefault((t['opponent'],t['seat'],t['arm']),r)
    if len(reps)!=32:
        raise ValueError('The saved compact identity verification must cover all frozen arm/seat stratum types')
    for r in reps.values():
        ep=load_gzip(verify(r['source'])); aligned,*_=source_context(ep,r['source']['sha256'])
        if r['trajectory']!=public_digest(aligned,ep):
            raise ValueError('Compact native source hash differs from the complete original archive algorithm')
    panel=read_json(verify(engineer['official_panel'])); schedule=frozen_tasks(panel['opponents'],n,'formal')
    file=STUDY/'FORMAL_FIXED_SCHEDULE.json.gz'
    if file.exists(): raise ValueError('The fixed schedule has already been sealed')
    tmp=file.with_suffix('.partial')
    with gzip.open(tmp,'wt',encoding='utf8',compresslevel=4) as f:
        json.dump(schedule,f,separators=(',',':'))
    tmp.replace(file); book(state,file); phase['schedule']=ref(file)
    budget=allocate(state,phase,n,smoke)
    parents=state['forward_phases'][PARENT]; previous=load(parents,'protocol')
    cohort=load(phase,'historical_exclusion')['rows']
    skip_ids=set(previous['excluded_small_episode_ids']); skip_public=set(previous['excluded_public_trajectories']); skip_actor=set(previous['excluded_actor_traces'])
    for r in [*cohort,*smoke]:
        skip_ids.add(r['episode_id']); skip_public.add(r['trajectory']); skip_actor.add(r['actor_sha'])
    exclusions=STUDY/'FORMAL_FULL_SOURCE_EXCLUSION.json'
    atomic_json(exclusions,{'excluded_small_episode_ids':sorted(skip_ids),'excluded_public_trajectories':sorted(skip_public),
                           'excluded_actor_traces':sorted(skip_actor)}); book(state,exclusions)
    inputs={k:v for k,v in engineer.items() if k not in ('at','fixtures','technical_smoke','budget','runtime')}
    put(state,phase,'formal_plan','PREREGISTRATION.json',{
        **inputs,'runtime':[*engineer['runtime'],ref(Path(__file__).resolve()),ref(ROOT/'scripts/pb2_d_tight_control.py')],
        'fixed_schedule':phase['schedule'],'excluded_all_older_whole_sources':ref(exclusions),
        'technical_fixture':phase['fixture'],'technical_smoke_excluded':phase['smoke'],
        'technical_acceptance':{'old_D_prompts_and_GRU_exact':sum(r['D_action_and_GRU_equal'] for r in fixture),
             'old_original_opponent_prompts_exact':sum(r['opponent_exact_replayed_prompts'] for r in fixture),
             'narrow_first_roots_verified':sum(bool(r['first_guard']) for r in fixture),
             'new_validation_sources_complete_and_excluded':len(smoke),'compact_source_digest_matches_full_archive':len(reps)},
        'policy':'Same frozen Windows official CABT v2 BO3, D weights, features, physical seat and original decks; both arms shadow existing public short guard. Only TIGHT may make a complete old guard adjustment where the frozen native proof retains every original D knockout target, original target set is nonempty, and the full-effect immediate prize count strictly increases. Preserve exact original D or safety fallback everywhere else. Attachment disabled. No exposure of hidden hand or unknown deck.',
        'one_controlled_job':True,'n_complete_fixed':n,'n_per_arm':n//2,'n_per_arm_opponent_seat':n//32,
        'primary':'Effect on strict complete BO3 win probability across all 16 equally weighted opponent × physical-seat cells. For each complete series compute R=0 if the common first eligible root never occurs and R=Y−m(X) otherwise, where Y is actual strict BO3 win and X is recorded before any override. Estimate mean R in active minus mean R in control per cell and equal-weight the sixteen differences. H and X are upstream of the first arm difference, so their mean balancing terms cancel in expectation. Root effects later in the series are included in actual Y. Common policy seeds do not pair native RNG.',
        'frozen_public_prognostic':old['prognostic_model'],'coverage':'Report total strict W/D/L and raw win difference with ordinary 95% interval in addition to the primary. Report unconditional first-hit and actual intervention frequencies per group and cell, fallback and short-proof coverage. Keep every full official score and outcome source identity. Per-sampled whole BO3 bootstraps in arm × opponent × physical-seat strata, 20,000 seeded 202612088610. Primary effect direction from 95% CI relative to zero and practical planning margin 0.10pp. Historic 5pp rule remains separate for promotion.',
        'complete_source_storage':'Every normal slot retains official per-BO3 outcomes, physical seeds, first-eligible annotation and native environment UUID plus whole public trajectory hash. Preserve full native replays for all eligible, failed, or mandatory fixed raw-audit slots (~1/256). No-trigger replays outside this fixed audit are represented by compact receipts and full hashes. No source reused or pooled with earlier runs.',
        'scientific_stop':'Fixed 221376 complete BO3 slots at 6918 per arm/cell. No stop, enlargement, reweighting or policy tune based on outcomes. Technical replacement at most once for recoverable environment/interruption, same slot and policy seeds. Runtime-deterministic actor/legality/timeouts are not discardable replacements. Preserve failed attempts. Full prespecified readout and no automatic promotion.',
        'budget':budget,
    },'formal_ready','Start the fixed full-size new official BO3 schedule')
    print({'planned':n,'technical_CPU_wall':budget['technical_CPU_wall_seconds'],'projected_CPU_hours':budget['projected_new_CPU_job_hours'],
           'reserved_disk_GiB':budget['reserved_new_physical_GiB']},flush=True)


def rows_from(run,plan):
    if run.get('result'): return read_lanes(run['result'])
    folder=ROOT/'runs'/run['run_id']; cache=folder/'RECOVERED_ATTEMPTS.json'
    if cache.exists(): return read_json(cache)['recovered']
    rows=[]
    for lane in sorted(folder.glob('lane-*/PARAMETERS.json')):
        for case in read_json(lane)['assignments']:
            a,b,c=attempt_files(lane.parent,case)
            if not a.exists(): continue
            if read_json(a)['case']!=case: raise ValueError('Recovered attempt identity or original lane schedule differs')
            rows.append(read_json(c) if c.exists() else classify(lane.parent,case,plan,interrupted=True))
    atomic_json(cache,{'at':utcnow(),'recovered':rows});run['recovered']=ref(cache)
    return rows


def storage_guard(state,plan,pending):
    policy=read_json(AUTONOMY/'policy.json')['budget']; budget=plan['budget']
    work_bound=max(.25,budget['projected_new_physical_GiB']*len(pending)/plan['n_complete_fixed']*1.5)
    if shutil.disk_usage(ROOT).free/GIB < policy['disk_free_gib_min']+work_bound:
        raise OSError('The next fixed official wave would enter protected physical storage')
    if state['budget_used']['new_workspace_artifacts_gib']+work_bound>policy['new_workspace_artifacts_gib_max']:
        raise OSError('The next fixed official wave would exceed the declared workset reservation')


def study(state,phase):
    if phase['status']=='archived': return
    if phase['status']=='smoke_complete': preregister(state,phase)
    plan=load(phase,'formal_plan')
    with gzip.open(verify(plan['fixed_schedule']),'rt',encoding='utf8') as stream:
        schedule=json.load(stream)
    exclusion=read_json(verify(plan['excluded_all_older_whole_sources']))
    ledger=Ledger({'schedule':schedule,**exclusion})
    for run in phase['runs']:
        if run['mode']=='formal': ledger.add(rows_from(run,plan))
    for item in plan['runtime']: verify(item)
    by_wave={w:[] for w in range(plan['budget']['normal_waves'])}
    for t in schedule: by_wave[t['block']].append(t)
    for w,chunk in by_wave.items():
        while queue:=ledger.pending(chunk):
            if sum(r['mode']=='formal' for r in phase['runs'])>=plan['budget']['max_formal_raws']:
                raise RuntimeError('The fixed operational cap has been exhausted')
            storage_guard(state,plan,queue)
            raw_before=len(phase['runs'])
            try:
                dispatch(state,phase,'formal_plan','formal',queue,plan['budget']['per_wave_hard_seconds'],formal=True)
            except RuntimeError:
                if len(phase['runs'])==raw_before: raise
                folder=ROOT/'runs'/phase['runs'][-1]['run_id']
                stderr=[p for p in folder.glob('lane-*/stderr.log') if p.stat().st_size]
                if stderr and not all('TimeoutError' in p.read_text(encoding='utf8') for p in stderr): raise
            ledger.add(rows_from(phase['runs'][-1],plan))
            phase['complete_BO3']=len(ledger.done)
            phase['accepted_arm_counts']=dict(Counter(r['task']['arm'] for r in ledger.done.values()))
            publish(state,phase,'progress','Continue the pre-registered opponent and seat blocks')
            print({'wave':w,'normal_complete':phase['complete_BO3'],'arms':phase['accepted_arm_counts'],
                   'started_attempts':sum(map(len,ledger.attempts.values()))},flush=True)
    from scripts.pb2_d_tight_report import seal
    seal(state,phase,plan,ledger)
