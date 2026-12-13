"""Reconcile the interrupted precision job and reuse its complete native banks."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import time
from unittest.mock import patch
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

import psutil

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json, read_json, utcnow
from ptcg_lab.processes import KillOnCloseJob
from scripts.hs4_action_loss_control import authorize
from scripts.hs4_register import AUTONOMY, ref, verify
from scripts.looking_prior_control import GIB, JOB_LOCK, LOCK, state_for_study
from scripts.target_selection_audit import CONTEXTS, STUDY
from scripts.target_selection_control import publish


def read_ledger(path):
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()]


def alive_for(receipt):
    try:
        return abs(psutil.Process(receipt['pid']).create_time()-receipt['created'])<.01
    except psutil.NoSuchProcess:
        return False


def reconcile(state,phase):
    if phase['status']!='precision_active' or not state['active_job']:
        raise ValueError('No interrupted precision job identified')
    job=state['active_job']; original=phase['runs'][-1]
    folder=ROOT/'runs'/job['run_id']
    registration=read_json(folder/'REGISTRATION.json')
    if registration['identity']!=job or read_json(JOB_LOCK)!=job or original['run_id']!=job['run_id']:
        raise ValueError('Original registration, state and lease disagree')
    if (alive_for(job) or any(alive_for(read_json(p)) for p in folder.glob('lane-*/PROCESS.json'))
            or any(any(str(folder).casefold() in arg.casefold() for arg in p.info['cmdline'] or [])
                   for p in psutil.process_iter(['cmdline']))):
        raise ValueError('The original supervisor or a descendant is still running')
    plan=read_json(verify(phase['protocol']))
    cases=plan['cases']
    all_rows={}; missing=[]; archives=[]
    for index,lane in enumerate(sorted(folder.glob('lane-*'))):
        params=read_json(lane/'PARAMETERS.json')
        expected=cases[index::job['workers']]
        if params['cases']!=expected or params['protocol']!=phase['protocol']:
            raise ValueError('Interrupted worker has the wrong immutable case roster')
        paths={key:lane/file for key,file in (('scores','PRECISION.jsonl'),('checkpoints','CHECKPOINTS.jsonl'))}
        bundle={key:ref(p) for key,p in paths.items()}
        journals=read_ledger(paths['scores'])
        if [r['case'] for r in journals]!=expected[:len(journals)]:
            raise ValueError('Interrupted lane journal is not a complete original-case prefix')
        if (lane/'RESULT.json').exists():
            receipt=read_json(lane/'RESULT.json')
            if receipt['journal']!=bundle['scores'] or receipt['slots']!=[r['case']['slot'] for r in journals]:
                raise ValueError('Original completed lane differs from its own receipt')
        checkpoints=read_ledger(paths['checkpoints'])
        for row in journals:
            all_rows[row['case']['slot']]=row
        for case in expected[len(journals):]:
            records=[r for r in checkpoints if r['slot']==case['slot'] and r['event']=='independent_bank_complete']
            slots=[(r['data']['batch'],r['data']['role']) for r in records]
            if (len(set(slots))!=len(slots)
                    or any(r['source']!=case['source'] or len(r['data']['pairs'])!=32 for r in records)):
                raise ValueError('Partial bank does not match its complete original source and role')
            missing.append({'case':case,'checkpoints':bundle['checkpoints'],'archived_banks':slots})
        archives.append(bundle)
    if len(all_rows)+len(missing)!=12 or not missing:
        raise ValueError('Recovery should retain the bound set of twelve original cases')
    last=max(p.stat().st_mtime for p in folder.rglob('*') if p.is_file())
    now=time.time()
    billed=max(0.,min(now,registration['deadline_unix']+20)-job['created'])
    recovery=STUDY/'PRECISION_RECOVERY_BINDING.json'
    allowance=authorize(state,2,7200+300)
    atomic_json(recovery,{'at':utcnow(),'interrupted_job':job,'registration':ref(folder/'REGISTRATION.json'),
        'original_protocol':phase['protocol'],'original_artifacts':archives,'completed_slots':sorted(all_rows),
        'remaining_cases':missing,'last_original_write_unix':last,'process_absent_observed_unix':now,
        'wall_time_charge_seconds_upper_bound':billed,'normal_exit_not_observed':True,
        'runtime':ref(Path(__file__).resolve()),'limit_seconds':7200,'budget':allowance})
    original['interruption']=ref(recovery)
    state['budget_used']['cpu_job_wall_hours']+=billed/3600
    state['budget_used']['new_workspace_artifacts_gib']+=(sum(p.stat().st_size for p in folder.rglob('*') if p.is_file())
                                                        +recovery.stat().st_size)/GIB
    state.update(active_job=None,active_run_id=None,last_run_id=job['run_id'])
    phase['precision_recovery']=ref(recovery)
    publish(state,phase,'precision_recovery_ready','Resume only the missing banks on the original archived cases')
    JOB_LOCK.unlink()
    print({'recovery':phase['precision_recovery'],'original_complete_cases':len(all_rows),
           'preserved_banks_in_unfinished_cases':sum(len(r['archived_banks']) for r in missing)},flush=True)


def worker(path):
    from scripts import target_selection_precision as precision

    params=read_json(path)
    recovery=read_json(verify(params['recovery']))
    verify(recovery['runtime'])
    original=precision.full_grid
    reused=[]; new=[]
    archived={}
    for entry in params['sources']:
        bound=entry['case']
        checkpoints=read_ledger(verify(entry['checkpoints']))
        for record in checkpoints:
            if record['slot']!=bound['slot'] or record['event']!='independent_bank_complete':
                continue
            rows=record['data']['pairs']
            key=tuple(row['seed'] for row in rows)
            if key in archived:
                raise ValueError('Duplicate archived bank')
            archived[key]=rows

    def recover_grid(engine,origin,token,proposal,worlds,hand,actions,player,task,binding,prefix,rule,check):
        key=tuple(worlds[1])
        if key in archived:
            reused.append(key)
            for world in worlds[0]:
                precision.material_check(world,proposal,hand)
            return archived[key]
        new.append(key)
        return original(engine,origin,token,proposal,worlds,hand,actions,player,task,binding,prefix,rule,check)

    with patch.object(precision,'full_grid',recover_grid):
        precision.worker(path)
    if set(reused)!=set(archived):
        raise ValueError('Some preserved bank was unexpectedly ignored')
    atomic_json(path.parent/'RECOVERY_RESULT.json',{'original_reused_32_world_banks':len(reused),
        'new_32_world_banks':len(new),'receipt':ref(path.parent/'RESULT.json')})


def summarize(rows):
    summary={}
    for ctx,name in CONTEXTS.items():
        cases=[row for row in rows if row['case']['context']==ctx]
        scored=[row for row in cases if 'initial_64' in row]
        archived=[value['match'] for row in scored for value in row['historical_16_reproduction'].values()]
        summary[name]={'cases':len(cases),'scored':len(scored),'historical_16_exact':archived,
            'initial_64':dict(Counter(r['label_64'] for r in scored)),
            'final':dict(Counter(r['final_label'] for r in scored)),
            'expansions':sum(r['expanded'] for r in scored),
            'equal_batch_labels':sum(len(set(r['initial_batch_labels']))==1 for r in scored),
            'same_direction_non_uncertain_batches':sum(r['initial_batch_labels'] in (['positive','positive'],['negative','negative']) for r in scored),
            'worlds':sum(x['n'] for r in scored for x in r['final'].values()),
            'median_case_seconds':statistics.median(r['elapsed_seconds'] for r in cases)}
    return summary


def run(state,phase):
    started=time.monotonic()
    binding=phase['precision_recovery']
    plan=read_json(verify(binding))
    limit=plan['limit_seconds']
    policy=read_json(AUTONOMY/'policy.json')
    used=state['budget_used']; cap=policy['budget']
    if (phase['status']!='precision_recovery_ready'
            or used['cpu_job_wall_hours']+limit/3600>cap['cpu_job_wall_hours_max']-cap['cpu_job_wall_hours_reserved_final']
            or used['executed_research_experiments']+1>cap['executed_research_experiments_max']-policy['stopping']['new_raw_research_runs_reserved_final']
            or psutil.disk_usage(ROOT).free/GIB<cap['disk_free_gib_min']+2):
        raise ValueError('Recovery job is outside its authorized state or reserve')
    name=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'_dh6-precision-resume_'+uuid4().hex[:6]
    out=ROOT/'runs'/name
    out.mkdir()
    job={'run_id':name,'pid':os.getpid(),'created':psutil.Process().create_time(),'compute_kind':'cpu','job_kind':'DH6_precision_recovery',
         'limit_seconds':limit,'workers':len(plan['remaining_cases'])}
    deadline=time.time()+limit
    with JOB_LOCK.open('x',encoding='utf-8') as f:json.dump(job,f)
    attempt={'run_id':name}
    phase['runs'].append(attempt)
    atomic_json(out/'REGISTRATION.json',{'at':utcnow(),'identity':job,'recovery':binding,'deadline_unix':deadline})
    used['executed_research_experiments']+=1
    state['research_stage']['regular_raw_runs']+=1
    state.update(active_job=job,active_run_id=name)
    publish(state,phase,'precision_recovery_active','Monitor only the missing native score banks')
    print(job,flush=True)
    guard=KillOnCloseJob()
    jobs=[]
    failure=None
    try:
        env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1','CUDA_VISIBLE_DEVICES':'','OMP_NUM_THREADS':'1',
             'MKL_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1'}
        for i,source in enumerate(plan['remaining_cases']):
            lane=out/f'lane-{i:02d}';lane.mkdir()
            params=lane/'PARAMETERS.json'
            atomic_json(params,{'protocol':plan['original_protocol'],'deadline_unix':deadline,'cases':[source['case']],
                                'sources':[source],'recovery':binding})
            with (lane/'stdout.log').open('xb') as so,(lane/'stderr.log').open('xb') as se:
                proc=subprocess.Popen([sys.executable,'-B',str(Path(__file__).resolve()),'worker',str(params)],
                                      cwd=ROOT,env=env,stdout=so,stderr=se)
                jobs.append((proc,lane))
                try:guard.assign(proc.pid)
                except BaseException:proc.terminate();proc.wait(timeout=20);raise
            atomic_json(lane/'PROCESS.json',{'pid':proc.pid,'created':psutil.Process(proc.pid).create_time()})
        while any(p.poll() is None for p,_ in jobs):
            if time.time()>=deadline:raise TimeoutError('Recovery reached its hard wall time')
            if any(p.poll() not in (0,None) for p,_ in jobs):raise RuntimeError('One recovery process failed')
            time.sleep(2)
        rows=[]; journals=[]; receipts=[]
        for original in plan['original_artifacts']:
            rows.extend(read_ledger(verify(original['scores'])))
            journals.append(original['scores'])
        for proc,lane in jobs:
            if proc.returncode!=0:raise RuntimeError(f'{lane.name} exited {proc.returncode}')
            res=read_json(lane/'RECOVERY_RESULT.json')
            item=read_json(verify(res['receipt']))['journal']
            rows.extend(read_ledger(verify(item)))
            journals.append(item)
            receipts.append(ref(lane/'RECOVERY_RESULT.json'))
        rows.sort(key=lambda r:r['case']['slot'])
        if [r['case'] for r in rows]!=read_json(verify(plan['original_protocol']))['cases']:
            raise ValueError('Recovered results do not match the frozen precision roster')
        final=STUDY/'LABEL_PRECISION_RESULT.json'
        atomic_json(final,{'at':utcnow(),'protocol':plan['original_protocol'],'journals':journals,
            'summary':summarize(rows),'recovery_binding':binding,'recovery_receipts':receipts,
            'old_cases_only':True,'fresh_BO3':0,'training_steps':0,'formal_BO3':0})
        phase['precision_review']=attempt['result']=ref(final)
    except Exception as exc:failure=str(exc)
    finally:
        guard.close()
        for proc,_ in jobs:
            if proc.poll() is None:proc.wait(timeout=20)
        elapsed=time.monotonic()-started
        receipt=out/'attempts.json'
        atomic_json(receipt,[{'status':'failed' if failure else 'complete','counted_execution_seconds':elapsed,'failure':failure}])
        attempt['attempt']=ref(receipt)
        used['cpu_job_wall_hours']+=elapsed/3600
        used['new_workspace_artifacts_gib']+=(sum(p.stat().st_size for p in out.rglob('*') if p.is_file())
            +(verify(attempt['result']).stat().st_size if 'result' in attempt else 0))/GIB
        if read_json(JOB_LOCK)!=job:raise ValueError('Recovery lease ownership differs')
        state.update(active_job=None,active_run_id=None,last_run_id=name)
        publish(state,phase,'precision_recovery_failed' if failure else 'precision_complete',
                'Verify the completed precision report and freeze fresh independent sources')
        JOB_LOCK.unlink()
    if failure:raise RuntimeError(failure)
    print(attempt,flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=('reconcile','run','worker'))
    parser.add_argument('path',nargs='?',type=Path)
    args=parser.parse_args()
    if args.mode=='worker':
        worker(args.path.resolve())
    else:
        with exclusive(LOCK):
            if args.mode=='reconcile':
                state=read_json(AUTONOMY/'state.json')
                if state['controller_thread_id']!=read_json(STUDY/'PREREGISTRATION.json')['controller']:
                    raise ValueError('Only the registered project controller may recover the job')
                reconcile(state,state['forward_phases']['DH6'])
            else:
                state=state_for_study()
                run(state,state['forward_phases']['DH6'])
