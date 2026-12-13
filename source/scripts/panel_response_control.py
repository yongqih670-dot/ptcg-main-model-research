"""Run DH3 with one finite, identity-bound local CPU worker at a time."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))

import psutil

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json,read_json,utcnow
from ptcg_lab.processes import KillOnCloseJob
from scripts.panel_response_setup import STUDY,publish
from scripts.hs4_register import AUTONOMY,ref,verify
from scripts.hs4_action_loss_control import authorize
from scripts.hs4_value_control import JOB_LOCK,LOCK,idle


def active_runtime():
    paths=('scripts/panel_response_worker.py','scripts/decision_opportunity_probe.py','scripts/decision_opportunity_scoring.py',
           'ptcg_lab/direct_hand_agent.py','ptcg_lab/isolated_policy.py','ptcg_lab/public_agent.py','ptcg_lab/hs4_replay_audit.py',
           'ptcg_lab/hs4_repaired_prior.py','ptcg_lab/hs4_response_policy.py','ptcg_lab/hs3_hand_reset.py','ptcg_lab/evaluate.py')
    return [ref(ROOT/p) for p in paths]


def run(mode):
    started=time.monotonic()
    with exclusive(LOCK):
        state=read_json(AUTONOMY/'state.json');idle(state);h=state['forward_phases']['DH3']
        if h['status'] not in (('development_ready','development_failed') if mode=='development' else ('blind_ready','blind_partial','blind_failed')):
            raise ValueError('The requested calibration partition is not admitted')
        contract=read_json(verify(h['protocol']))
        for row in contract['opponents']:
            for item in row['files']:verify(item)
        limit=7200 if mode=='development' else read_json(verify(h['blind_protocol']))['seconds_limit_per_chunk']
        budget=read_json(AUTONOMY/'policy.json')['budget']
        if shutil.disk_usage(ROOT).free<(budget['disk_free_gib_min']+2)*2**30:
            raise OSError('Cannot preserve protected disk capacity')
        authorize(state,1,limit)
        name=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'_dh3-'+mode+'_'+uuid4().hex[:6]
        out=ROOT/'runs'/name;out.mkdir(); deadline=time.time()+limit
        if mode=='development':
            source=h['roster'];expected=16;first=0
        else:
            plan=read_json(verify(h['blind_protocol'])); pinned=read_json(verify(plan['schedule']));first=h.get('blind_cursor',0)
            last=min(len(pinned['tasks']),first+plan['chunk_BO3']); expected=last-first
            if not expected:
                raise ValueError('The blind schedule cursor is exhausted')
            passed=[r for r in h['runs'] if r['mode']=='blind' and r.get('result')]
            checked=set(pinned['excluded_trace_sha256'])
            for row in passed:
                art=read_json(verify(row['result'])); checked.update(x['source_trace_sha256'] for x in map(json.loads, verify(art['journal']).read_text(encoding='utf-8').splitlines()))
            for row in (r for r in h['runs'] if r['mode']=='blind' and not r.get('result')):
                bad=ROOT/'runs'/row['run_id']/'CALIBRATION.jsonl'
                if bad.is_file():checked.update(x['source_trace_sha256'] for x in map(json.loads,bad.read_text(encoding='utf-8').splitlines()))
            staged=out/'SOURCE_SLICE.json'
            atomic_json(staged,{'parent':plan['schedule'],'tasks':pinned['tasks'][first:last],'excluded_trace_sha256':sorted(checked)})
            source=ref(staged)
        bind=out/'PARAMETERS.json'
        atomic_json(bind,{'mode':mode,'protocol':h['protocol'],'source_slice':source,'runtime':active_runtime(),'deadline_unix':deadline})
        if mode=='blind' and read_json(verify(h['blind_protocol']))['runtime']!=read_json(bind)['runtime']:
            raise ValueError('Blind runtime changed after independent sample freeze')
        job={'run_id':name,'pid':os.getpid(),'created':psutil.Process().create_time(),'compute_kind':'cpu',
             'job_kind':'DH3_'+mode,'limit_seconds':limit}
        with JOB_LOCK.open('x',encoding='utf-8') as file:json.dump(job,file)
        atomic_json(out/'REGISTRATION.json',{'at':utcnow(),'identity':job,'parameters':ref(bind)})
        row={'run_id':name,'mode':mode,'slot_start':first,'slot_end':first+expected};h['runs'].append(row)
        used=state['budget_used'];used['executed_research_experiments']+=1;state['research_stage']['regular_raw_runs']+=1
        state.update(active_job=job,active_run_id=name)
        publish(state,h,mode+'_active','Read only exact-source, coverage, and safety receipts during the registered run')
        print(json.dumps(job),flush=True)
        child=None;failure=None;guard=KillOnCloseJob()
        try:
            env={**os.environ,'CUDA_VISIBLE_DEVICES':'','OMP_NUM_THREADS':'1','MKL_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1','PYTHONDONTWRITEBYTECODE':'1'}
            with (out/'stdout.log').open('xb') as stdout,(out/'stderr.log').open('xb') as stderr:
                child=subprocess.Popen([sys.executable,'-B',str(ROOT/'scripts/panel_response_worker.py'),str(bind)],cwd=ROOT,env=env,stdout=stdout,stderr=stderr)
                try:guard.assign(child.pid)
                except BaseException:child.terminate();child.wait(timeout=20);raise
                atomic_json(out/'PROCESS.json',{'pid':child.pid,'created':psutil.Process(child.pid).create_time()})
                if child.wait(timeout=max(1,deadline-time.time())):raise RuntimeError(f'Calibration worker exited {child.returncode}')
            receipt=out/'CALIBRATION_RESULT.json';metrics=read_json(receipt);verify(metrics['journal'])
            if metrics['source_slice']!=source or metrics['accepted_complete_sources']!=expected:
                raise ValueError('The fixed source chunk was not fully covered')
            row['result']=ref(receipt)
            if mode=='blind':h['blind_cursor']=first+expected
        except Exception as exc:failure=str(exc)
        finally:
            guard.close()
            if child is not None and child.poll() is None:child.wait(timeout=20)
            elapsed=time.monotonic()-started
            attempt=out/'attempts.json';atomic_json(attempt,[{'attempt':1,'counted_execution_seconds':elapsed,'CPU_only':True,
                            'status':'failed' if failure else 'complete','failure':failure}]);row['attempt']=ref(attempt)
            used['cpu_job_wall_hours']+=elapsed/3600;used['new_workspace_artifacts_gib']+=sum(f.stat().st_size for f in out.rglob('*') if f.is_file())/2**30
            if read_json(JOB_LOCK)!=job:raise ValueError('The sole heavy job lock changed')
            status=mode+'_failed' if failure else mode+'_complete'
            if mode=='blind' and not failure and h['blind_cursor']<len(pinned['tasks']):status='blind_partial'
            state.update(active_job=None,active_run_id=None,last_run_id=name)
            publish(state,h,status,'Archive the completed results or continue the immutable blind schedule')
            JOB_LOCK.unlink()
        if failure:raise RuntimeError(failure)
        print(json.dumps(row),flush=True)
        return status


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__);cli.add_argument('mode',choices=('development','blind','blind-all'));args=cli.parse_args()
    if args.mode=='blind-all':
        while run('blind')=='blind_partial':pass
    else:run(args.mode)
