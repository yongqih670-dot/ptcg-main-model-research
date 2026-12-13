"""Freeze and run the split-KO full-terminal development source screen."""
import argparse
from collections import Counter, defaultdict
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
from ptcg_lab.io import atomic_json, read_json, utcnow
from ptcg_lab.processes import KillOnCloseJob
from scripts.damage_counter_expansion import collected, direction, ledger
from scripts.decision_opportunity_probe import rank
from scripts.hs4_action_loss_control import authorize
from scripts.hs4_register import ref, verify
from scripts.looking_prior_control import GIB, JOB_LOCK, LOCK, state_for_study
from scripts.target_selection_audit import STUDY
from scripts.target_selection_control import publish


def strata(r):
    course=direction(r)
    if course!='tied':
        return course
    return ('tie_different_KO' if any(w['base']['knocked_out_targets']!=w['split']['knocked_out_targets']
                                      for w in r['paired_effect']['pairs']) else 'tie_same_KO')


def freeze(s,p):
    if p['status']!='expansion_complete':
        raise ValueError('The 384-source prospective expansion must be archived')
    tick=time.monotonic()
    parent=read_json(verify(p['expansion_binding']))
    shadow=STUDY/'SPLIT_KO_PUBLIC_DIVERGENCE.json'
    cover=read_json(shadow)
    if cover['expansion']!=p['expansion_review']:
        raise ValueError('The first-divergence ceiling must bind the identical 384 full BO3')
    if cover['bootstrap_95'][1]<.05:
        raise ValueError('The strict split-only selector has insufficient maximum series exposure for the project threshold')
    technical=STUDY/'SPLIT_KO_TERMINAL_FIRST_PROMPT_SMOKE.json'
    assert len(read_json(technical)['native_technical_pairs'])==2
    groups=defaultdict(list)
    for row in collected(p):
        groups[strata(row)].append(row)
    labels=[]
    for key in ('positive','tie_different_KO','negative','mixed','tie_same_KO'):
        pool=sorted(groups[key],key=lambda x:rank(x['source_trace_sha256'],'DH6_full_terminal_screen',x['representative']['step']))
        sample=pool[:8] if key=='tie_same_KO' else pool
        for r in sample:
            labels.append({'task':r['task'],'source':r['source'],'source_trace_sha256':r['source_trace_sha256'],
                           'step':r['representative']['step'],'stratum':key,'sampling_weight':len(pool)/len(sample),
                           'excluded_mechanical_seeds':[w['seed'] for w in r['paired_effect']['pairs']]})
    if not labels or len(labels)>32:
        raise ValueError('The intended bounded terminal screen needs a separate source sizing review')
    labels.sort(key=lambda x:rank(x['source_trace_sha256'],'DH6_label_lane_schedule',x['step']))
    for idx,case in enumerate(labels):
        case['slot']=idx
    count=(len(labels)+5)//6
    budget=authorize(s,count+2,count*5400+5400)
    path=STUDY/'SPLIT_KO_TERMINAL_LABEL_BINDING.json'
    files=[*parent['runtime'],*(ref(ROOT/n) for n in ('scripts/damage_counter_terminal_control.py',
            'scripts/damage_counter_terminal.py','scripts/target_selection_precision.py','scripts/looking_action_worker.py'))]
    atomic_json(path,{'at':utcnow(),'source_expansion':p['expansion_review'],'calibration_protocol':parent['calibration_protocol'],
        'factual_shadow_ceiling':ref(shadow),'native_smoke':ref(technical),'runtime':files,
        'candidates':labels,'all_source_population':384,'stratum_source_counts':{k:len(v) for k,v in groups.items()},
        'worlds_per_batch':32,'batches_per_hand':2,'gap':.025,'batch_cases':6,'wall_seconds_per_job':5400,'budget':budget,
        'design':'Development only. All additional-prize, alternative-target same-prize, negative/mixed cases plus eight prespecified hash-sampled same-target controls. Preserve source inclusion weights and score 318 no-trigger series as zero chooser increment. No data from the forthcoming independent action validation.',
        'labels':'Original frozen continuation versus the complete native public split program, followed by the same frozen DH1 and opponent in each paired world. Factual current hand and a sampled distinct compatible current hand are used offline. Per hand use two independent 32-world label banks. Both hands must meet the conservative practical gain and interval thresholds. No further outcome-driven extension.',
        'next_admission':'Only if at least 12 positive terminal-supported sources cover four opponents and both physical seats >=4, and effective labelled sample and opportunity-weighted gain allow development, freeze fresh nested training volumes and separately held-out tuning. Otherwise audit a separately justified backup or report insufficient support. Labels are single-game terminal utilities, not BO3 wins.'})
    p.update(split_label_binding=ref(path),split_label_cursor=0)
    s['budget_used']['cpu_job_wall_hours']+=(time.monotonic()-tick)/3600
    s['budget_used']['new_workspace_artifacts_gib']+=path.stat().st_size/GIB
    publish(s,p,'split_labels_ready','Run the fixed independent-stream terminal scoring per registered source slot')
    print(p['split_label_binding'],len(labels),flush=True)


def launch(s,p):
    started=time.monotonic()
    if p['status'] not in ('split_labels_ready','split_labels_partial'):
        raise ValueError('Outside the frozen source-label cursor')
    plan=read_json(verify(p['split_label_binding']))
    for proof in plan['runtime']:
        verify(proof)
    start=p['split_label_cursor']
    cases=plan['candidates'][start:start+plan['batch_cases']]
    limit=plan['wall_seconds_per_job']
    budget=authorize(s,1,limit)
    if psutil.virtual_memory().available/GIB<12:
        raise OSError('Insufficient free memory for the fixed labeling batch')
    deadline=time.time()+limit
    name=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'_dh6-split-label_'+uuid4().hex[:6]
    out=ROOT/'runs'/name;out.mkdir()
    identity={'run_id':name,'pid':os.getpid(),'created':psutil.Process().create_time(),'compute_kind':'cpu',
              'job_kind':'DH6_split_terminal_labels','limit_seconds':limit,'workers':len(cases)}
    with JOB_LOCK.open('x',encoding='utf-8') as f:json.dump(identity,f)
    row={'mode':'split_labels','run_id':name,'start':start,'end':start+len(cases)}
    p['runs'].append(row)
    atomic_json(out/'REGISTRATION.json',{'at':utcnow(),'identity':identity,'binding':p['split_label_binding'],'deadline':deadline,'budget':budget})
    used=s['budget_used'];used['executed_research_experiments']+=1;s['research_stage']['regular_raw_runs']+=1
    s.update(active_job=identity,active_run_id=name)
    publish(s,p,'split_labels_active','Verify native root and branch banks for the original frozen slot roster')
    print(identity,flush=True)
    guard=KillOnCloseJob()
    jobs=[];failure=None
    try:
        env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1','CUDA_VISIBLE_DEVICES':'',
             'OMP_NUM_THREADS':'1','MKL_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1'}
        for i,case in enumerate(cases):
            folder=out/f'lane-{i:02d}';folder.mkdir()
            params=folder/'PARAMETERS.json'
            atomic_json(params,{'binding':p['split_label_binding'],'deadline':deadline,'cases':[case]})
            with (folder/'stdout.log').open('xb') as so,(folder/'stderr.log').open('xb') as se:
                proc=subprocess.Popen([sys.executable,'-B',str(ROOT/'scripts/damage_counter_terminal.py'),str(params)],
                                      cwd=ROOT,env=env,stdout=so,stderr=se)
                jobs.append((proc,folder))
                try:guard.assign(proc.pid)
                except BaseException:proc.terminate();proc.wait(timeout=20);raise
            atomic_json(folder/'PROCESS.json',{'pid':proc.pid,'created':psutil.Process(proc.pid).create_time()})
        while any(proc.poll() is None for proc,_ in jobs):
            if time.time()>=deadline:
                raise TimeoutError('The label job reached its fixed hard time')
            if any(proc.poll() not in (0,None) for proc,_ in jobs):raise RuntimeError('At least one label lane failed')
            time.sleep(2)
        receipts=[]
        for case,(proc,folder) in zip(cases,jobs,strict=True):
            if proc.returncode:raise RuntimeError(f'{folder.name} failed')
            receipt=read_json(folder/'RESULT.json')
            results=ledger(receipt['labels'])
            if [r['case'] for r in results]!=[case]:
                raise ValueError('Terminal label lane changed its original source or root')
            if receipt['world_bank_receipt']:
                verify(receipt['world_bank_receipt'])
            receipts.append(ref(folder/'RESULT.json'))
        report=out/'CHUNK_RESULT.json'
        atomic_json(report,{'at':utcnow(),'binding':p['split_label_binding'],'start':start,'end':start+len(cases),'receipts':receipts})
        row['result']=ref(report)
        p['split_label_cursor']=start+len(cases)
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
        used['new_workspace_artifacts_gib']+=sum(f.stat().st_size for f in out.rglob('*') if f.is_file())/GIB
        if read_json(JOB_LOCK)!=identity:raise ValueError('Label jobs no longer own their recorded lease')
        s.update(active_job=None,active_run_id=None,last_run_id=name)
        status='split_labels_failed' if failure else 'split_labels_partial' if p['split_label_cursor']<len(plan['candidates']) else 'split_labels_sampled'
        publish(s,p,status,'Preserve finished banks and continue only independent committed label case slots')
        JOB_LOCK.unlink()
    if failure:raise RuntimeError(failure)
    print(row,flush=True)


def review(s,p):
    if p['status']!='split_labels_sampled':
        raise ValueError('Full committed label source set has not completed')
    plan=read_json(verify(p['split_label_binding']))
    runs=[proof for proof in p['runs'] if proof.get('mode')=='split_labels' and 'result' in proof]
    rows=[]
    for job in runs:
        output=read_json(verify(job['result']))
        for receipt in output['receipts']:
            path=read_json(verify(receipt))
            rows.extend(ledger(path['labels']))
    if [r['case'] for r in rows]!=plan['candidates']:
        raise ValueError('Full-terminal result does not match all frozen source slots')
    grades=Counter(r.get('full_label','unavailable') for r in rows)
    positive=[r for r in rows if r.get('full_label')=='positive']
    seats=Counter(r['case']['task']['seat'] for r in positive)
    opponents={r['case']['task']['opponent'] for r in positive}
    floor=len(positive)>=12 and len(opponents)>=4 and all(seats[key]>=4 for key in (0,1))
    output=STUDY/'SPLIT_KO_TERMINAL_LABEL_RESULT.json'
    atomic_json(output,{'at':utcnow(),'binding':p['split_label_binding'],'run_receipts':[x['result'] for x in runs],
        'grades':dict(grades),'positive_opponents':sorted(opponents),'positive_by_physical_seat':dict(seats),
        'opportunity_floor_met':floor,'case_metrics':rows,'training_steps':0,'action_holdout_BO3':0,'formal_BO3':0})
    p['split_label_review']=ref(output)
    s['budget_used']['new_workspace_artifacts_gib']+=output.stat().st_size/GIB
    publish(s,p,'split_labels_complete','Audit reliable labels, effect size and frequency before choosing one training direction')
    print(p['split_label_review'],dict(grades),floor,flush=True)


if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('mode',choices=('freeze','chunk','review'))
    args=a.parse_args()
    with exclusive(LOCK):
        s=state_for_study();p=s['forward_phases']['DH6']
        {'freeze':freeze,'chunk':launch,'review':review}[args.mode](s,p)
