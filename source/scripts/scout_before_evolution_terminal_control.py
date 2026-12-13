"""Fresh terminal-development cohort for one mechanically verified main action."""
import argparse
from collections import Counter
import gzip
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
from scripts.decision_opportunity_probe import rank
from scripts.decision_opportunity_review import interval
from scripts.hs4_action_loss_control import authorize
from scripts.hs4_register import ref,verify
from scripts.looking_prior_control import GIB,JOB_LOCK,LOCK,state_for_study
from scripts.main_action_control import STUDY,publish
from scripts.main_sequence_discovery import available
from scripts.public_action_review import FIELDS,effect_gates
from scripts.scout_before_evolution_worker import FAMILY


def freeze(s,p):
    if p['status']!='sequence_mechanics_complete' or not p['sequence_terminal_label_admitted']:
        raise ValueError('The registered new mechanics cohort must pass before terminal development')
    original=read_json(verify(p['protocol']))
    old=read_json(verify(p['sequence_mechanics_binding']))
    proof=read_json(verify(p['sequence_mechanics_result']))
    cfg=read_json(verify(old['calibration_protocol']))
    panel=read_json(verify(cfg['official_formal_binding']))['opponents']
    excluded=set(old['excluded_trace_sha256'])
    for receipt in proof['source_journals']:
        excluded.update(row['source_trace_sha256'] for row in ledger(receipt))
    cases=[(o,s,i) for o in panel for s in (0,1) for i in range(12)]
    random.Random(202612051009).shuffle(cases)
    tasks=[{'id':i,'opponent':o,'seat':s,'replicate':n,'mode':'off',
            'matched_slot':872000+i,'policy_seed':202612057600+2*i} for i,(o,s,n) in enumerate(cases)]
    file=STUDY/'SCOUT_EVOLVE_TERMINAL_PROTOCOL.json'
    assert not file.exists()
    fixture=STUDY/'SCOUT_EVOLVE_TERMINAL_FIXTURE.json'
    technical=read_json(fixture)
    if len(technical['audited_score_banks'])!=2 or technical['strength_credit']!=0:
        raise ValueError('A native fixture must cover both historical hand conditions before scientific labeling')
    verify(technical['runtime'])
    budget=authorize(s,13,13*5400)
    runtime=[*old['runtime'],ref(ROOT/'scripts/scout_before_evolution_terminal.py'),ref(Path(__file__).resolve())]
    atomic_json(file,{'at':utcnow(),'mechanics':p['sequence_mechanics_result'],'native_terminal_fixture':ref(fixture),
        'calibration_protocol':old['calibration_protocol'],
        'runtime':runtime,'tasks':tasks,'excluded_trace_sha256':sorted(excluded),'gap':.025,'worlds_per_checked_root':2,
        'batches_per_hand':2,'worlds_per_batch':32,'maximum_terminal_sources':48,'job_limit_seconds':5400,
        'admission':original['opportunity_admission'],'formal_admission':original['formal_admission'],'budget':budget,
        'cohort':'192 fresh opponent/seat-balanced BO3, disjoint including all previous mechanics-only 96. For the fixed candidate, only one triggered root per complete BO3 selected by its exogenous source seed. Cap score cohort at 48 using stratified rank. Native mechanical outcomes are never used for terminal roster selection.',
        'only_change':old['only_change'],
        'admission_denominator':'All main decisions where Recon Directive and the planned direct evolution of its own source are both legally available, regardless of frozen DH1-off original choice. Count unchanged decisions. Also report all main prompts.',
        'score':'Two non-overlap banks of 32 futures each under the factual hand and another compatible hand. After the bounded sequence, both sides use frozen original continuations. Calibration and visible information limits are unchanged.',
        'stage_scope':'Independent development replication for this one fixed sequencing repair. Separate new candidate holdout must follow any gate passage. No score-dependent sample extension.'})
    p.update(scout_terminal_protocol=ref(file),scout_source_cursor=0,scout_label_cursor=0)
    s['budget_used']['new_workspace_artifacts_gib']+=file.stat().st_size/GIB
    publish(s,p,'scout_source_ready','Generate the fixed independent terminal-development BO3 cohort')
    print(p['scout_terminal_protocol'],flush=True)


def collect(p,mode):
    rows=[]
    for job in p['runs']:
        if job['mode']!=f'scout_{mode}' or 'result' not in job:
            continue
        bundle=read_json(verify(job['result']))
        for receipt in bundle['receipts']:
            rows.extend(ledger(read_json(verify(receipt))['journal']))
    return sorted(rows,key=(lambda r:r['task']['id']) if mode=='source' else (lambda r:r['case']['slot']))


def public_counts(row):
    task=row['task']
    seat=task['seat']
    with gzip.open(verify(row['source']),'rt',encoding='utf-8') as f:
        episode=json.load(f)
    general=0;domain=0
    for step in episode['steps'][:-1]:
        a=step[seat]
        v=a.get('observation') or {}
        m=v.get('select')
        if a['status']!='ACTIVE' or not m or m['context']!=0 or len(m['option'])<2:
            continue
        general+=1
        domain+=any(available(v,[i])[0] is not None for i,option in enumerate(m['option']) if option['type']==9)
    return general,domain


def select_roots(s,p):
    if p['status']!='scout_source_complete':
        raise ValueError('All complete sources must be sealed before terminal labeling')
    plan=read_json(verify(p['scout_terminal_protocol']))
    rows=collect(p,'source')
    if [r['task'] for r in rows]!=plan['tasks']:
        raise ValueError('Independent source collection is incomplete')
    hashes={r['source_trace_sha256'] for r in rows}
    if len(hashes)!=len(rows) or hashes.intersection(plan['excluded_trace_sha256']):
        raise ValueError('Score development source overlap')
    groups={}
    universe=[]
    for r in rows:
        main,domain=public_counts(r)
        if r['qualifying_roots']>domain:
            raise ValueError('Trigger count exceeds the complete eligible-opportunity denominator')
        t=r['task']
        universe.append({'task':t,'source_trace_sha256':r['source_trace_sha256'],'main':main,'domain':domain,
                         'trigger':r['qualifying_roots']})
        if r['qualifying_roots']:
            groups.setdefault((t['opponent'],t['seat']),[]).append(r)
    for pool in groups.values():
        pool.sort(key=lambda r:rank(str(r['task']['policy_seed']),'DH7-scout-terminal-cap',0))
    roster=[]
    for d in range(max(map(len,groups.values()),default=0)):
        for cell,pool in sorted(groups.items()):
            if len(roster)==plan['maximum_terminal_sources']:
                break
            if d>=len(pool):
                continue
            r=pool[d]
            chosen=r['frozen_root']
            root={**chosen,'base':chosen['baseline'],'alternative':chosen['proposed']}
            roster.append({'slot':len(roster),'task':r['task'],'source':r['source'],
                           'source_trace_sha256':r['source_trace_sha256'],'root':root,'stat_cell':list(cell),
                           'eligible':r['qualifying_roots']})
    sampled=Counter(tuple(r['stat_cell']) for r in roster)
    for r in roster:
        cell=tuple(r['stat_cell'])
        r['source_inclusion_weight']=len(groups[cell])/sampled[cell]
    artifact=STUDY/'SCOUT_EVOLVE_TERMINAL_ROSTER.json'
    totals={'fresh_BO3':len(rows),'trigger_BO3':sum(r['trigger']>0 for r in universe),
            'trigger_prompts':sum(r['trigger'] for r in universe),'co_legal_prompts':sum(r['domain'] for r in universe),
            'all_main_prompts':sum(r['main'] for r in universe)}
    atomic_json(artifact,{'at':utcnow(),'binding':p['scout_terminal_protocol'],'closed_source_count':totals,
        'source_denominator':universe,'score_cases':roster})
    p['scout_score_roster']=ref(artifact)
    s['budget_used']['new_workspace_artifacts_gib']+=artifact.stat().st_size/GIB
    publish(s,p,'scout_label_ready' if roster else 'scout_label_complete','Score only the registered representative roots')
    print(p['scout_score_roster'],totals,'scores',len(roster),flush=True)


def run(s,p,mode):
    started=time.monotonic()
    key=f'scout_{mode}'
    if p['status'] not in (key+'_ready',key+'_partial'):
        raise ValueError('No eligible registered cursor')
    frozen=p['scout_terminal_protocol']
    plan=read_json(verify(frozen))
    for r in plan['runtime']:
        verify(r)
    free=psutil.virtual_memory().available/GIB
    if free<9:
        raise OSError('Free local memory below the bound for this job')
    lanes=6 if free>=13 else 4
    cursor=p[key+'_cursor']
    full=plan['tasks'] if mode=='source' else read_json(verify(p['scout_score_roster']))['score_cases']
    batch=full[cursor:cursor+(96 if mode=='source' else lanes)]
    lanes=min(lanes,len(batch))
    seen=set(plan['excluded_trace_sha256'])
    if mode=='source':
        seen.update(row['source_trace_sha256'] for row in collect(p,mode))
    limit=plan['job_limit_seconds']
    budget=authorize(s,1,limit)
    deadline=time.time()+limit
    rid=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'_'+key+'_'+uuid4().hex[:6]
    folder=ROOT/'runs'/rid
    folder.mkdir()
    owned={'run_id':rid,'pid':os.getpid(),'created':psutil.Process().create_time(),'job_kind':'DH7_'+key,
           'compute_kind':'cpu','limit_seconds':limit,'workers':lanes}
    with JOB_LOCK.open('x',encoding='utf-8') as stream:
        json.dump(owned,stream)
    run={'run_id':rid,'mode':key,'start':cursor,'end':cursor+len(batch)}
    p['runs'].append(run)
    atomic_json(folder/'REGISTRATION.json',{'at':utcnow(),'identity':owned,'protocol':frozen,'deadline':deadline,'budget':budget})
    used=s['budget_used']
    used['executed_research_experiments']+=1;s['research_stage']['regular_raw_runs']+=1
    s.update(active_job=owned,active_run_id=rid)
    publish(s,p,key+'_active','Monitor the one registered Recon Directive terminal-development job')
    print(owned,flush=True)
    works=[]
    guard=KillOnCloseJob()
    failure=None
    try:
        env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1','CUDA_VISIBLE_DEVICES':'',
             'OMP_NUM_THREADS':'1','MKL_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1'}
        for i in range(lanes):
            side=folder/f'lane-{i:02d}';side.mkdir()
            parameters=side/'PARAMETERS.json'
            if mode=='source':
                args={'protocol':frozen,'tasks':batch[i::lanes],'excluded':sorted(seen),'deadline':deadline}
                script='scout_before_evolution_worker.py'
            else:
                args={'binding':frozen,'cases':batch[i::lanes],'deadline':deadline}
                script='scout_before_evolution_terminal.py'
            atomic_json(parameters,args)
            with (side/'stdout.log').open('xb') as so,(side/'stderr.log').open('xb') as se:
                child=subprocess.Popen([sys.executable,'-B',str(ROOT/'scripts'/script),str(parameters)],cwd=ROOT,env=env,stdout=so,stderr=se)
                works.append((child,side))
                try:
                    guard.assign(child.pid)
                except BaseException:
                    child.terminate()
                    child.wait(timeout=20)
                    raise
            atomic_json(side/'PROCESS.json',{'pid':child.pid,'created':psutil.Process(child.pid).create_time()})
        while any(proc.poll() is None for proc,_ in works):
            if time.time()>=deadline:
                raise TimeoutError('Native scout development reached its hard deadline')
            if any(proc.poll() not in (None,0) for proc,_ in works):
                raise RuntimeError('A bounded scout worker failed')
            time.sleep(2)
        receipts=[]
        for i,(proc,side) in enumerate(works):
            if proc.returncode:
                raise RuntimeError(f'{side.name} failed')
            f=side/'RESULT.json'
            info=read_json(f)
            batch_rows=ledger(info['journal'])
            if [r['task' if mode=='source' else 'case'] for r in batch_rows]!=batch[i::lanes]:
                raise ValueError('A worker returned the wrong registered slots')
            for r in batch_rows:
                if mode=='source':
                    verify(r['source'])
                    trace=r['source_trace_sha256']
                    if trace in seen:
                        raise ValueError('Repeated source across job lanes')
                    seen.add(trace)
            if info.get('banks'):
                verify(info['banks'])
            receipts.append(ref(f))
        receipt=folder/'CHUNK_RESULT.json'
        atomic_json(receipt,{'at':utcnow(),'binding':frozen,'start':cursor,'end':cursor+len(batch),'receipts':receipts})
        run['result']=ref(receipt)
        p[key+'_cursor']=cursor+len(batch)
    except Exception as exc:
        failure=str(exc)
    finally:
        guard.close()
        for proc,_ in works:
            if proc.poll() is None:
                proc.wait(timeout=20)
        elapsed=time.monotonic()-started
        proof=folder/'attempts.json'
        atomic_json(proof,[{'status':'failed' if failure else 'complete','failure':failure,'counted_execution_seconds':elapsed}])
        run['attempt']=ref(proof)
        used['cpu_job_wall_hours']+=elapsed/3600
        used['new_workspace_artifacts_gib']+=sum(f.stat().st_size for f in folder.rglob('*') if f.is_file())/GIB
        if read_json(JOB_LOCK)!=owned:
            raise ValueError('Recon Directive jobs no longer hold their expected lease')
        s.update(active_job=None,active_run_id=None,last_run_id=rid)
        status=key+('_failed' if failure else '_complete' if p[key+'_cursor']==len(full) else '_partial')
        publish(s,p,status,'Maintain the same frozen source and world schedules')
        JOB_LOCK.unlink()
    if failure:
        raise RuntimeError(failure)
    print(run,flush=True)


def review(s,p):
    if p['status']!='scout_label_complete':
        raise ValueError('The full sealed terminal score cohort is not ready')
    plan=read_json(verify(p['scout_terminal_protocol']))
    roster=read_json(verify(p['scout_score_roster']))
    rows=collect(p,'label')
    if [r['case'] for r in rows]!=roster['score_cases']:
        raise ValueError('The terminal score rows differ from the frozen source plan')
    labels={r['case']['source_trace_sha256']:r for r in rows}
    population=[]; all_main=[]; changed=[]; positives=[]; grade=Counter()
    for row in roster['source_denominator']:
        a=labels.get(row['source_trace_sha256'])
        task=row['task'];cell={'seat':task['seat'],'opponent':task['opponent']}
        points=[0.,0.,0.]
        if a:
            grade[a.get('label','unavailable')]+=1
            if a.get('label')=='positive':
                positives.append(cell)
            val=a.get('statistics',{}).get('factual',{}).get('paired_point',[0.,-1.,1.])
            w=a['case']['source_inclusion_weight']*row['trigger']
            changed.append({**cell,'weight':w,'diff':val})
            points=[v*w for v in val]
        if row['domain']:
            population.append({**cell,'weight':row['domain'],'diff':[x/row['domain'] for x in points]})
        if row['main']:
            all_main.append({**cell,'weight':row['main'],'diff':[x/row['main'] for x in points]})
    effects={'all_eligible':interval(population,FIELDS,'diff','weight'),'actual_changes':interval(changed,FIELDS,'diff','weight'),
             'all_main_descriptive':interval(all_main,FIELDS,'diff','weight')}
    gate=plan['admission']
    good=effect_gates(effects,gate)
    complete=sum(v['complete_worlds'] for r in rows for v in r.get('statistics',{}).values())
    expected=len(rows)*plan['worlds_per_batch']*plan['batches_per_hand']*2
    cover={'robust_sources':len(positives)>=gate['minimum_robust_category_sources'],
           'opponents':len({c['opponent'] for c in positives})>=gate['minimum_opponents'],
           'seats':all(sum(c['seat']==seat for c in positives)>=gate['minimum_each_seat'] for seat in (0,1)),
           'representative':bool(rows) and sum(len(r.get('statistics',{}))==2 for r in rows)/len(rows)>=gate['minimum_representative_scored_coverage'],
           'complete_worlds':bool(expected) and complete/expected>=gate['minimum_terminal_label_coverage']}
    admits=all(good.values()) and all(cover.values())
    file=STUDY/'SCOUT_EVOLVE_TERMINAL_RESULT.json'
    atomic_json(file,{'at':utcnow(),'plan':p['scout_terminal_protocol'],'roster':p['scout_score_roster'],
        'candidate':'Invoke the original Drakloak Recon Directive before completing the same originally selected evolution',
        'coverage':roster['closed_source_count'],'labels':dict(grade),'terminal_pairs':[complete,expected],
        'weighted_terminal_effects':effects,'effect_gates':good,'coverage_gates':cover,'training_admitted':admits,
        'training_steps':0,'holdout_BO3':0,'formal_BO3':0,
        'source_receipts':[r['result'] for r in p['runs'] if r['mode'] in ('scout_source','scout_label')]})
    p['scout_terminal_result']=ref(file)
    s['budget_used']['new_workspace_artifacts_gib']+=file.stat().st_size/GIB
    publish(s,p,'scout_terminal_admitted' if admits else 'scout_terminal_not_admitted',
            'A supported one-component candidate requires a fresh independent action holdout')
    print(p['scout_terminal_result'],dict(grade),good,cover,flush=True)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('mode',choices=('freeze','source','roster','label','review'))
    args=ap.parse_args()
    with exclusive(LOCK):
        state=state_for_study()
        p=state['forward_phases']['DH7']
        if args.mode in ('freeze','roster','review'):
            {'freeze':freeze,'roster':select_roots,'review':review}[args.mode](state,p)
        else:
            run(state,p,args.mode)
