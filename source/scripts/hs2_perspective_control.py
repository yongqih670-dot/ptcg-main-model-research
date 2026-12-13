"""Run the two bounded HS2 perspective jobs under the existing project lock."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

import psutil

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json, read_json, read_series, utcnow
from ptcg_lab.processes import KillOnCloseJob
from scripts.hs2_perspective_setup import STUDY
from scripts.hs4_register import AUTONOMY, ref, verify
from scripts.hs4_run_local import save
from scripts.hs4_value_control import JOB_LOCK, LOCK, idle

AUDIT = ROOT/'scripts/hs2_perspective_audit.py'
GIB = 2**30


def load():
    s = read_json(AUTONOMY/'state.json'); idle(s)
    return s,s['forward_phases']['HS4']['hs2_perspective']


def publish(state,phase,status,action):
    phase['status'] = status
    state.update(current_phase='HS2_PERSPECTIVE_'+status.upper(),next_action=action)
    save(state)


def acquire(parameter):
    """Collect independent normal A series without inference or access to opponent cards."""
    from scripts.hs4_attack_follow_validate_worker import generate

    p = read_json(parameter)
    contract = read_json(verify(p['protocol']))
    config = read_json(verify(contract['independent_schedule']))
    root = parameter.parent
    out = root/'source'
    out.mkdir()

    def check():
        if time.time()>p['deadline_unix']-45:
            raise TimeoutError('Fresh source job reached the hard finishing reserve')
        if shutil.disk_usage(ROOT).free < 20*GIB:
            raise OSError('Fresh source job reached the physical storage reserve')

    manifest,archive,sources = generate(root,out,config,{'fresh_schedule':contract['independent_schedule']},check)
    rows = {r['series_id']:r for r in read_series(out/'series.jsonl')}
    subjects = []
    for row in sources:
        r = rows[row['series_id']]; seat = row['candidate_seat']
        if r['identities'][seat]['model_sha256']!=config['A']['model_sha256'] or r['identities'][seat]['adapter']!='zone-gru-v2':
            raise ValueError('Fresh independent source does not use original frozen A')
        subjects.append({**row,'source':ref(ROOT/row['replay']),'official_result':r['result'],
                         'rewards':r['rewards'],'games':r['games']})
    atomic_json(root/'INDEPENDENT_SUBJECTS.json',{'at':utcnow(),'official_manifest':ref(manifest),
        'official_archive':ref(archive),'official_journal':ref(out/'series.jsonl'),'subjects':subjects})


def dispatch(mode):
    began = time.monotonic()
    with exclusive(LOCK):
        s,p = load()
        required = 'registered' if mode=='old' else 'old_complete'
        if p['status']!=required:
            raise ValueError('Perspective stage is not authorized')
        contract = read_json(verify(p['protocol']))
        pol = read_json(AUTONOMY/'policy.json'); cap = pol['budget']; used = s['budget_used']
        limit = contract['ticket_limits']['audit' if mode=='old' else 'source']
        if (used['executed_research_experiments']+1+pol['stopping']['new_raw_research_runs_reserved_final']>cap['executed_research_experiments_max']
                or used['cpu_job_wall_hours']+limit/3600>cap['cpu_job_wall_hours_max']-cap['cpu_job_wall_hours_reserved_final']
                or shutil.disk_usage(ROOT).free < (cap['disk_free_gib_min']+1)*GIB):
            raise ValueError('The registered evaluation exceeds protected project headroom')
        rid = time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+f'_hs2-perspective-{mode}_'+uuid4().hex[:6]
        out = ROOT/'runs'/rid
        out.mkdir()
        deadline = time.time()+limit
        parameters = out/'PARAMETERS.json'
        atomic_json(parameters,{'protocol':p['protocol'],'mode':mode,'deadline_unix':deadline,
            'old_audit':p.get('old_audit'),'support_runtime':p.get('support_runtime')})
        identity = {'run_id':rid,'pid':os.getpid(),'created':psutil.Process().create_time(),
                    'compute_kind':'cpu','job_kind':f'HS2_perspective_{mode}','limit_seconds':limit}
        with JOB_LOCK.open('x',encoding='utf-8') as file:
            json.dump(identity,file)
        atomic_json(out/'REGISTRATION.json',{'at':utcnow(),'identity':identity,'parameters':ref(parameters),
            'audit_runtime':ref(AUDIT),'controller_runtime':ref(Path(__file__).resolve())})
        record = {'run_id':rid,'mode':mode}
        p['runs'].append(record)
        used['executed_research_experiments'] += 1
        s['research_stage']['regular_raw_runs'] += 1
        s.update(active_job=identity,active_run_id=rid)
        publish(s,p,mode+'_active','Observe the registered native perspective job')
        print(json.dumps(identity),flush=True)
        guard=KillOnCloseJob()
        child=None
        actual=[]
        failure=None
        try:
            env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1','OMP_NUM_THREADS':'1','MKL_NUM_THREADS':'1','CUDA_VISIBLE_DEVICES':''}
            if mode=='independent':
                commands = [('source',[str(Path(__file__).resolve()),'acquire',str(parameters)]),
                            ('audit',[str(AUDIT),str(parameters),mode,str(out/'INDEPENDENT_SUBJECTS.json')])]
            else:
                commands = [('audit',[str(AUDIT),str(parameters),mode,str(verify(contract['original_S2_sources']))])]
            for label,command in commands:
                with (out/(label+'.stdout.log')).open('xb') as stdout,(out/(label+'.stderr.log')).open('xb') as stderr:
                    child=subprocess.Popen([sys.executable,'-B',*command],cwd=ROOT,env=env,stdout=stdout,stderr=stderr)
                    try:
                        guard.assign(child.pid)
                    except BaseException:
                        child.terminate(); child.wait(timeout=20); raise
                    who={'pid':child.pid,'created':psutil.Process(child.pid).create_time(),'stage':label}
                    actual.append(who)
                    atomic_json(out/'PROCESS.json',who)
                    if child.wait(timeout=max(1,deadline-time.time())):
                        raise RuntimeError(f'{label} exited {child.returncode}')
            result=ref(out/'AUDIT.json'); receipt=read_json(verify(result))
            if receipt['complete_BO3']!=64 or not receipt['complete'] or receipt['mode']!=mode:
                raise ValueError('An audit cohort is incomplete')
            p[mode+'_audit']=result
            record['metrics']=result
            record['source_checks']=ref(out/'SOURCE_CHECKS.jsonl')
            if mode=='independent':
                record['new_sources']=ref(out/'INDEPENDENT_SUBJECTS.json')
        except Exception as exc:
            failure=str(exc)
        finally:
            guard.close()
            if child is not None and child.poll() is None:
                child.wait(timeout=20)
            elapsed=time.monotonic()-began
            saved=out/'attempts.json'
            atomic_json(saved,[{'attempt':1,'status':'failed' if failure else 'complete','error':failure,
                'counted_execution_seconds':elapsed,'GPU_seconds':0,'processes':actual}])
            record['attempt']=ref(saved)
            used['cpu_job_wall_hours']+=elapsed/3600
            used['new_workspace_artifacts_gib']+=sum(f.stat().st_size for f in out.rglob('*') if f.is_file())/GIB
            if read_json(JOB_LOCK)!=identity:
                raise ValueError('Perspective job ownership changed')
            s.update(active_job=None,active_run_id=None,last_run_id=rid)
            publish(s,p,mode+('_failed' if failure else '_complete'),'Read the original and independent semantic audit before changing any scores')
            JOB_LOCK.unlink()
        if failure:
            raise RuntimeError(failure)
        print(json.dumps(record),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode',choices=('old','independent','acquire'))
    p.add_argument('path',nargs='?')
    options=p.parse_args()
    if options.mode=='acquire':
        acquire(Path(options.path).resolve())
    else:
        dispatch(options.mode)
