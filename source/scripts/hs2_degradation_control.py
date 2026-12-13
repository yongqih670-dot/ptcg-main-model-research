"""Run the frozen HS2 continuation/leaf experiment one cohort at a time."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

import psutil

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
from ptcg_lab.processes import KillOnCloseJob
from scripts.hs2_degradation_setup import STUDY
from scripts.hs4_register import AUTONOMY,ref,verify
from scripts.hs4_run_local import save
from scripts.hs4_value_control import JOB_LOCK,LOCK,idle

GIB=2**30


def load():
    state=read_json(AUTONOMY/'state.json'); idle(state)
    return state,state['forward_phases']['HS4']['hs2_degradation']


def publish(state,phase,status,action):
    phase['status']=status
    state.update(current_phase='HS2_DEGRADATION_'+status.upper(),next_action=action)
    save(state)


def run(cohort):
    start=time.monotonic()
    with exclusive(LOCK):
        state,phase=load()
        if phase['status']!=('diagnosis_ready' if cohort=='S2' else 'S2_complete'):
            raise ValueError('The cohort is not the next authorized job')
        protocol=read_json(verify(phase['protocol']))
        for item in protocol['runtime']:
            verify(item)
        limit=protocol['limit_seconds_per_cohort']
        policy=read_json(AUTONOMY/'policy.json'); cap=policy['budget']; used=state['budget_used']
        if (used['executed_research_experiments']+1+policy['stopping']['new_raw_research_runs_reserved_final']>cap['executed_research_experiments_max']
                or used['cpu_job_wall_hours']+limit/3600>cap['cpu_job_wall_hours_max']-cap['cpu_job_wall_hours_reserved_final']
                or shutil.disk_usage(ROOT).free < (cap['disk_free_gib_min']+1)*GIB):
            raise ValueError('The registered workload exceeds protected project headroom')
        rid=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+f'_hs2-degradation-{cohort}_'+uuid4().hex[:6]
        directory=ROOT/'runs'/rid
        directory.mkdir()
        deadline=time.time()+limit
        parameters=directory/'PARAMETERS.json'
        atomic_json(parameters,{'cohort':cohort,'protocol':phase['protocol'],'deadline_unix':deadline})
        identity={'run_id':rid,'pid':os.getpid(),'created':psutil.Process().create_time(),
                  'compute_kind':'cpu','job_kind':'HS2_degradation_'+cohort,'limit_seconds':limit}
        with JOB_LOCK.open('x',encoding='utf-8') as file:
            json.dump(identity,file)
        atomic_json(directory/'REGISTRATION.json',{'at':utcnow(),'parameters':ref(parameters),'identity':identity})
        used['executed_research_experiments']+=1
        state['research_stage']['regular_raw_runs']+=1
        entry={'run_id':rid,'cohort':cohort}
        phase['runs'].append(entry)
        state.update(active_job=identity,active_run_id=rid)
        publish(state,phase,cohort+'_active','Observe the registered common-world branch workload')
        print(json.dumps(identity),flush=True)
        guard=KillOnCloseJob(); child=None; failure=None
        try:
            worker=ROOT/'scripts/hs2_degradation_worker.py'
            env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1','OMP_NUM_THREADS':'1','MKL_NUM_THREADS':'1','CUDA_VISIBLE_DEVICES':''}
            with (directory/'stdout.log').open('xb') as stdout,(directory/'stderr.log').open('xb') as stderr:
                child=subprocess.Popen([sys.executable,'-B',str(worker),str(parameters)],cwd=ROOT,env=env,stdout=stdout,stderr=stderr)
                try:
                    guard.assign(child.pid)
                except BaseException:
                    child.terminate(); child.wait(timeout=20); raise
                atomic_json(directory/'PROCESS.json',{'pid':child.pid,'created':psutil.Process(child.pid).create_time()})
                if child.wait(timeout=max(1,deadline-time.time())):
                    raise RuntimeError(f'Diagnosis worker exited {child.returncode}')
            path=directory/'METRICS.json'
            receipt=read_json(path)
            journal=directory/'DIAGNOSIS.jsonl'
            if (receipt['complete_BO3']!=protocol['cohorts'][cohort] or receipt['cohort']!=cohort
                    or not receipt['complete'] or sha256(journal)!=receipt['journal_sha256']):
                raise ValueError('Frozen cohort identity or output journal differs')
            entry['metrics']=ref(path)
            entry['journal']=ref(journal)
        except Exception as exc:
            failure=str(exc)
        finally:
            guard.close()
            if child is not None and child.poll() is None:
                child.wait(timeout=20)
            elapsed=time.monotonic()-start
            attempt=directory/'attempts.json'
            atomic_json(attempt,[{'attempt':1,'status':'failed' if failure else 'complete','error':failure,
                 'counted_execution_seconds':elapsed,'GPU_seconds':0,'exit_code':child.returncode if child else None}])
            entry['attempt']=ref(attempt)
            used['cpu_job_wall_hours']+=elapsed/3600
            used['new_workspace_artifacts_gib']+=sum(f.stat().st_size for f in directory.iterdir() if f.is_file())/GIB
            if read_json(JOB_LOCK)!=identity:
                raise ValueError('Registered controller ownership changed')
            state.update(active_job=None,active_run_id=None,last_run_id=rid)
            publish(state,phase,cohort+('_failed' if failure else '_complete'),'Read the bound cohort receipts')
            JOB_LOCK.unlink()
        if failure:
            raise RuntimeError(failure)
        print(json.dumps(entry),flush=True)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('cohort',choices=('S2','A'))
    run(cli.parse_args().cohort)
