"""Run the fixed two-batch independent split-KO development expansion."""
import argparse
from collections import Counter, defaultdict
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import time
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

import psutil

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json, read_json, utcnow
from ptcg_lab.processes import KillOnCloseJob
from scripts.hs4_action_loss_control import authorize
from scripts.hs4_register import ref, verify
from scripts.looking_prior_control import GIB, JOB_LOCK, LOCK, state_for_study
from scripts.target_selection_audit import STUDY
from scripts.target_selection_control import publish


def ledger(reference):
    return [json.loads(line) for line in verify(reference).read_text(encoding='utf-8').splitlines()]


def direction(row):
    if not row['eligible_effects']:
        return 'no_effect'
    w=row['paired_effect'].get('pairs') or []
    values=[item['split']['prizes_taken']-item['base']['prizes_taken'] for item in w if 'base' in item and all(
        arm['pending_boundary']!='step_cap'
        and (not arm['knocked_out_targets'] or arm['prizes_taken']>0 or arm['terminal']>=0)
        for arm in (item['split'],item['base']))]
    if len(values)!=2:
        return 'unavailable'
    if min(values)>0:
        return 'positive'
    if max(values)<0:
        return 'negative'
    return 'tied' if not any(values) else 'mixed'


def freeze(state,phase):
    if phase['status']!='split_mechanics_complete':
        raise ValueError('Only the completed new-source mechanics screen can justify expansion')
    begin=time.monotonic()
    initial=read_json(verify(phase['mechanics_review']))
    if initial['source_BO3']!=64 or initial['prize_difference_categories'].get('positive',0)<2:
        raise ValueError('The observed event frequency cannot justify the declared source expansion')
    parent=read_json(verify(initial['binding']))
    intake=read_json(verify(phase['intake_binding']))
    survey=read_json(verify(phase['intake_review']))
    exclusions=set(intake['schedule_exclusions'])|{r['source_trace_sha256'] for r in survey['root_sampling']}
    opponents=tuple(dict.fromkeys(t['opponent'] for t in intake['tasks']))
    tasks=[]
    for block in range(2):
        cells=[(o,s,n) for o in opponents for s in (0,1) for n in range(block*12,(block+1)*12)]
        random.Random(202612040813+block).shuffle(cells)
        for o,s,n in cells:
            i=len(tasks)
            tasks.append({'id':i,'opponent':o,'seat':s,'replicate':n,'matched_slot':860000+i,'mode':'off',
                          'policy_seed':202612047200+2*i})
    assert len(tasks)==384
    limit=14400
    budget=authorize(state,4,2*limit+3600)
    cfg=STUDY/'SPLIT_KO_EXPANSION_BINDING.json'
    runtime=[*parent['runtime'],ref(Path(__file__).resolve()),ref(ROOT/'scripts/damage_counter_expansion_worker.py')]
    atomic_json(cfg,{'at':utcnow(),'mechanical_pilot':phase['mechanics_review'],'post_pilot_prior_exclusion':sorted(exclusions),
        'calibration_protocol':parent['calibration_protocol'],'runtime':runtime,'tasks':tasks,'sources_per_batch':192,
        'wall_seconds_per_batch':limit,'worlds_per_mechanical_pair':2,'max_owned_workers':6,'budget':budget,
        'sample_size_reason':'Two positive mechanical sources in 64 suggest 12 positives in 384 at the point estimate. This is an exposure floor, not a strength or training admission. Fix both batches now, with each cell 12 per batch. No outcome-based addition.',
        'entry_for_terminal_labels':'Screen purely from visible root, paired native short-window only. Every selected source remains available for training development including negative and tied; no selective discard. Full-terminal labeling remains prospective and will use new random streams after candidate and training schedule freeze.',
        'weak_coverage':'If observed mechanical support cannot justify training, report limits and compare independently preregistered alternate public mechanisms only where evidence warrants. This expansion cannot make one case repeated by increasing world count.'})
    phase['expansion_binding']=ref(cfg)
    phase['expansion_cursor']=0
    state['budget_used']['cpu_job_wall_hours']+=(time.monotonic()-begin)/3600
    state['budget_used']['new_workspace_artifacts_gib']+=cfg.stat().st_size/GIB
    publish(state,phase,'expansion_ready','Generate the sealed two-batch split-KO development roster')
    print(phase['expansion_binding'],flush=True)


def collected(phase):
    results=[]
    for r in phase['runs']:
        if r.get('mode')!='expansion' or 'result' not in r:
            continue
        data=read_json(verify(r['result']))
        results.extend(x for item in data['journals'] for x in ledger(item))
    return sorted(results,key=lambda r:r['task']['id'])


def run_chunk(state,phase):
    started=time.monotonic()
    if phase['status'] not in ('expansion_ready','expansion_partial'):
        raise ValueError('Outside the sealed expansion cursor')
    plan=read_json(verify(phase['expansion_binding']))
    for x in plan['runtime']:
        verify(x)
    limit=plan['wall_seconds_per_batch']
    before=phase['expansion_cursor']
    tasks=plan['tasks'][before:before+plan['sources_per_batch']]
    records=collected(phase)
    if len(records)!=before:
        raise ValueError('Completed source count does not match the saved phase cursor')
    excluded=set(plan['post_pilot_prior_exclusion'])|{r['source_trace_sha256'] for r in records}
    free=psutil.virtual_memory().available/GIB
    if free<9:
        raise OSError('Local free memory is below the bounded worker plan')
    lanes=plan['max_owned_workers'] if free>=13 else 4
    name=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'_dh6-split-expand_'+uuid4().hex[:6]
    out=ROOT/'runs'/name
    out.mkdir()
    identity={'run_id':name,'pid':os.getpid(),'created':psutil.Process().create_time(),'compute_kind':'cpu',
              'job_kind':'DH6_split_expansion','limit_seconds':limit,'workers':lanes}
    deadline=time.time()+limit
    cap=authorize(state,1,limit)
    with JOB_LOCK.open('x',encoding='utf-8') as f:
        json.dump(identity,f)
    atomic_json(out/'REGISTRATION.json',{'at':utcnow(),'identity':identity,'binding':phase['expansion_binding'],
        'cursor_start':before,'cursor_end':before+len(tasks),'deadline':deadline,'authorized_protection':cap})
    row={'mode':'expansion','run_id':name,'start':before,'end':before+len(tasks)}
    phase['runs'].append(row)
    used=state['budget_used']
    used['executed_research_experiments']+=1
    state['research_stage']['regular_raw_runs']+=1
    state.update(active_job=identity,active_run_id=name)
    publish(state,phase,'expansion_active','Monitor the one sealed development-source batch')
    print(json.dumps(identity),flush=True)
    jobs=[]; failure=None
    guard=KillOnCloseJob()
    try:
        env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1','CUDA_VISIBLE_DEVICES':'',
             'OMP_NUM_THREADS':'1','MKL_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1'}
        for i in range(lanes):
            lane=out/f'lane-{i:02d}'
            lane.mkdir()
            p=lane/'PARAMETERS.json'
            atomic_json(p,{'binding':phase['expansion_binding'],'deadline':deadline,
                           'tasks':tasks[i::lanes],'excluded':sorted(excluded)})
            with (lane/'stdout.log').open('xb') as stdout,(lane/'stderr.log').open('xb') as stderr:
                proc=subprocess.Popen([sys.executable,'-B',str(ROOT/'scripts/damage_counter_expansion_worker.py'),str(p)],
                                      cwd=ROOT,env=env,stdout=stdout,stderr=stderr)
                jobs.append((proc,lane))
                try:guard.assign(proc.pid)
                except BaseException:proc.terminate();proc.wait(timeout=20);raise
            atomic_json(lane/'PROCESS.json',{'pid':proc.pid,'created':psutil.Process(proc.pid).create_time()})
        while any(proc.poll() is None for proc,_ in jobs):
            if time.time()>=deadline:raise TimeoutError('Owned expansion reached its fixed hard wall time')
            if any(proc.poll() not in (0,None) for proc,_ in jobs):raise RuntimeError('A split-KO expansion lane failed')
            time.sleep(2)
        journals=[]
        for i,(proc,lane) in enumerate(jobs):
            if proc.returncode:raise RuntimeError(f'{lane.name} exited {proc.returncode}')
            receipt=read_json(lane/'RESULT.json')
            batch=ledger(receipt['journal'])
            if [r['task'] for r in batch]!=tasks[i::lanes]:raise ValueError('Worker changed a frozen source slot')
            for r in batch:
                verify(r['source'])
                trace=r['source_trace_sha256']
                if trace in excluded:raise ValueError('Duplicate complete BO3 across native source lanes')
                excluded.add(trace)
            journals.append(receipt['journal'])
        result=out/'CHUNK_RESULT.json'
        atomic_json(result,{'at':utcnow(),'binding':phase['expansion_binding'],'accepted_sources':len(tasks),'journals':journals})
        row['result']=ref(result)
        phase['expansion_cursor']=before+len(tasks)
    except Exception as exc:failure=str(exc)
    finally:
        guard.close()
        for proc,_ in jobs:
            if proc.poll() is None:proc.wait(timeout=20)
        elapsed=time.monotonic()-started
        receipt=out/'attempts.json'
        atomic_json(receipt,[{'status':'failed' if failure else 'complete','counted_execution_seconds':elapsed,'failure':failure}])
        row['attempt']=ref(receipt)
        used['cpu_job_wall_hours']+=elapsed/3600
        used['new_workspace_artifacts_gib']+=sum(p.stat().st_size for p in out.rglob('*') if p.is_file())/GIB
        if read_json(JOB_LOCK)!=identity:raise ValueError('The expansion lease identity unexpectedly changed')
        state.update(active_job=None,active_run_id=None,last_run_id=name)
        status='expansion_failed' if failure else 'expansion_partial' if phase['expansion_cursor']<len(plan['tasks']) else 'expansion_sampled'
        publish(state,phase,status,'Continue only the originally committed development source slots')
        JOB_LOCK.unlink()
    if failure:raise RuntimeError(failure)
    print(row,flush=True)
    return status


def review(state,phase):
    if phase['status']!='expansion_sampled':raise ValueError('Both expansion batches must reach terminal state')
    plan=read_json(verify(phase['expansion_binding']))
    rows=collected(phase)
    if [r['task'] for r in rows]!=plan['tasks']:raise ValueError('The expansion did not fill the frozen balanced schedule')
    traces={r['source_trace_sha256'] for r in rows}
    if len(traces)!=len(rows) or traces.intersection(plan['post_pilot_prior_exclusion']):
        raise ValueError('Expansion sources are dependent')
    categories=defaultdict(list)
    for r in rows:
        verify(r['source'])
        categories[direction(r)].append(r)
    count={label:len(v) for label,v in categories.items()}
    controls={label:[{'task':r['task'],'source':r['source'],'source_trace_sha256':r['source_trace_sha256'],
                      'root':r['representative']} for r in group] for label,group in categories.items() if label!='no_effect'}
    gains=categories['positive']
    positive_strata=Counter((r['task']['opponent'],r['task']['seat']) for r in gains)
    dest=STUDY/'SPLIT_KO_EXPANSION_RESULT.json'
    atomic_json(dest,{'at':utcnow(),'binding':phase['expansion_binding'],'new_sources':len(rows),'immediate_prize_effects':count,
        'all_eligible_effects':sum(r['eligible_effects'] for r in rows),'technical_candidate_sources':controls,
        'positive_by_opponent_seat':[{'opponent':o,'seat':s,'n':n} for (o,s),n in sorted(positive_strata.items())],
        'terminal_labels':0,'training_runner_admitted_by_this_receipt':False})
    phase['expansion_review']=ref(dest)
    state['budget_used']['new_workspace_artifacts_gib']+=dest.stat().st_size/GIB
    publish(state,phase,'expansion_complete','Assess evidence and fix genuinely new terminal-label development partitions')
    print(phase['expansion_review'],count,flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=('freeze','run'))
    mode=parser.parse_args().mode
    if mode=='freeze':
        with exclusive(LOCK):
            s=state_for_study();freeze(s,s['forward_phases']['DH6'])
    else:
        while True:
            with exclusive(LOCK):
                s=state_for_study()
                h=s['forward_phases']['DH6']
                if h['status']=='expansion_sampled':
                    review(s,h)
                    break
                run_chunk(s,h)
