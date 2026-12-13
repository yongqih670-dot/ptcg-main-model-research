"""Run the user's exact eight-source DH6 forensic replay in one owned job."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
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
from scripts.hs4_action_loss_control import authorize
from scripts.hs4_register import AUTONOMY,OWNER,ref,verify
from scripts.hs4_run_local import save
from scripts.looking_prior_control import GIB,JOB_LOCK,LOCK,state_for_study
from scripts.split_ko_trace_binding import STUDY

STAGE='DH6_REPLAY'


def publish(state,stage,status,message):
    stage['status']=status
    state.update(current_phase=STAGE+'_'+status.upper(),next_action=message)
    save(state)
    current=read_json(AUTONOMY/'latest-continuation.json')
    current[STAGE]=stage
    atomic_json(AUTONOMY/'latest-continuation.json',current)


def freeze(state):
    phase=state['forward_phases']
    if STAGE in phase:
        raise ValueError('The authorized forensic stage is already registered')
    if phase['DH7']['status']!='two_public_mechanisms_not_admitted' or phase['DH6']['goal']['status']!='blocked':
        raise ValueError('Prior independent stage provenance changed')
    roster=STUDY/'ORIGINAL_WORLD_ROSTER.json'
    old=read_json(roster)
    original=read_json(verify(old['original_binding']))
    receipt=STUDY/'TRACE_TECHNICAL_FIXTURE.json'
    trial=read_json(receipt)
    if not trial['reproduced_original_outcomes']:
        raise ValueError('The instrumented historical replay changed frozen native outputs')
    verify(trial['runtime'])
    limit=12600
    budget=authorize(state,3,limit+3600)
    runtime=[*original['runtime'],ref(ROOT/'scripts/split_ko_trace_binding.py'),
             ref(ROOT/'scripts/split_ko_trace_worker.py'),ref(Path(__file__).resolve())]
    for item in runtime:
        verify(item)
    protocol=STUDY/'TRACE_PROTOCOL.json'
    assert not protocol.exists()
    atomic_json(protocol,{'at':utcnow(),'controller':OWNER,
        'scope_authority':'复盘拆分伤害后多拿奖的8场，比较原打法，定位终局优势何时丢掉，探索公开信息可算的拆分或保留原击倒目标的条件。',
        'roster':ref(roster),'technical_fixture':ref(receipt),'runtime':runtime,
        'stage_type':'The old two mechanisms and DH7 remain sealed. Only an authorized offline retrospective. These sources and all generated descendants are excluded from any fresh validation.',
        'arms':'Identical original DH6 branch rules and given hand worlds, same seed scoped to each pair. Add a passive recorder only. Compare archived terminal, opponent-next-prize label and action count exactly before interpreting a trace.',
        'readouts':'Complete selected allocation; KO changes; public phase landmarks after damage placement and prize resolution, through opponent next turn and our next complete turn; actual observed and legal attacks; absorbing terminal and copy of actual factual route. Outcomes alone never identify the causal timing.',
        'scope_of_rules':'At most two public-only native triggers proposed on these seen sources. Check all 58 original tied-prize controls. A prior retrospective and those controls cannot give independent validation credit. Fresh test only if replicated mechanism and practical effect justify it.',
        'limit_seconds':limit,'maximum_lanes':6,'budget':budget})
    phase[STAGE]={'protocol':ref(protocol),'initial_usage':dict(state['budget_used']),'runs':[]}
    state['budget_used']['new_workspace_artifacts_gib']+=sum(p.stat().st_size for p in (roster,receipt,protocol))/GIB
    publish(state,phase[STAGE],'trace_ready','Reconstruct only the archived eight DH6 original paired score banks')
    print(phase[STAGE]['protocol'],flush=True)


def run(state,phase):
    started=time.monotonic()
    if phase['status']!='trace_ready':
        raise ValueError('Replay requires a registered and idle phase')
    plan=read_json(verify(phase['protocol']))
    for r in plan['runtime']:
        verify(r)
    limit=plan['limit_seconds']
    budget=authorize(state,1,limit)
    free=psutil.virtual_memory().available/GIB
    if free<8:
        raise OSError('Memory is below the recorded native worker floor')
    lanes=plan['maximum_lanes'] if free>=13 else 4
    roster=read_json(verify(plan['roster']))
    # One early and one late case may share a lane, so largest historical
    # volumes begin first. Group assignment is unrelated to outcome sign.
    slots=[r['case']['slot'] for r in roster['cases']]
    rid=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'_split-ko-trace_'+uuid4().hex[:6]
    root=ROOT/'runs'/rid
    root.mkdir()
    deadline=time.time()+limit
    ownership={'run_id':rid,'pid':os.getpid(),'created':psutil.Process().create_time(),'compute_kind':'cpu',
        'job_kind':'DH6_split_KO_retro_trace','workers':lanes,'limit_seconds':limit}
    with JOB_LOCK.open('x',encoding='utf-8') as f:json.dump(ownership,f)
    attempt={'run_id':rid,'slots':slots}
    phase['runs'].append(attempt)
    atomic_json(root/'REGISTRATION.json',{'at':utcnow(),'ownership':ownership,'binding':phase['protocol'],
        'deadline':deadline,'authorization':budget})
    used=state['budget_used'];used['executed_research_experiments']+=1
    state['research_stage']['regular_raw_runs']+=1
    state.update(active_job=ownership,active_run_id=rid)
    publish(state,phase,'trace_active','Monitor only the single owned original-score replay job')
    print(ownership,flush=True)
    guard=KillOnCloseJob()
    workers=[]
    failure=None
    try:
        env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1','CUDA_VISIBLE_DEVICES':'',
             'OMP_NUM_THREADS':'1','MKL_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1'}
        for i in range(lanes):
            folder=root/f'lane-{i:02d}';folder.mkdir()
            args=folder/'PARAMETERS.json'
            atomic_json(args,{'protocol':phase['protocol'],'deadline':deadline,'slots':slots[i::lanes]})
            with (folder/'stdout.log').open('xb') as out,(folder/'stderr.log').open('xb') as err:
                child=subprocess.Popen([sys.executable,'-B',str(ROOT/'scripts/split_ko_trace_worker.py'),str(args)],
                                      cwd=ROOT,env=env,stdout=out,stderr=err)
                workers.append((child,folder))
                try:
                    guard.assign(child.pid)
                except BaseException:
                    child.terminate()
                    child.wait(timeout=20)
                    raise
            atomic_json(folder/'PROCESS.json',{'pid':child.pid,'created':psutil.Process(child.pid).create_time()})
        while any(c.poll() is None for c,_ in workers):
            if time.time()>=deadline:
                raise TimeoutError('The exact replay reached its registered hard deadline')
            if any(c.poll() not in (None,0) for c,_ in workers):
                raise RuntimeError('A native trace lane exited')
            time.sleep(2)
        manifests={}
        for child,folder in workers:
            if child.returncode:
                raise RuntimeError(f'{folder.name} failed')
            for proof in read_json(folder/'RESULT.json')['proofs']:
                r=read_json(verify(proof))
                slot=r['case']['slot']
                if slot in manifests:
                    raise ValueError('A source slot has multiple trace receipts')
                for b in r['trace_banks']:
                    verify(b['file'])
                verify(r['actual'])
                manifests[slot]=(proof,r)
        if set(manifests)!=set(slots):
            raise ValueError('The complete eight-source roster was not returned')
        complete=Counter()
        for _,r in manifests.values():
            complete['original_exact_pairs']+=r['exact_original_summary']
            complete['both_chains_retained']+=r['full_pairs']
        f=STUDY/'TRACE_RECEIPT.json'
        atomic_json(f,{'at':utcnow(),'binding':phase['protocol'],'case_proofs':[manifests[slot][0] for slot in slots],
            'pair_counts':dict(complete),'expected_pairs':roster['original_score_world_pairs'],
            'distinct_development_source_BO3':len(slots),'new_independent_source_BO3':0,'training_steps':0,'formal_BO3':0})
        phase['trace_receipt']=attempt['result']=ref(f)
        print(phase['trace_receipt'],dict(complete),flush=True)
    except Exception as exc:
        failure=str(exc)
    finally:
        guard.close()
        for child,_ in workers:
            if child.poll() is None:
                child.wait(timeout=20)
        spent=time.monotonic()-started
        receipt=root/'attempts.json'
        atomic_json(receipt,[{'status':'failed' if failure else 'complete','failure':failure,'counted_execution_seconds':spent}])
        attempt['attempt']=ref(receipt)
        used['cpu_job_wall_hours']+=spent/3600
        used['new_workspace_artifacts_gib']+=(sum(p.stat().st_size for p in root.rglob('*') if p.is_file())
            +(verify(attempt['result']).stat().st_size if 'result' in attempt else 0))/GIB
        if read_json(JOB_LOCK)!=ownership:
            raise ValueError('Native trace job lease identity changed')
        state.update(active_job=None,active_run_id=None,last_run_id=rid)
        publish(state,phase,'trace_failed' if failure else 'trace_complete',
                'Audit exact per-pair parity, prize timing, and verified tactical route evidence')
        JOB_LOCK.unlink()
    if failure:
        raise RuntimeError(failure)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=('freeze','run'))
    with exclusive(LOCK):
        state=state_for_study()
        if parser.parse_args().mode=='freeze':
            freeze(state)
        else:
            run(state,state['forward_phases'][STAGE])
