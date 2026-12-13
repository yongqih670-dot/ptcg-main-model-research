"""Audit both response reachability and source-matched search decisions."""
import argparse
from collections import Counter,defaultdict
from contextlib import ExitStack
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from uuid import uuid4
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
os.environ['OMP_NUM_THREADS']='1'
os.environ['MKL_NUM_THREADS']='1'
os.environ['CUDA_VISIBLE_DEVICES']=''

import psutil
from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import append_series,atomic_json,read_json,utcnow
from ptcg_lab.processes import KillOnCloseJob
from scripts.hs4_register import AUTONOMY,BASE,OWNER,ref,verify
from scripts.hs4_run_local import save
from scripts.hs4_value_control import JOB_LOCK,LOCK,idle

STUDY=BASE/'joint-prize-20261126'
OWN=Path(__file__)


def load():
    s=read_json(AUTONOMY/'state.json'); idle(s)
    return s,s['forward_phases']['HS4']['joint_prize']


def publish(state,tag,action,start,files=()):
    state['budget_used']['cpu_job_wall_hours']+=(time.monotonic()-start)/3600
    state['budget_used']['new_workspace_artifacts_gib']+=sum(f.stat().st_size for f in files)/2**30
    state.update(current_phase='HS4_JOINT_PRIZE_'+tag.upper(),next_action=action)
    save(state)


def read_rows(item):
    return [json.loads(x) for x in verify(item).read_bytes().splitlines()]


def register(created):
    start=time.monotonic()
    with exclusive(LOCK):
        s=read_json(AUTONOMY/'state.json'); idle(s); hs=s['forward_phases']['HS4']; prev=hs['residual_prize']
        if 'joint_prize' in hs or prev['goal']['status']!='complete' or prev['status']!='closed_blind_not_admitted':
            raise ValueError('Expected the closed residual phase and a new goal')
        prior=read_json(verify(prev['blind_protocol'])); survey=read_json(verify(prev['blind_result'])); inv=read_json(verify(prev['protocol']))
        historic=read_json(verify(inv['development_inventory']))
        forbidden=set(read_json(verify(prior['preexisting_hashes']))['whole_source_and_trajectory_sha256'])
        ids=set(); trajectories=set(); blocks=[]; sample=[]; counts=Counter(); hard_by_seat=Counter()
        for src,measured in zip(prev['source_metrics'],prev['blind_pair_metrics'],strict=True):
            m=read_json(verify(src['metrics'])); scored=read_json(verify(measured)); manifest=read_json(verify(m['source_manifest']))
            if m['transport_failures'] or m['source_BO3']!=1024:
                raise ValueError('Previous block does not have its fixed count and valid transport')
            cases={x['source_SHA256']:x for x in read_rows(scored['journal'])}
            for raw in read_rows(scored['census']):
                key=raw['source_SHA256']; trajectory=raw['public_trajectory_SHA256']
                if raw['duplicate'] or key in forbidden|ids or trajectory in forbidden|trajectories:
                    raise ValueError('Historical source overlap')
                ids.add(key); trajectories.add(trajectory)
                if not raw['selected']:
                    continue
                case=cases.pop(key); n=case['native']; old=n['probability']['prior']; own_switch=n['probability']['corrected']
                if not n['rng_streams_disjoint'] or any(
                        len(x)!=8 or any(v not in (0,1) for v in x) for x in (*old.values(),*own_switch.values())):
                    raise ValueError('Previous worlds do not support an exact double-miss label')
                fact=case['factual_prizes']>0; prior_miss=not any(v for x in old.values() for v in x)
                both=prior_miss and not any(v for x in own_switch.values() for v in x)
                group='surviving_double_miss' if fact and both else 'other_positive' if fact else 'negative'
                counts[group]+=1
                if group=='surviving_double_miss':
                    hard_by_seat[raw['candidate_seat']]+=1
                sample.append({**raw,'class':group,'factual_prizes':case['factual_prizes'],
                               'retreat_base':n['choice']['prior']})
            if cases:
                raise ValueError('Unbound triggered roots')
            blocks.append({'cohort':src['cohort'],'archive':m['source_archive'],'schedule':manifest['schedule'],
                           'pairs':scored['journal'],'census':scored['census']})
        if len(ids)!=3072 or counts!={'surviving_double_miss':14,'other_positive':53,'negative':95} or survey['paired_trigger_BO3']!=162:
            raise ValueError('The frozen newest residual population differs')
        older=[r['source_SHA256'] for r in historic['subjects'] if r['class']=='unanimous_miss']
        if len(older)!=22 or not set(older)<=forbidden:
            raise ValueError('Prior severe diagnostic cases are absent from the development exclusion list')
        STUDY.mkdir()
        selected=STUDY/'DEVELOPMENT_SOURCES.json'; exclude=STUDY/'FRESH_EXCLUSION_INDEX.json'
        authority=STUDY/'AUTHORITY.json'; protocol=STUDY/'JOINT_DIAGNOSIS_PROTOCOL.json'
        atomic_json(selected,{'at':utcnow(),'previous':prev['archive'],'source_BO3':len(ids),'triggered':len(sample),
            'counts':dict(counts),'hard_by_seat':dict(hard_by_seat),'subjects':sample,'blocks':blocks,
            'older_double_miss_source_ids':older,'older_legal_native_audit':prev['audit']})
        atomic_json(exclude,{'at':utcnow(),'whole_source_and_trajectory_sha256':sorted(forbidden|ids|trajectories),
            'added_BO3_after_last_study':len(ids),'source':ref(selected)})
        atomic_json(authority,{'at':utcnow(),'thread_id':OWNER,'created_unix':created,
            'scope':'Direct user request to screen one legal response against both prize calibration and the retreat search selection, '
                    'then conditionally run independent and formal source BO3; prospective measured budget adjustments are permitted.'})
        atomic_json(protocol,{'at':utcnow(),'authority':ref(authority),'prior_closure':prev['archive'],
            'prior_independent_protocol':prev['blind_protocol'],'continuity_protocol':inv['continuity_protocol'],
            'development_inventory':ref(selected),'fresh_exclusion_index':ref(exclude),'audit':{**inv['audit'],'exact_seeds':8},
            'procedure':'Use the frozen retreat bank values and actual legal order. Reproduce the logged public calibrations on the same worlds. '
                       'Try up to eight exact hidden-order seed continuations for factual legality, with resolved stochastic mismatch separately. '
                       'At a fully verified factual prefix, a one-action paired intervention with fixed resources establishes local reachability. '
                       'The separate public-world selection screen must perturb the actual two-arm search and record threshold crossings against retreat. '
                       'This screen cannot read fact-only resources. Keep selection, calibration and terminal random domains separate. '
                       'Use the 22 already opened previous misses solely for descriptive replication.',
            'criteria':'For joint development admission, show a real legal response on the same public worlds that improves net prize hits and changes '
                       'at least one retreat search selection in a root with additional prize hits. Do not promote a response that only changes probability. '
                       'Select one evidence-supported mechanism, then freeze an independent whole-source schedule and its failure criteria before opening it.',
            'inherited_gate':prior['thresholds'],'fixed_retreat_search':prior['search'],'formal_weighted_BO3_gain':.05,
            'runtime':[ref(p) for p in (OWN,ROOT/'scripts/hs4_residual_prize_audit.py',
                      ROOT/'scripts/hs4_prize_replay.py',ROOT/'ptcg_lab/hs4_prize_response.py',
                      ROOT/'scripts/hs4_prize_reply_component.py',ROOT/'scripts/hs4_residual_prize_validation.py')]})
        path=AUTONOMY/'policy.json'; policy=read_json(path); cap=policy['budget']; used=s['budget_used']; limit=3000
        cap['executed_research_experiments_max']=max(cap['executed_research_experiments_max'],
            used['executed_research_experiments']+1+policy['stopping']['new_raw_research_runs_reserved_final'])
        atomic_json(path,policy)
        hs['joint_prize']={'status':'audit_admitted','goal':{'status':'active','thread_id':OWNER,'created_unix':created},'runs':{},
            'protocol':ref(protocol),'audit_seconds':limit,'baseline_budget':dict(used)}
        with (AUTONOMY/'CURRENT_GOAL.md').open('a',encoding='utf-8',newline='\n') as fp:
            fp.write('\n\n### 2026-11-26 拿奖补回与选招分歧的联合复核\n\n'
                     '同一控制器新 Goal，冻结撤退搜索。上一轮新留出转开发共 162 个触发，14 个仍是双漏判。'
                     '逐步原生重放后按相同公开采样核对拿奖补回与选招门槛跨越，只准入一个共同有证据的机制。'
                     '见 [诊断方案](activations/HS4-hand-information-20261122/joint-prize-20261126/JOINT_DIAGNOSIS_PROTOCOL.json)。\n')
        publish(s,'audit_admitted','Execute the frozen native legality and probability reproduction',start,(selected,exclude,authority,protocol))
        print(json.dumps({'protocol':ref(protocol),'sources':ref(selected),'counts':dict(counts)}),flush=True)


def audit_worker(parameters):
    import torch
    from scripts.hs4_pressure_probe import load_models
    from scripts.hs4_residual_prize_audit import run_source
    torch.set_num_threads(1)
    p=read_json(parameters); cfg=read_json(verify(p['protocol'])); idx=read_json(verify(cfg['development_inventory']))
    for file in cfg['runtime']:
        verify(file)
    cont=read_json(verify(cfg['continuity_protocol'])); roster=read_json(verify(cont['source_roster']))
    assets=load_models(cont,roster,roster['windows_native']); shared=[]
    case={r['source_SHA256']:r for b in idx['blocks'] for r in read_rows(b['pairs'])}
    out=parameters.parent/'NATIVE_REPLAY.jsonl'; out.touch(exist_ok=False); counts=Counter()
    def check():
        if time.time()>=p['deadline_unix']-60:
            raise TimeoutError('Native diagnostic finishing reserve')
    with ExitStack() as stack:
        zips={b['cohort']:stack.enter_context(ZipFile(verify(b['archive']))) for b in idx['blocks']}
        seeds={b['cohort']:read_json(verify(b['schedule']))['policy_seed'] for b in idx['blocks']}
        for i,row in enumerate(idx['subjects'],1):
            old=case[row['source_SHA256']]; cohort=row['cohort']
            prior={**old,'class':row['class'],'native':{'probability':{'corrected':old['native']['probability']['prior']}}}
            result=run_source(zips[cohort],row,prior,cfg['audit'],cfg['fixed_retreat_search'],roster,assets,seeds[cohort],shared,check)
            # The proof has the frozen choice as observed on the independent baseline.
            append_series(out,{**result,'retreat_base':row['retreat_base']})
            counts.update(result['previous_public_parity'])
            if i==1 or i%8==0 or i==len(case):
                atomic_json(parameters.parent/'progress.json',{'at':utcnow(),'stage':'joint_legal_diagnosis',
                    'completed':i,'target':len(case),'reference_parity':dict(counts)})
    atomic_json(parameters.parent/'METRICS_INDEX.json',{'at':utcnow(),'protocol':p['protocol'],'complete':True,
        'source_BO3':len(case),'reference_parity':dict(counts),'journal':ref(out)})


def dispatch(mode):
    start=time.monotonic()
    with exclusive(LOCK):
        s,p=load()
        if p['status']!=mode+'_admitted':
            raise ValueError('Study mode lacks admission')
        is_audit=mode=='audit'; registered=p['protocol' if is_audit else 'screen_protocol']
        cfg=read_json(verify(registered)); limit=p['audit_seconds'] if is_audit else cfg['seconds']
        for item in cfg['runtime']:
            verify(item)
        cap=read_json(AUTONOMY/'policy.json'); budget=cap['budget']; used=s['budget_used']
        if (used['executed_research_experiments']+1+cap['stopping']['new_raw_research_runs_reserved_final']>budget['executed_research_experiments_max']
                or used['cpu_job_wall_hours']+limit/3600>budget['cpu_job_wall_hours_max']-budget['cpu_job_wall_hours_reserved_final']
                or shutil.disk_usage(ROOT).free<21*2**30 or used['new_workspace_artifacts_gib']+1>budget['new_workspace_artifacts_gib_max']):
            raise ValueError('The registered task would breach the remaining time, jobs or physical storage')
        run_id=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+f'_hs4-joint-prize-{mode}_'+uuid4().hex[:6]
        out=ROOT/'runs'/run_id; out.mkdir(); deadline=time.time()+limit
        params=out/'PARAMETERS.json'; atomic_json(params,{'protocol':registered,'deadline_unix':deadline})
        who={'run_id':run_id,'pid':psutil.Process().pid,'created':psutil.Process().create_time(),
             'job_kind':f'HS4_joint_prize_{mode}','compute_kind':'cpu','limit_seconds':limit}
        with JOB_LOCK.open('x',encoding='utf-8') as lock:
            json.dump(who,lock)
        atomic_json(out/'REGISTRATION.json',{'at':utcnow(),'identity':who,'parameters':ref(params)})
        p.update(status=mode+'_active'); p['runs'].setdefault(mode,[]).append(run_id)
        used['executed_research_experiments']+=1; s['research_stage']['regular_raw_runs']+=1
        s.update(active_job=who,active_run_id=run_id,current_phase='HS4_JOINT_PRIZE_'+mode.upper()+'_ACTIVE',
                 next_action='Observe the authenticated native response job')
        save(s); print(json.dumps(who),flush=True)
        guard=KillOnCloseJob(); failure=None; pid=None
        try:
            worker=[str(OWN),'audit-worker'] if is_audit else [str(verify(cfg['worker']))]
            with (out/'worker-stdout.log').open('wb') as stdout,(out/'worker-stderr.log').open('wb') as stderr:
                child=subprocess.Popen([sys.executable,*worker,str(params)],cwd=ROOT,stdout=stdout,stderr=stderr); pid=child.pid
                try:
                    guard.assign(pid)
                except BaseException:
                    child.terminate(); child.wait(timeout=20); raise
                try:
                    if child.wait(timeout=max(1,deadline-time.time())):
                        failure=f'{mode} worker exited {child.returncode}'
                except subprocess.TimeoutExpired:
                    guard.close(); child.wait(timeout=30); failure=f'{mode} reached the registered time ceiling'
        except Exception as exc:
            failure=str(exc)
        finally:
            guard.close()
        a=out/'attempts.json'; atomic_json(a,[{'attempt':1,'status':'failed' if failure else 'complete',
            'counted_execution_seconds':time.monotonic()-start,'worker_pid':pid,'GPU_seconds':0,'error':failure}])
        if read_json(JOB_LOCK)!=who:
            raise ValueError('Registered runtime ownership changed')
        used['new_workspace_artifacts_gib']+=sum(f.stat().st_size for f in out.rglob('*') if f.is_file())/2**30
        p[mode+'_attempt']=ref(a)
        if failure:
            p.update(status=mode+'_failed',error=failure)
        else:
            m=ref(out/'METRICS_INDEX.json'); result=read_json(verify(m))
            if not result['complete'] or result['source_BO3']!=162 or result['protocol']!=registered:
                raise ValueError('Result does not cover the frozen panel')
            p.update(status=mode+'_archived'); p[mode]=m
        s.update(active_job=None,active_run_id=None,last_run_id=run_id)
        publish(s,p['status'],'Review the signed full-source evidence',start)
        JOB_LOCK.unlink()
        if failure:
            raise RuntimeError(failure)
        print(json.dumps(m),flush=True)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('mode',choices=('register','audit','audit-worker','screen')); cli.add_argument('argument',nargs='?')
    opt=cli.parse_args()
    if opt.mode=='register':
        register(int(opt.argument))
    elif opt.mode=='audit-worker':
        audit_worker(Path(opt.argument).resolve())
    else:
        dispatch(opt.mode)
