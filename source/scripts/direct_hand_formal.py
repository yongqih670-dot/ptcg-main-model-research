"""Bind the fixed model, run local BO3 chunks and seal the formal results."""
import argparse
from collections import Counter
import gzip
import json
import math
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import time
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import psutil

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json, read_json, utcnow
from ptcg_lab.processes import KillOnCloseJob
from scripts.direct_hand_evaluate import analyze, trace_digests
from scripts.direct_hand_local import load, publish
from scripts.direct_hand_setup import GIB, MODES, STUDY
from scripts.hs4_register import AUTONOMY, ref, verify
from scripts.hs4_value_control import JOB_LOCK, LOCK


RUNTIME = ('scripts/direct_hand_evaluate.py', 'ptcg_lab/direct_hand_agent.py', 'ptcg_lab/direct_hand_features.py',
           'ptcg_lab/direct_hand_truth.py', 'ptcg_lab/evaluate.py', 'ptcg_lab/isolated_policy.py',
           'ptcg_lab/pf1_features.py', 'ptcg_lab/pf1_policy.py', 'ptcg_lab/tr17_rl_core.py')
CHUNK_BO3 = 720


def bind(phase, study):
    protocol = read_json(verify(phase['protocol']))
    engine = ref(STUDY/'LOCAL_ENGINE_MANIFEST.json')
    for item in read_json(verify(engine))['files'].values():
        verify(item)
    schedule = read_json(verify(protocol['formal_schedule']))
    opponents = {row['opponent_id']:row['policy'] for row in schedule['frozen_panel']}
    for spec in [protocol['A'], *opponents.values()]:
        for name, digest in spec['files'].items():
            verify({'path':f'{spec["path"]}/{name}', 'sha256':digest})
    for item in (phase['endpoint'], phase['feature_schema'], protocol['D_model'], protocol['predictor']):
        verify(item)
    common = {'protocol':phase['protocol'], 'feature_schema':phase['feature_schema'], 'endpoint':phase['endpoint'],
              'opponents':opponents, 'engine':engine, 'runtime':[ref(ROOT/f) for f in RUNTIME],
              'same_policy_seeds_per_physical_seat_within_matched_triple':True, 'official_native_seed_exposed':False,
              'native_configuration':{'version':2, 'bo':3}, 'policy':'greedy same endpoint with frozen recurrence and candidates',
              'extra_hand_input_is_only_arm_difference':True, 'no_search':True, 'opponent_separate_public_IPC':True}
    if study=='development':
        # One independent technical game per opponent x seat x mode. These slots
        # are never supplied to the formal scheduler or used for model selection.
        tasks = []
        rng = random.Random(2026112950)
        blocks = [(opponent,seat) for opponent in opponents for seat in (0,1)]
        rng.shuffle(blocks)
        for i,(opponent,seat) in enumerate(blocks):
            modes = list(MODES)
            rng.shuffle(modes)
            for mode in modes:
                tasks.append({'schedule_slot':len(tasks),'matched_slot':100_000+i,'opponent':opponent,'mode':mode,
                              'seat':seat,'policy_seed':202611299000+2*i,'replicate':-1})
        path = STUDY/'DEVELOPMENT_SLOTS.json'
        atomic_json(path, {'at':utcnow(), 'tasks':tasks, 'metrics':'technical validity, latency and throughput only'})
        common.update(schedule=ref(path), schedule_namespace='development')
    else:
        training_schedule=read_json(verify(protocol['training_schedule']))
        training_roster=read_json(verify(training_schedule['original_PF1_opponents']))['opponents']
        training_counts=Counter(task['opponent'] for task in training_schedule['tasks'])
        shared_opponents={name:[row['id'] for row in training_roster
                                if training_counts[row['id']] and row['files']==spec['files']]
                          for name,spec in opponents.items()}
        common.update(schedule=protocol['formal_schedule'], schedule_namespace='formal', exhausted_slot_attempts=3,
                      chunk_size=CHUNK_BO3, maximum_workers=phase['formal_workers'], technical_pilot=phase['technical_pilot'],
                      minimum_headroom_bytes=2*GIB, per_worker_memory_bytes=phase['formal_per_worker_memory_bytes'],
                      concurrency_only_reduces_under_measured_memory_pressure=True,
                      training_series_opponents_with_same_frozen_files=shared_opponents,
                      outcomes_unopened_for_model_and_workload_choice=True)
    path = STUDY/f'{study.upper()}_EVALUATION_BINDING.json'
    atomic_json(path, {'at':utcnow(), **common})
    return ref(path)


def check_env(phase):
    if not phase.get('endpoint') or phase['training_cursor']!=3072:
        raise ValueError('The one precommitted training endpoint must be frozen first')


def adjust_budget(state,phase,limit,space):
    path = AUTONOMY/'policy.json'; policy = read_json(path); cap = policy['budget']; used = state['budget_used']
    if shutil.disk_usage(ROOT).free/GIB<cap['disk_free_gib_min']+space:
        raise OSError('Physical storage reserve would be reached')
    before=dict(cap)
    cap['cpu_job_wall_hours_max']=max(cap['cpu_job_wall_hours_max'],math.ceil(used['cpu_job_wall_hours']+limit/3600+cap['cpu_job_wall_hours_reserved_final']))
    raw_reserve=policy['stopping']['new_raw_research_runs_reserved_final']
    cap['executed_research_experiments_max']=max(cap['executed_research_experiments_max'],used['executed_research_experiments']+1+raw_reserve)
    cap['new_workspace_artifacts_gib_max']=max(cap['new_workspace_artifacts_gib_max'],math.ceil(used['new_workspace_artifacts_gib']+space))
    if before!=cap:
        path2=STUDY/f'FORMAL_FORWARD_BUDGET_{len(phase["runs"]):03d}.json'
        atomic_json(path2,{'at':utcnow(),'before':before,'after':cap,'authority':phase['authority'],
                           'remaining_formal_slots':16800-phase.get('formal_cursor',0),'hard_ticket_seconds':limit,
                           'local_physical_free_bytes':shutil.disk_usage(ROOT).free})
        atomic_json(path,policy)


def evaluate(study):
    with exclusive(LOCK):
        state,phase = load()
        check_env(phase)
        development = study=='development'
        if phase['status'] not in (('train_complete','development_partial') if development else ('formal_ready','formal_partial')):
            raise ValueError('Requested native evaluation phase is not admitted')
        field = f'{study}_binding'
        if field not in phase:
            phase[field] = bind(phase, study)
        bound = read_json(verify(phase[field]))
        tasks = read_json(verify(bound['schedule']))['tasks']
        start = 0 if development else phase.get('formal_cursor',0)
        end = min(len(tasks), start+CHUNK_BO3)
        if start>=end:
            raise ValueError('The frozen schedule already ended')
        memory = psutil.virtual_memory().available
        per_worker = 1.6*GIB if development else bound['per_worker_memory_bytes']
        workers = min(4 if development else bound['maximum_workers'],int((memory-2*GIB)//per_worker))
        if workers<1:
            raise OSError('Even one local native worker would exceed the verified host headroom')
        limit = 1800 if development else 21600
        adjust_budget(state,phase,limit,2)
        begin = time.monotonic()
        directory = STUDY/study
        folder = directory/'slots'
        directory.mkdir(exist_ok=True); folder.mkdir(exist_ok=True)
        run_id = time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'_dh1-'+study+'_'+uuid4().hex[:6]
        audit=ROOT/'runs'/run_id; audit.mkdir()
        p=audit/'PARAMETERS.json';deadline=time.time()+limit
        atomic_json(p,{'bound':phase[field],'workers':workers,'start':start,'end':end,
                       'directory':directory.relative_to(ROOT).as_posix(),'deadline_unix':deadline-10})
        identity={'pid':os.getpid(),'created':psutil.Process().create_time(),'run_id':run_id,'compute_kind':'cpu',
                  'job_kind':'DH1_'+study,'limit_seconds':limit}
        atomic_json(audit/'REGISTRATION.json',{'at':utcnow(),'identity':identity,'parameters':ref(p)})
        with JOB_LOCK.open('x',encoding='utf-8') as stream:
            json.dump(identity,stream)
        row={'run_id':run_id,'mode':study,'start':start,'end':end};phase['runs'].append(row)
        state.update(active_job=identity,active_run_id=run_id)
        used=state['budget_used'];used['executed_research_experiments']+=1
        state['research_stage']['regular_raw_runs']+=1
        publish(state,phase,study+'_active','Read only technical coverage during the registered native schedule')
        print(json.dumps(identity),flush=True)
        guard=KillOnCloseJob();child=None;failure=None;status=study+'_partial'
        try:
            with (audit/'stdout.log').open('xb') as stdout,(audit/'stderr.log').open('xb') as stderr:
                child=subprocess.Popen([sys.executable,'-B',str(ROOT/'scripts/direct_hand_evaluate.py'),str(p)],cwd=ROOT,
                    env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1','CUDA_VISIBLE_DEVICES':'','OMP_NUM_THREADS':'1',
                         'MKL_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1'},stdout=stdout,stderr=stderr)
                try:guard.assign(child.pid)
                except BaseException:child.terminate();child.wait(timeout=20);raise
                atomic_json(audit/'PROCESS.json',{'pid':child.pid,'created':psutil.Process(child.pid).create_time()})
                if child.wait(timeout=max(1,deadline-time.time())):
                    raise RuntimeError(f'Official CABT worker exited {child.returncode}')
            receipt=ref(audit/'EVALUATION_CHUNK.json');result=read_json(verify(receipt));row['result']=receipt
            if result['accepted']==end-start:
                if development:
                    per_worker=max(1.25*GIB,1.25*result['peak_children_rss_bytes']/workers)
                    formal_workers=min(workers,max(1,int((psutil.virtual_memory().available-2*GIB)//per_worker)))
                    phase.update(technical_pilot=receipt,formal_workers=formal_workers,formal_cursor=0,
                                 formal_per_worker_memory_bytes=math.ceil(per_worker))
                    phase['formal_binding']=bind(phase,'formal')
                    status='formal_ready'
                else:
                    phase['formal_cursor']=end
                    phase['formal_complete_BO3']=dict(Counter(task['mode'] for task in tasks[:end]))
                    status='formal_raw_complete' if end==len(tasks) else 'formal_partial'
        except Exception as exc:
            failure=str(exc)
        finally:
            guard.close()
            if child is not None and child.poll() is None:
                child.wait(timeout=20)
            elapsed=time.monotonic()-begin
            attempts=audit/'attempts.json';atomic_json(attempts,[{'attempt':1,'status':'failed' if failure else 'complete',
                'error':failure,'counted_execution_seconds':elapsed,'GPU_seconds':0}]);row['attempt']=ref(attempts)
            used['cpu_job_wall_hours']+=elapsed/3600
            data_bytes=sum(f.stat().st_size for f in directory.rglob('*') if f.is_file())
            key=study+'_workspace_bytes_booked'
            used['new_workspace_artifacts_gib']+=(sum(f.stat().st_size for f in audit.rglob('*') if f.is_file())+data_bytes-phase.get(key,0))/GIB
            phase[key]=data_bytes
            if read_json(JOB_LOCK)!=identity:
                raise ValueError('Lost the native evaluation lock')
            state.update(active_job=None,active_run_id=None,last_run_id=run_id)
            publish(state,phase,status,'Continue the fixed BO3 slots, then unlock the complete-panel analysis')
            JOB_LOCK.unlink()
        if failure:
            raise RuntimeError(failure)
        print(json.dumps({'status':status,'chunk':row,'formal_complete_BO3':phase['formal_complete_BO3']}),flush=True)
        return status


def finish():
    with exclusive(LOCK):
        started=time.monotonic()
        state,phase=load()
        if phase['status']!='formal_raw_complete' or phase['formal_complete_BO3']!=dict.fromkeys(MODES,5600):
            raise ValueError('Formal outcomes cannot be opened before all 16,800 BO3 are accepted')
        training=STUDY/'training/ROLLOUT_MANIFEST.json'
        fixture=read_json(verify(phase['gpu_acceptance']))
        engineering=(ROOT/fixture['rollout_objects'][0]['canonical_path']).parent.parent/'ROLLOUT_MANIFEST.json'
        fingerprints=[]
        for namespace,path,expected in (('TRAIN',training,3072),('GPU_FIXTURE',engineering,6)):
            target=STUDY/f'{namespace}_SOURCE_FINGERPRINTS.json'
            source_ref=ref(path)
            if not target.exists():
                traces=list(trace_digests(path))
                if len(traces)!=expected:
                    raise ValueError('Training or engineering source audit is incomplete')
                atomic_json(target,{'at':utcnow(),'archive':source_ref,'sources':traces})
            elif read_json(target)['archive']!=source_ref:
                raise ValueError('Existing trace ledger refers to a different original archive')
            fingerprints.append(ref(target))
        development=sorted((STUDY/'development/slots').glob('*/ACCEPTED.json'))
        if len(development)!=48:
            raise ValueError('The technical evaluation isolation check is incomplete')
        summary,rows=analyze(verify(phase['formal_binding']),STUDY/'formal',fingerprints,development)
        raw=STUDY/'FORMAL_RAW_RESULTS.jsonl.gz'; temp=raw.with_suffix('.temp')
        with gzip.open(temp,'wt',encoding='utf-8') as stream:
            for row in rows:
                stream.write(json.dumps(row,separators=(',',':'))+'\n')
        temp.replace(raw)
        state['budget_used']['cpu_job_wall_hours']+=(time.monotonic()-started)/3600
        artifact_cost=raw.stat().st_size+sum(verify(item).stat().st_size for item in fingerprints)
        state['budget_used']['new_workspace_artifacts_gib']+=artifact_cost/GIB
        receipt=STUDY/'FINAL_RESULT.json'
        formal_binding=read_json(verify(phase['formal_binding']))
        atomic_json(receipt,{**summary,'pre_registration':phase['protocol'],'bound_evaluation':phase['formal_binding'],
            'endpoint':phase['endpoint'],'isolated_development':phase['development_binding'],'raw_results':ref(raw),
            'training_series_opponents_with_same_frozen_files':formal_binding['training_series_opponents_with_same_frozen_files'],
            'original_source_ledgers':fingerprints,'original_results_and_attempts_kept':True,'run_receipts':phase['runs'],
            'execution_budget_delta':{k:v-phase['baseline_budget_used'].get(k,0) for k,v in state['budget_used'].items()
                                      if type(v) in (float,int)}})
        phase['final_result']=ref(receipt)
        publish(state,phase,'complete','The fixed endpoint, 16,800 BO3 and whole-series intervals are archived')
        print(json.dumps(phase['final_result']),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=('development','formal','finish','all'))
    mode=parser.parse_args().mode
    if mode=='finish':finish()
    elif mode=='all':
        _,phase=load()
        if phase['status'] in ('train_complete','development_partial'):
            evaluate('development')
        while load()[1]['status'] in ('formal_ready','formal_partial'):
            evaluate('formal')
        if load()[1]['status']=='formal_raw_complete':finish()
    else:evaluate(mode)
