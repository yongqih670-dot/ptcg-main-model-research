"""Fresh complete-BO3 sources for the single public evolution-line condition."""
from collections import Counter
import gzip
import json
import math
import os
from pathlib import Path
import random
import subprocess
import sys
import time
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
import psutil

from ptcg_lab.damage_counter_ko_guard import feasible_groups
from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import append_series, atomic_json, read_json, utcnow
from ptcg_lab.ko_evolution_line import can_clear, evolution_sources, live_lines, newly_cleared_lines
from ptcg_lab.processes import KillOnCloseJob
from scripts.damage_counter_expansion import ledger
from scripts.damage_counter_mechanics import components
from scripts.hs4_action_loss_control import authorize
from scripts.hs4_register import ref, verify
from scripts.ko_guard_control import records
from scripts.ko_guard_followup_trace import STAGE, STUDY, publish
from scripts.ko_guard_terminal import score
from scripts.ko_guard_terminal_control import ENDPOINTS, paired, panel_intervals
from scripts.ko_guard_visible_proof import VisibleSeedPrior
from scripts.ko_guard_worker import proof, roots
from scripts.looking_prior_control import GIB, JOB_LOCK, LOCK, state_for_study
from scripts.panel_response_worker import live_source


def freeze(state, phase):
    if phase['status'] != 'trace_complete':
        raise ValueError('Finish tracing before locking the single candidate')
    parent = state['forward_phases']['DH6_KO_GUARD']
    last = read_json(verify(parent['protocol']))
    analysis = STUDY/'MECHANISM_RESULT.json'
    diagnosis = read_json(analysis)
    matched = [r for r in diagnosis['legacy_development_feature_rows'] if r['newly_cleared_species']]
    reliable = {(r['task']['id'], r['step']) for r in diagnosis['case_analysis'] if r['group'] == 'stable_positive'}
    if not reliable <= {(r['task']['id'], r['step']) for r in matched} or any(
            r['score'] is not None and r['score'] <= 0 for r in matched):
        raise ValueError('The proposed visible filter failed to distinguish the old directions')
    panel = list(read_json(verify(last['official_panel']))['opponents'])
    if len(panel) != 8:
        raise ValueError('The original eight opponents must stay fixed')
    excluded = set(last['excluded_full_source_fingerprints'])
    excluded.update(r['source_trace_sha256'] for r in records(parent, 'survey'))
    tasks = []
    for block in range(6):
        order = [(o, s, n) for o in panel for s in (0, 1) for n in range(16*block, 16*(block+1))]
        random.Random(202612052363 + block).shuffle(order)
        for opponent, seat, replicate in order:
            index = len(tasks)
            tasks.append({'id': 940000+index, 'mode': 'off', 'opponent': opponent, 'seat': seat, 'replicate': replicate,
                          'policy_seed': 202612056280+2*index, 'matched_slot': 940000+index})
    budget = authorize(state, 6, 6*10800)
    runtime = list({r['path']: r for r in [*last['runtime'], *(ref(ROOT/n) for n in (
        'scripts/ko_guard_followup_fresh.py', 'scripts/ko_guard_visible_proof.py', 'scripts/ko_guard_terminal.py',
        'scripts/ko_guard_followup_analysis.py', 'ptcg_lab/ko_evolution_line.py', 'ptcg_lab/public_cg/metadata.json'))]}.values())
    for item in runtime:
        verify(item)
    path = STUDY/'FRESH_PREREGISTRATION.json'
    atomic_json(path, {'at': utcnow(), 'parent': parent['decision_receipt'], 'trace_analysis': ref(analysis),
        'calibration': last['calibration'], 'panel': last['official_panel'], 'runtime': runtime,
        'single_condition': diagnosis['classification_uses_only_pre_action_public_inputs'],
        'old_trigger_source_count': diagnosis['legacy_BO3_trigger_count'], 'old_sources': 768,
        'comparators': ['frozen DH1-off', 'same model plus one evolution-line filter on the unchanged guarded allocation'],
        'source_size': {'initial': 1024, 'maximum': 1536, 'per_wave': 256,
            'extension_rule': 'Enroll the remaining two waves only if fewer than 3 sources trigger in the first 1024. Read only mechanical exposure. The older cue rate makes a low support result possible at the cap.'},
        'worker_limits': 'One local job. Up to eight single-thread Windows lanes under existing policy, with at least 15 GiB free memory for eight lanes, 12 GiB for six, and 8 GiB for four. All lanes owned and hard bounded.',
        'readout': 'Score every verified trigger with two disjoint public banks of 16 native terminal pairs. Same visible continuation and current sampled worlds per pair. Group and stratify resampling by source BO3, opponent and seat. The short candidate proof uses only permitted pre-action information and the preset policy seed.',
        'coverage_ceiling': 'Bound the maximum full BO3 improvement by any first divergence under the frozen baseline. Use a simultaneous one-sided 95 percent Hoeffding upper bound across the two possible cohort sizes, with 2.5 percent allocated to each size. Count any unproved nontrigger as a potential trigger.',
        'unchanged_gates': last['gates'], 'tasks': tasks, 'excluded': sorted(excluded), 'budget': budget})
    phase.update(fresh_protocol=ref(path), fresh_cursor=0)
    state['budget_used']['new_workspace_artifacts_gib'] += (path.stat().st_size + analysis.stat().st_size)/GIB
    publish(state, phase, 'fresh_ready', 'Use the frozen visible line condition in the independent cohort')
    print(phase['fresh_protocol'], {'initial': 1024, 'maximum': 1536}, flush=True)


def worker(config):
    from ptcg_lab.evaluate import load_official

    cfg = read_json(config)
    plan = read_json(verify(cfg['protocol']))
    for item in plan['runtime']:
        verify(item)
    calibration = read_json(verify(plan['calibration']))
    for item in read_json(verify(calibration['native_windows_official']))['files'].values():
        verify(item)
    panel = read_json(verify(plan['panel']))
    runtime, engine, prior = components(calibration)
    folder = config.parent
    official = load_official(folder)
    evolves = evolution_sources(engine.cards)
    seen = set(plan['excluded']) | set(cfg['prior_wave_fingerprints'])

    def check():
        if time.time() >= cfg['deadline'] - 30:
            raise TimeoutError('Fresh native work hit the owned wall limit')

    for i, task in enumerate(cfg['tasks'], 1):
        check()
        source = live_source(folder, task, panel, runtime, official)
        digest = source['source_trace_sha256']
        if digest in seen:
            raise ValueError('A fresh official complete BO3 repeats a prior one')
        seen.add(digest)
        with gzip.open(verify(source['source']), 'rt', encoding='utf-8') as stream:
            raw = json.load(stream)
        seat = task['seat']
        all_effects, potential = roots(raw, seat, engine.cards)
        allowed = VisibleSeedPrior(prior, task['policy_seed'])
        checked, unavailable, hits = 0, 0, []
        for step in potential:
            check()
            visible = raw['steps'][step][seat]['observation']
            lines = live_lines(visible['current']['players'][1-seat], engine.cards, evolves)
            if not can_clear(lines, feasible_groups(visible, engine.cards)):
                continue
            checked += 1
            case = dict(source, step=step)
            forecast = proof(case, runtime, engine, allowed, check)
            if forecast['status'] != 'covered':
                unavailable += 1
                continue
            if not forecast['programs'].get('guarded'):
                continue
            pair = forecast['arms']
            removed = newly_cleared_lines(lines, pair['base']['KO'], pair['guarded']['KO'])
            if not removed:
                continue
            bank = folder/f"PAIRS_{task['id']}_{step}.jsonl"
            case['proof'] = {**forecast, 'programs': {'guarded': forecast['programs']['guarded']}}
            terminal = score(case, runtime, engine, prior, panel, 16, check, lambda value: append_series(bank,value))
            hits.append({'step': step, 'newly_cleared_species': removed, 'proof': forecast,
                         'bank': ref(bank), 'worlds': terminal['worlds']})
        append_series(folder/'SOURCES.jsonl', {**source, 'all_effects': all_effects, 'feasible': len(potential),
                    'checked': checked, 'unavailable': unavailable, 'triggers': hits})
        atomic_json(folder/'PROGRESS.json', {'complete_sources': i, 'expected': len(cfg['tasks'])})
    atomic_json(folder/'RESULT.json', {'journal': ref(folder/'SOURCES.jsonl'), 'complete_sources': len(cfg['tasks'])})


def rows_for(phase):
    items = [row for run in phase['runs'] if run['mode']=='fresh' and 'result' in run
             for lane in read_json(verify(run['result']))['lanes'] for row in ledger(lane['journal'])]
    return sorted(items,key=lambda r:r['task']['id'])


def launch(state, phase, tasks, seen, excluded):
    start=time.monotonic()
    limit=10800
    budget=authorize(state,1,limit)
    deadline=time.time()+limit
    free=psutil.virtual_memory().available/GIB
    if free<8:
        raise OSError('Shared memory below the permitted native job floor')
    lanes=8 if free>=15 else 6 if free>=12 else 4
    name=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'_ko-line-fresh_'+uuid4().hex[:6]
    path=ROOT/'runs'/name
    path.mkdir()
    job={'run_id':name,'pid':os.getpid(),'created':psutil.Process().create_time(),'compute_kind':'cpu',
         'job_kind':'DH6_ko_line_fresh','workers':lanes,'limit_seconds':limit}
    with JOB_LOCK.open('x',encoding='utf-8') as lock:
        json.dump(job,lock)
    stage={'run_id':name,'mode':'fresh'}
    phase['runs'].append(stage)
    atomic_json(path/'REGISTRATION.json',{'at':utcnow(),'identity':job,'protocol':phase['fresh_protocol'],'budget':budget,'deadline':deadline})
    state['budget_used']['executed_research_experiments']+=1
    state['research_stage']['regular_raw_runs']+=1
    state.update(active_job=job,active_run_id=name)
    publish(state,phase,'fresh_active','Generate the prescribed sources and preserve paired branch banks unopened')
    print(job,flush=True)
    guard=KillOnCloseJob()
    jobs=[]
    failure=None
    try:
        env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1','CUDA_VISIBLE_DEVICES':'','OMP_NUM_THREADS':'1',
             'MKL_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1'}
        for index in range(lanes):
            home=path/f'lane-{index:02d}'
            home.mkdir()
            subset=tasks[index::lanes]
            cfg=home/'PARAMETERS.json'
            atomic_json(cfg,{'protocol':phase['fresh_protocol'],'deadline':deadline,'tasks':subset,
                             'prior_wave_fingerprints':sorted(seen)})
            with (home/'stdout.log').open('xb') as so,(home/'stderr.log').open('xb') as se:
                child=subprocess.Popen([sys.executable,'-B',str(Path(__file__).resolve()),'worker',str(cfg)],cwd=ROOT,env=env,stdout=so,stderr=se)
                jobs.append((child,home,subset))
                try:
                    guard.assign(child.pid)
                except BaseException:
                    child.terminate()
                    child.wait(timeout=20)
                    raise
            atomic_json(home/'PROCESS.json',{'pid':child.pid,'created':psutil.Process(child.pid).create_time()})
        while any(child.poll() is None for child,_,_ in jobs):
            if time.time()>=deadline or any(child.poll() not in (None,0) for child,_,_ in jobs):
                raise RuntimeError('An owned fresh worker failed or exceeded the fixed wall clock limit')
            time.sleep(2)
        finished=[]
        cohort=set(seen)|set(excluded)
        for child, home, subset in jobs:
            if child.returncode:
                raise RuntimeError(f'{home.name} failed')
            receipt=read_json(home/'RESULT.json')
            rows=ledger(receipt['journal'])
            if [r['task'] for r in rows]!=subset:
                raise ValueError('Closed fresh roster has missing or wrong schedule entries')
            for row in rows:
                trace=row['source_trace_sha256']
                if trace in cohort:
                    raise ValueError('Closed fresh roster has a duplicate complete source BO3')
                cohort.add(trace)
            finished.append(receipt)
        result=path/'RESULT.json'
        atomic_json(result,{'at':utcnow(),'lanes':finished,'new_complete_sources':len(tasks)})
        stage['result']=ref(result)
        phase['fresh_cursor']+=len(tasks)
    except Exception as exc:
        failure=str(exc)
    finally:
        guard.close()
        for child,_,_ in jobs:
            if child.poll() is None:
                child.wait(timeout=20)
        log=path/'attempts.json'
        elapsed=time.monotonic()-start
        atomic_json(log,[{'status':'failed' if failure else 'complete','failure':failure,'counted_execution_seconds':elapsed}])
        stage['attempt']=ref(log)
        state['budget_used']['cpu_job_wall_hours']+=elapsed/3600
        state['budget_used']['new_workspace_artifacts_gib']+=sum(p.stat().st_size for p in path.rglob('*') if p.is_file())/GIB
        if read_json(JOB_LOCK)!=job:
            raise ValueError('The fresh task lease identity changed')
        state.update(active_job=None,active_run_id=None,last_run_id=name)
        publish(state,phase,'fresh_failed' if failure else 'fresh_partial','Apply only the predefined exposure-based recruiting rule')
        JOB_LOCK.unlink()
    if failure:
        raise RuntimeError(failure)


def collect(state,phase):
    if phase['status'] not in ('fresh_ready','fresh_partial'):
        raise ValueError('Fresh source collection is not admitted')
    cfg=read_json(verify(phase['fresh_protocol']))
    while True:
        rows=rows_for(phase)
        n=len(rows)
        if n!=phase['fresh_cursor'] or [r['task'] for r in rows]!=cfg['tasks'][:n]:
            raise ValueError('Fresh-source cursor does not agree with sealed sources')
        fired=sum(bool(r['triggers']) for r in rows)
        if n==1024:
            note=STUDY/'FRESH_ENROLLMENT_DECISION.json'
            if not note.exists():
                atomic_json(note,{'at':utcnow(),'new_sources':n,'trigger_sources':fired,
                                  'extend':fired<3,'terminal_banks_opened':0})
                phase['enrollment_decision']=ref(note)
                state['budget_used']['new_workspace_artifacts_gib']+=note.stat().st_size/GIB
                publish(state,phase,'fresh_partial','Record the exposure-only decision at 1024')
                print(phase['enrollment_decision'],fired,flush=True)
        if n==1536 or (n==1024 and fired>=3):
            publish(state,phase,'fresh_complete','Open terminal outcomes after fixed recruitment is complete')
            return
        launch(state,phase,cfg['tasks'][n:n+256],{r['source_trace_sha256'] for r in rows},cfg['excluded'])


def review(state,phase):
    if phase['status']!='fresh_complete':
        raise ValueError('Preserve stopping order before reading terminal outcomes')
    cfg=read_json(verify(phase['fresh_protocol']))
    gate=cfg['unchanged_gates']
    rows=rows_for(phase)
    cells=[(r['task']['opponent'],r['task']['seat']) for r in rows]
    occupancy=Counter(cells)
    if len(occupancy)!=16 or len(set(occupancy.values()))!=1:
        raise ValueError('Unbalanced physical seats or opponents in the official source cohort')
    matrix=np.zeros((len(rows),len(ENDPOINTS),4),dtype=np.float64)
    positive=set()
    result_counts=Counter()
    report=[]
    for i,row in enumerate(rows):
        matrix[i,0,3]=len(row['triggers'])
        matrix[i,1,3]=row['feasible']
        for trigger in row['triggers']:
            banks=ledger(trigger['bank'])
            paired_worlds=[v for block in banks for v in block['pairs']]
            if [len(r['pairs']) for r in banks]!=[16,16] or len({v['seed'] for v in paired_worlds})!=32 or trigger['worlds']!=32:
                raise ValueError('An independent terminal bank is incomplete or repeats its seed')
            result=paired(paired_worlds,'guarded','base')
            halves=[paired(b['pairs'],'guarded','base')['paired_point'][0] for b in banks]
            for key in (0,1):
                matrix[i,key,:3]+=np.array(result['paired_point'])
            result_counts['scheduled_pairs']+=32
            result_counts['complete_terminal_pairs']+=result['complete_worlds']
            clears=result['paired_point'][0]>=gate['changed_action_min'] and result['conservative_95'][0]>0 and min(halves)>0
            if clears:
                positive.add(row['task']['id'])
            for world in paired_worlds:
                a,b=(world['arms'][tag] for tag in ('base','guarded'))
                exact=all(v.get('immediate') and all(v['immediate'][k]==trigger['proof']['arms'][tag][k]
                      for k in ('KO','prizes','result')) for tag,v in (('base',a),('guarded',b)))
                result_counts['exact_immediate_KO_prize_terminal_pairs']+=bool(exact)
                early=b.get('immediate',{}).get('result',-1)==row['task']['seat']
                result_counts['guard_immediate_win']+=early
                result_counts['guard_immediate_win_and_original_eventual_win']+=early and a['terminal']==1
            report.append({'task':row['task'],'step':trigger['step'],'species':trigger['newly_cleared_species'],
                           'scores':result,'two_bank_points':halves,'robust_source_root':clears,'bank':trigger['bank']})
    fired=sum(bool(r['triggers']) for r in rows)
    unknown_root=sum(r['unavailable'] for r in rows)
    unknown_source=sum(bool(r['unavailable']) and not r['triggers'] for r in rows)
    feasible=sum(r['feasible'] for r in rows)
    n=len(rows)
    bound=min(1.,(fired+unknown_source)/n+math.sqrt(math.log(40)/(2*n)))
    endpoints=panel_intervals(matrix,cells) if fired else {}
    changed=endpoints.get('guard_vs_base_changed')
    all_cases=endpoints.get('guard_vs_base_all')
    positives=[r for r in rows if r['task']['id'] in positive]
    seats=Counter(r['task']['seat'] for r in positives)
    opps={r['task']['opponent'] for r in positives}
    gates={'world_coverage':bool(result_counts['scheduled_pairs'] and result_counts['complete_terminal_pairs']/result_counts['scheduled_pairs']>=gate['terminal_completion_floor']),
           'public_coverage':(feasible-unknown_root)/max(1,feasible)>=gate['coverage_floor'],
           'source_repetition':len(positives)>=gate['minimum_robust_positive_sources'] and len(opps)>=gate['minimum_opponents']
                               and min(seats[0],seats[1])>=gate['minimum_per_seat'],
           'changed_gain':bool(changed and changed['point']>=gate['changed_action_min'] and changed['censoring_inclusive_95'][0]>0),
           'all_opportunity_gain':bool(all_cases and all_cases['point']>=gate['all_candidate_opportunities_min']
                                       and all_cases['censoring_inclusive_95'][0]>0),
           'full_series_feasibility':bound>=gate['formal_bo3_gain_minimum']}
    result=STUDY/'FRESH_TERMINAL_RESULT.json'
    atomic_json(result,{'at':utcnow(),'protocol':phase['fresh_protocol'],'fresh_full_BO3':n,
          'opponent_seat_cells':sorted([o,s,v] for (o,s),v in occupancy.items()),'sources_fired':fired,'candidate_roots':len(report),
          'feasible_roots':feasible,'unavailable_roots':unknown_root,'unproved_nontrigger_sources':unknown_source,
          'world_counts':result_counts,'guard_vs_original_actual_changes':changed,'guard_vs_original_all_opportunities':all_cases,
          'point_BO3_exposure':fired/n,'upper_95_theoretical_full_BO3_gain':bound,'robust_positive_sources':len(positives),
          'case_details':report,'gates':gates,'admitted':all(gates.values())})
    phase['fresh_result']=ref(result)
    state['budget_used']['new_workspace_artifacts_gib']+=result.stat().st_size/GIB
    publish(state,phase,'independent_admitted' if all(gates.values()) else 'independent_not_admitted',
            'Preserve independent fresh outcome and eligibility evidence')
    print(phase['fresh_result'],{'sources':n,'fired':fired,'effects':[changed,all_cases],'gates':gates},flush=True)


if __name__=='__main__':
    mode=sys.argv[1]
    if mode=='worker':
        worker(Path(sys.argv[2]).resolve())
    elif mode=='start':
        with exclusive(LOCK):
            state=state_for_study()
            phase=state['forward_phases'][STAGE]
            if phase['status']=='trace_complete':
                freeze(state,phase)
            collect(state,phase)
            review(state,phase)
    else:
        raise ValueError(mode)
