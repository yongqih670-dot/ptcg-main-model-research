"""Bounded local generation and admission for the direct-action study."""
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
from ptcg_lab.io import atomic_json,read_json,utcnow
from ptcg_lab.processes import KillOnCloseJob
from scripts.direct_hand_setup import GIB,MODES,STUDY
from scripts.hs4_register import AUTONOMY,ref,verify
from scripts.hs4_run_local import save
from scripts.hs4_value_control import JOB_LOCK,LOCK,idle


def load():
    s=read_json(AUTONOMY/'state.json'); idle(s)
    return s,s['forward_phases']['DH1']


def publish(state,phase,status,action):
    phase['status']=status
    state.update(current_phase='DH1_'+status.upper(),next_action=action)
    save(state)
    latest=read_json(AUTONOMY/'latest-continuation.json')
    latest.update(DH1=phase)
    atomic_json(AUTONOMY/'latest-continuation.json',latest)


def fixture_contract(phase):
    protocol=read_json(verify(phase['protocol']))
    schedule=read_json(verify(protocol['formal_schedule']))
    opponents=schedule['frozen_panel']
    sdk=Path(sys.prefix).resolve()/'Lib/site-packages/kaggle_environments/envs/cabt'
    sdk_files={name:ref(sdk/name) for name in ('cabt.py','cg/cg.dll','cg/game.py','cg/sim.py')}
    path=STUDY/'LOCAL_ENGINE_MANIFEST.json'
    atomic_json(path,{'at':utcnow(),'files':sdk_files,'platform':sys.platform})
    tasks=[]
    for seat in (0,1):
        for mode in MODES:
            op=next(x for x in opponents if x['opponent_id'] in ('PB1-heldout-lucario','shared-888f4a92d894')
                    and x['opponent_id']==('PB1-heldout-lucario' if seat==0 else 'shared-888f4a92d894'))
            tasks.append({'series_id':len(tasks),'seat':seat,'mode':mode,'opponent':op['policy'],'seed':2026112909+len(tasks)*2})
    runtime=[ref(ROOT/name) for name in ('scripts/direct_hand_fixture.py','ptcg_lab/direct_hand_features.py',
             'ptcg_lab/direct_hand_truth.py','ptcg_lab/pf1_policy.py','ptcg_lab/pf1_features.py','ptcg_lab/tr17_collector.py',
             'ptcg_lab/rl_engine_worker.py','ptcg_lab/isolated_policy.py','ptcg_lab/tr17_rl_core.py')]
    fixture=STUDY/f'CPU_FIXTURE_{sum(r["mode"]=="cpu-fixture" for r in phase["runs"]):02}.json'
    atomic_json(fixture,{'at':utcnow(),'tasks':tasks,'runtime':runtime,'local_engine_manifest':ref(path)})
    return ref(fixture)


def run_fixture():
    started=time.monotonic()
    with exclusive(LOCK):
        state,phase=load()
        if phase['status'] not in ('fixture_preparation','cpu_fixture_failed'):
            raise ValueError('Local native fixture is not pending')
        policy=read_json(AUTONOMY/'policy.json'); used=state['budget_used']; cap=policy['budget']; limit=1800
        if (used['cpu_job_wall_hours']+limit/3600>cap['cpu_job_wall_hours_max']-cap['cpu_job_wall_hours_reserved_final']
                or used['executed_research_experiments']+1+policy['stopping']['new_raw_research_runs_reserved_final']>cap['executed_research_experiments_max']
                or shutil.disk_usage(ROOT).free<(cap['disk_free_gib_min']+1)*GIB):
            raise ValueError('The fixture cannot fit the protected budget')
        fixture=fixture_contract(phase)
        rid=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'_dh1-cpu-fixture_'+uuid4().hex[:6]
        out=ROOT/'runs'/rid; out.mkdir()
        params=out/'PARAMETERS.json'; deadline=time.time()+limit
        atomic_json(params,{'protocol':phase['protocol'],'fixture_schedule':fixture,'deadline_unix':deadline})
        who={'pid':os.getpid(),'created':psutil.Process().create_time(),'run_id':rid,'compute_kind':'cpu',
             'job_kind':'DH1_cpu_fixture','limit_seconds':limit}
        with JOB_LOCK.open('x',encoding='utf-8') as f:json.dump(who,f)
        atomic_json(out/'REGISTRATION.json',{'at':utcnow(),'identity':who,'parameters':ref(params)})
        record={'run_id':rid,'mode':'cpu-fixture'}; phase['runs'].append(record)
        state.update(active_job=who,active_run_id=rid)
        used['executed_research_experiments']+=1; state['research_stage']['regular_raw_runs']+=1
        publish(state,phase,'cpu_fixture_active','Inspect real engine mode, seats, parity and head gradient')
        print(json.dumps(who),flush=True)
        guard=KillOnCloseJob(); child=None; failure=None
        try:
            with (out/'stdout.log').open('xb') as stdout,(out/'stderr.log').open('xb') as stderr:
                child=subprocess.Popen([sys.executable,'-B',str(ROOT/'scripts/direct_hand_fixture.py'),str(params)],cwd=ROOT,
                    env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1'},stdout=stdout,stderr=stderr)
                try:
                    guard.assign(child.pid)
                except BaseException:
                    child.terminate(); child.wait(timeout=20); raise
                atomic_json(out/'PROCESS.json',{'pid':child.pid,'created':psutil.Process(child.pid).create_time()})
                if child.wait(timeout=max(1,deadline-time.time())):
                    raise RuntimeError(f'Fixture exited {child.returncode}')
            receipt=ref(out/'ACCEPTANCE.json'); accepted=read_json(verify(receipt))
            if not accepted['accepted'] or len(accepted['native_BO3'])!=6:
                raise ValueError('Incomplete real native fixture')
            phase['cpu_acceptance']=receipt
            record['result']=receipt
        except Exception as exc:
            failure=str(exc)
        finally:
            guard.close()
            if child is not None and child.poll() is None:
                child.wait(timeout=20)
            elapsed=time.monotonic()-started
            attempts=out/'attempts.json'
            atomic_json(attempts,[{'attempt':1,'status':'failed' if failure else 'complete','counted_execution_seconds':elapsed,
                                  'error':failure,'GPU_seconds':0}])
            record['attempt']=ref(attempts)
            used['cpu_job_wall_hours']+=elapsed/3600
            used['new_workspace_artifacts_gib']+=sum(f.stat().st_size for f in out.rglob('*') if f.is_file())/GIB
            if read_json(JOB_LOCK)!=who:raise ValueError('Owned job lock changed')
            state.update(active_job=None,active_run_id=None,last_run_id=rid)
            publish(state,phase,'cpu_fixture_failed' if failure else 'cpu_fixture_accepted','Verify the outcome and prepare the in-situ GPU recovery cut')
            JOB_LOCK.unlink()
        if failure:
            raise RuntimeError(failure)
        print(json.dumps(record),flush=True)


if __name__=='__main__':
    run_fixture()
