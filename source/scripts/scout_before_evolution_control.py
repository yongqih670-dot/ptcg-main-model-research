"""Prespecify and run the independent native scout-before-evolution check."""
import argparse
from collections import Counter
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
from ptcg_lab.io import atomic_json,read_json,utcnow
from ptcg_lab.processes import KillOnCloseJob
from scripts.damage_counter_expansion import ledger
from scripts.hs4_action_loss_control import authorize
from scripts.hs4_register import ref,verify
from scripts.looking_prior_control import GIB,JOB_LOCK,LOCK,state_for_study
from scripts.main_action_control import STUDY,load_records,publish


def freeze(s,p):
    started=time.monotonic()
    if p['status']!='hypothesis_not_admitted':
        raise ValueError('Only the completed primary negative permits this one alternate')
    prior=read_json(verify(p['protocol']))
    old=STUDY/'SECONDARY_SEQUENCE_DISCOVERY.json'
    discovery=read_json(old)
    fixture=STUDY/'SCOUT_EVOLVE_HISTORICAL_FIXTURES.json'
    fixtures=read_json(fixture)['cases']
    if discovery['distinct_bo3'].get('draw_before_evolving_source',0)<60 or len(fixtures)!=2 or any(
        r['proof']['classification']!='additional_card_and_same_evolution' for r in fixtures):
        raise ValueError('The alternate lacks source exposure or native proof')
    cfg=read_json(verify(prior['calibration_protocol']))
    panel=read_json(verify(cfg['official_formal_binding']))['opponents']
    cases=[(o,s,n) for o in panel for s in (0,1) for n in range(6)]
    random.Random(202612050917).shuffle(cases)
    tasks=[{'id':i,'opponent':o,'seat':seat,'replicate':n,'mode':'off',
            'matched_slot':871000+i,'policy_seed':202612055100+2*i} for i,(o,seat,n) in enumerate(cases)]
    excluded=set(prior['excluded_trace_sha256'])|{r['source_trace_sha256'] for r in load_records(p,'source')}
    limit=7200
    budget=authorize(s,2,limit+1800)
    file=STUDY/'SCOUT_EVOLVE_MECHANICS_BINDING.json'
    assert not file.exists()
    atomic_json(file,{'at':utcnow(),'parent_negative':p['development'],'discovery':ref(old),'native_fixtures':ref(fixture),
        'calibration_protocol':prior['calibration_protocol'],'runtime':[*prior['runtime'],
            *(ref(ROOT/n) for n in ('scripts/main_sequence_discovery.py','scripts/scout_before_evolution_worker.py',
                                    'scripts/scout_before_evolution_control.py'))],
        'tasks':tasks,'excluded_trace_sha256':sorted(excluded),'worlds_per_checked_root':2,'limit_seconds':limit,
        'world_budget_and_stop':'Generate 96 fresh complete BO3 balanced across the original panel and both seats. Sample at most one public eligible root per source by the exogenous task seed. Use two shared native worlds to check the exact additional-card and same intended evolution path. No sample addition based on the sign of terminal or strength results.',
        'only_change':'When frozen DH1-off would evolve a Drakloak into Dragapult ex and the same Drakloak can legally use Recon Directive with at least 3 cards in deck, invoke only that ability first. Let the unchanged actor pick the card, then execute the originally selected legal evolution of that same source before handing back control. Fallback to the baseline whenever the committed evolution ceases to be legal.',
        'engineering_evidence':'Native scope before the next ordinary decision. Additional in-hand card, same physical source and same evolution card must be independently reproducible. Short rollout, no terminal or strength credit.',
        'success_for_opening_terminal_development':'Repeatable native resolution in both worlds on at least 12 sources, four opponents and four per physical seat, and at least 75% of triggered representative sources reconstructed. Thereafter use a new source set and original DH6/DH7 training gates for long-horizon evidence. The full game strengths threshold is unchanged.',
        'budget':budget})
    p['sequence_mechanics_binding']=ref(file)
    s['budget_used']['new_workspace_artifacts_gib']+=sum(x.stat().st_size for x in (old,fixture,file))/GIB
    s['budget_used']['cpu_job_wall_hours']+=(time.monotonic()-started+discovery['elapsed_seconds'])/3600
    publish(s,p,'sequence_ready','Collect the frozen independent scout-before-evolution mechanics cohort')
    print(p['sequence_mechanics_binding'],flush=True)


def run(s,p):
    started=time.monotonic()
    if p['status']!='sequence_ready':
        raise ValueError('No registered native scout mechanics run')
    binding=p['sequence_mechanics_binding']
    protocol=read_json(verify(binding))
    for record in protocol['runtime']:
        verify(record)
    tasks=protocol['tasks']
    limit=protocol['limit_seconds']
    budget=authorize(s,1,limit)
    free=psutil.virtual_memory().available/GIB
    if free<9:
        raise OSError('Local memory below the recorded worker floor')
    n=6 if free>=13 else 4
    rid=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'_dh7-recon-mechanics_'+uuid4().hex[:6]
    root=ROOT/'runs'/rid;root.mkdir()
    deadline=time.time()+limit
    owner={'run_id':rid,'pid':os.getpid(),'created':psutil.Process().create_time(),'compute_kind':'cpu',
           'job_kind':'DH7_recon_evolution_mechanics','limit_seconds':limit,'workers':n}
    with JOB_LOCK.open('x',encoding='utf-8') as f:
        json.dump(owner,f)
    attempt={'mode':'scout_evolve_mechanics','run_id':rid}
    p['runs'].append(attempt)
    atomic_json(root/'REGISTRATION.json',{'at':utcnow(),'identity':owner,'binding':binding,'hard_deadline':deadline,'budget':budget})
    used=s['budget_used']
    used['executed_research_experiments']+=1;s['research_stage']['regular_raw_runs']+=1
    s.update(active_job=owner,active_run_id=rid)
    publish(s,p,'sequence_active','Monitor the one registered native mechanics job')
    print(owner,flush=True)
    guard=KillOnCloseJob()
    jobs=[]
    failure=None
    try:
        env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1','CUDA_VISIBLE_DEVICES':'','OMP_NUM_THREADS':'1',
             'MKL_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1'}
        for i in range(n):
            lane=root/f'lane-{i:02d}';lane.mkdir()
            params=lane/'PARAMETERS.json'
            atomic_json(params,{'protocol':binding,'tasks':tasks[i::n],'excluded':protocol['excluded_trace_sha256'],'deadline':deadline})
            with (lane/'stdout.log').open('xb') as stdout,(lane/'stderr.log').open('xb') as stderr:
                child=subprocess.Popen([sys.executable,'-B',str(ROOT/'scripts/scout_before_evolution_worker.py'),str(params)],
                                       cwd=ROOT,env=env,stdout=stdout,stderr=stderr)
                jobs.append((child,lane))
                try:
                    guard.assign(child.pid)
                except BaseException:
                    child.terminate()
                    child.wait(timeout=20)
                    raise
            atomic_json(lane/'PROCESS.json',{'pid':child.pid,'created':psutil.Process(child.pid).create_time()})
        while any(child.poll() is None for child,_ in jobs):
            if time.time()>=deadline:
                raise TimeoutError('The scout-before-evolution job reached its hard deadline')
            if any(child.poll() not in (0,None) for child,_ in jobs):
                raise RuntimeError('At least one bounded mechanics lane failed')
            time.sleep(2)
        receipts=[];rows=[]
        seen=set(protocol['excluded_trace_sha256'])
        for i,(child,lane) in enumerate(jobs):
            if child.returncode:
                raise RuntimeError(f'{lane.name} exited {child.returncode}')
            receipt=read_json(lane/'RESULT.json')
            batch=ledger(receipt['journal'])
            if [r['task'] for r in batch]!=tasks[i::n]:
                raise ValueError('A native worker changed the fixed source roster')
            for row in batch:
                verify(row['source'])
                trace=row['source_trace_sha256']
                if trace in seen:
                    raise ValueError('A source repeats a prior complete BO3')
                seen.add(trace)
            rows.extend(batch)
            receipts.append(receipt['journal'])
        tested=[r for r in rows if r['qualifying_roots']]
        labels=Counter(r['native_mechanics']['classification'] for r in tested)
        positive=[r['task'] for r in tested if r['native_mechanics']['classification']=='additional_card_and_same_evolution']
        available=sum(v for k,v in labels.items() if k!='unavailable')
        pass_=len(positive)>=12 and len({r['opponent'] for r in positive})>=4 and all(
            sum(r['seat']==seat for r in positive)>=4 for seat in (0,1)) and available/len(tested)>=.75
        artifact=STUDY/'SCOUT_EVOLVE_MECHANICS_RESULT.json'
        atomic_json(artifact,{'at':utcnow(),'binding':binding,'source_journals':receipts,
            'fresh_BO3':len(rows),'triggered_BO3':len(tested),'triggered_roots':sum(r['qualifying_roots'] for r in tested),
            'labels':dict(labels),'support_by_seat':dict(Counter(r['seat'] for r in positive)),
            'support_by_opponent':dict(Counter(r['opponent'] for r in positive)),
            'terminal_label_development_admitted':pass_,'terminal_credit':0,'training_steps':0,'formal_BO3':0})
        p['sequence_mechanics_result']=attempt['result']=ref(artifact)
        p['sequence_terminal_label_admitted']=pass_
        print(p['sequence_mechanics_result'],len(tested),labels,pass_,flush=True)
    except Exception as exc:
        failure=str(exc)
    finally:
        guard.close()
        for child,_ in jobs:
            if child.poll() is None:
                child.wait(timeout=20)
        elapsed=time.monotonic()-started
        receipt=root/'attempts.json'
        atomic_json(receipt,[{'status':'failed' if failure else 'complete','failure':failure,'counted_execution_seconds':elapsed}])
        attempt['attempt']=ref(receipt)
        used['cpu_job_wall_hours']+=elapsed/3600
        used['new_workspace_artifacts_gib']+=(sum(a.stat().st_size for a in root.rglob('*') if a.is_file())
            +(verify(attempt['result']).stat().st_size if 'result' in attempt else 0))/GIB
        if read_json(JOB_LOCK)!=owner:
            raise ValueError('Native scout-evolution job identity differs')
        s.update(active_job=None,active_run_id=None,last_run_id=rid)
        publish(s,p,'sequence_failed' if failure else 'sequence_mechanics_complete',
                'Use only independently validated scout-before-evolution mechanics to open long-horizon labels')
        JOB_LOCK.unlink()
    if failure:
        raise RuntimeError(failure)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=('freeze','run'))
    a=parser.parse_args()
    with exclusive(LOCK):
        state=state_for_study()
        phase=state['forward_phases']['DH7']
        freeze(state,phase) if a.mode=='freeze' else run(state,phase)
