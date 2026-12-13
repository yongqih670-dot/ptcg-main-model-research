"""Preregister, supervise, and adjudicate one public main-action development study."""
import argparse
from collections import Counter
import json
import math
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
from ptcg_lab.io import atomic_json, read_json, utcnow
from ptcg_lab.processes import KillOnCloseJob
from scripts.damage_counter_expansion import ledger
from scripts.decision_opportunity_probe import rank
from scripts.decision_opportunity_review import interval
from scripts.hs4_action_loss_control import authorize
from scripts.hs4_register import AUTONOMY, OWNER, ref, verify
from scripts.hs4_run_local import save
from scripts.looking_prior_control import GIB, JOB_LOCK, LOCK, state_for_study
from scripts.main_action_discovery import STUDY
from scripts.public_action_review import FIELDS, effect_gates

STAGE='DH7'


def publish(state,phase,status,message):
    phase['status']=status
    state.update(current_phase=f'{STAGE}_{status.upper()}',next_action=message)
    save(state)
    current=read_json(AUTONOMY/'latest-continuation.json')
    current[STAGE]=phase
    atomic_json(AUTONOMY/'latest-continuation.json',current)


def load_records(phase,mode):
    rows=[]
    for item in phase['runs']:
        if item['mode']!=mode or 'result' not in item:
            continue
        chunk=read_json(verify(item['result']))
        for proof in chunk['lanes']:
            receipt=read_json(verify(proof))
            rows.extend(ledger(receipt['journal']))
    key='task' if mode=='source' else 'case'
    return sorted(rows,key=(lambda r:r[key]['id']) if mode=='source' else (lambda r:r[key]['slot']))


def freeze(state):
    started=time.monotonic()
    phases=state['forward_phases']
    if STAGE in phases or phases['DH6']['status']!='awaiting_scope_decision':
        raise ValueError('This authorized forward scope must follow the archived DH6 decision')
    prior=phases['DH6']
    parent=read_json(verify(prior['protocol']))
    old=read_json(verify(phases['DH5']['protocol']))
    discovery=STUDY/'PUBLIC_MAIN_DISCOVERY.json'
    evidence=read_json(discovery)
    fixture=STUDY/'HISTORICAL_NATIVE_FIXTURE.json'
    smoke=read_json(fixture)
    if len(evidence['pad_mind_bend_previous_score_anchors'])<2 or not smoke['development_only']:
        raise ValueError('An anchored pair of old controls and native fixture are required')
    observations=evidence['public_opportunity_rows']
    rate=sum(x['eligible']>0 for x in observations)/len(observations)
    if rate<.05:
        raise ValueError('The fixed narrow candidate does not have enough historical exposure for this stage')
    count=16*min(24,max(16,math.ceil(48/(16*rate))))
    cfg=read_json(verify(parent['calibration_protocol']))
    opponents=list(read_json(verify(cfg['official_formal_binding']))['opponents'])
    if len(opponents)!=8:
        raise ValueError('The eight-opponent panel changed')
    task_rows=[(o,s,i) for o in opponents for s in (0,1) for i in range(count//16)]
    random.Random(202612041806).shuffle(task_rows)
    tasks=[{'id':i,'opponent':o,'seat':s,'replicate':r,'mode':'off',
            'matched_slot':870000+i,'policy_seed':202612048100+2*i} for i,(o,s,r) in enumerate(task_rows)]
    dh6=read_json(verify(prior['expansion_binding']))
    excluded=set(dh6['post_pilot_prior_exclusion'])|{r['source_trace_sha256'] for r in observations}
    old_score=read_json(verify(phases['DH4']['blind_binding']))
    files=[*old_score['unchanged_DH3_runtime'],*old_score['runtime'],
        *(ref(ROOT/n) for n in ('scripts/main_action_control.py','scripts/main_action_discovery.py',
            'scripts/main_action_worker.py','ptcg_lab/pad_mind_bend.py','scripts/target_selection_precision.py',
            'scripts/looking_action_worker.py'))]
    runtime=list({r['path']:r for r in files}.values())
    for item in runtime:
        verify(item)
    baseline=dict(state['budget_used'])
    rounds=(count+95)//96+8
    budget=authorize(state,rounds+2,rounds*5400)
    path=STUDY/'PREREGISTRATION.json'
    assert not path.exists()
    atomic_json(path,{'at':utcnow(),'controller':OWNER,'scope_authorization':'授权扩大到这两类以外的高频公开决策，继续推进。以冻结 DH1-off 为基线，先找确实能改变选招、收益可复现的一项。沿用现有训练准入和正式 BO3 门槛，独立留出达标再打正式赛，预算按需调整。',
        'prior_stage':prior['admission_review'],'prior_app_goal_receipt':prior['blocked_receipt'],'discovery':ref(discovery),
        'historical_fixture':ref(fixture),'calibration_protocol':parent['calibration_protocol'],'runtime':runtime,
        'frozen_scope':'Capture a genuine order and action difference, not card selection. At the frozen DH1-off main menu root, when it would play Poké Pad and Mind Bend is offered, force the native legal attack and skip the item. Same frozen visible-only continuation for both actions, same policy memories, engine and opponent. No other change.',
        'source_sampling':'Balanced fresh official complete BO3. Count all competing Pad/Mind Bend prompts even when DH1-off already attacks or plays a third action. Also report all main prompts and unaffected games. Only one triggered root per source, sampled by frozen exogenous task seed. If needed cap at 48 label sources by fixed task-seed rank within seat/opponent groups. Eligible counts and inverse probabilities are retained. No outcomes or simulations determine selection.',
        'historical_BO3_trigger_rate':rate,'fresh_series_count':count,'maximum_score_sources':48,'source_tasks':tasks,
        'excluded_trace_sha256':sorted(excluded),'batches_per_hand':2,'worlds_per_batch':32,
        'world_design':'For fixed actions, evaluate 64 worlds under the actual current hand and 64 under a different compatible hand, split into two independent banks. Current factual hand only in offline conditioning. Future draws remain hidden. Report unavailable worlds and censoring, stratify bootstrap by complete source BO3 and panel cell. No unobserved intermediate results change gates.',
        'gap':.025,'opportunity_admission':old['opportunity_admission'],
        'admission_denominator':'All publicly co-legal Pad/Mind Bend decision prompts, including no change. The broader all-main result remains mandatory for scrutiny, and no simulated prompt gain substitutes for the original full-series strengths gate.',
        'formal_admission':{'after_independent_action_holdout':True,'absolute_gain_minimum':.05,
                            'lower_95_above_zero':True,'both_seats_equal_and_same_panel':True,'full_BO3_per_arm_reference':5600},
        'budget':budget})
    phase={'protocol':ref(path),'baseline_budget_used':baseline,'source_cursor':0,'label_cursor':0,'runs':[]}
    phases[STAGE]=phase
    state['budget_used']['cpu_job_wall_hours']+=(time.monotonic()-started)/3600
    state['budget_used']['new_workspace_artifacts_gib']+=sum(x.stat().st_size for x in (discovery,fixture,path))/GIB
    publish(state,phase,'source_ready','Collect the frozen fresh full BO3 development cohort')
    print(phase['protocol'],count,flush=True)


def bind_labels(state,phase):
    if phase['status']!='source_complete':
        raise ValueError('All scheduled full sources must be durable first')
    plan=read_json(verify(phase['protocol']))
    rows=load_records(phase,'source')
    if [r['task'] for r in rows]!=plan['source_tasks']:
        raise ValueError('Fresh source census is incomplete')
    seen={r['source_trace_sha256'] for r in rows}
    if len(seen)!=len(rows) or seen.intersection(plan['excluded_trace_sha256']):
        raise ValueError('A source repeats a complete BO3')
    triggers=[r for r in rows if r['eligible']]
    groups={}
    for r in triggers:
        task=r['task']
        groups.setdefault((task['seat'],task['opponent']),[]).append(r)
    for pool in groups.values():
        pool.sort(key=lambda r:rank(str(r['task']['policy_seed']),'DH7-label-source',0))
    roster=[]
    for depth in range(max(map(len,groups.values()),default=0)):
        for cell in sorted(groups):
            if len(roster)==plan['maximum_score_sources']:
                break
            if depth<len(groups[cell]):
                (seat,opponent)=cell
                r=groups[cell][depth]
                choice=min(r['roots'],key=lambda x:rank(str(r['task']['policy_seed']),'DH7-one-root-per-source',x['step']))
                roster.append({'task':r['task'],'source':r['source'],'source_trace_sha256':r['source_trace_sha256'],
                               'root':choice,'source_cell':[seat,opponent],'trigger_count':r['eligible'],'slot':len(roster)})
    chosen=Counter(tuple(r['source_cell']) for r in roster)
    for case in roster:
        cell=tuple(case['source_cell'])
        case['source_inclusion_weight']=len(groups[cell])/chosen[cell]
    stats={'fresh_sources':len(rows),'triggered_sources':len(triggers),'eligible_roots':sum(r['eligible'] for r in triggers),
           'later_same_attack':sum(x['same_attack_observed'] for r in triggers for x in r['roots']),
           'all_colegal_pad_attack_prompts':sum(r['competing_pad_or_attack'] for r in rows),
           'all_main_prompts':sum(r['nonforced_other_contexts'].get('0',0) for r in rows)}
    report=STUDY/'FRESH_SOURCE_AND_LABEL_BINDING.json'
    atomic_json(report,{'at':utcnow(),'protocol':phase['protocol'],'source_jobs':[j['result'] for j in phase['runs']],
                        'source_summary':stats,'fixed_native_score_roster':roster})
    phase['binding']=ref(report)
    state['budget_used']['new_workspace_artifacts_gib']+=report.stat().st_size/GIB
    publish(state,phase,'label_ready' if roster else 'label_complete','Run only the originally fixed terminal development score roster')
    print(phase['binding'],stats,'label_sources',len(roster),flush=True)


def chunk(state,phase,mode):
    started=time.monotonic()
    allowed=(mode+'_ready',mode+'_partial')
    if phase['status'] not in allowed:
        raise ValueError('No registered cursor for this mode')
    plan=read_json(verify(phase['protocol']))
    for item in plan['runtime']:
        verify(item)
    limit=5400
    cursor=phase[mode+'_cursor']
    blocked=set(plan['excluded_trace_sha256'])
    roster=plan['source_tasks'] if mode=='source' else read_json(verify(phase['binding']))['fixed_native_score_roster']
    if mode=='source':
        prior=load_records(phase,mode)
        assert len(prior)==cursor
        blocked.update(r['source_trace_sha256'] for r in prior)
    available=psutil.virtual_memory().available/GIB
    if available<9:
        raise OSError('Local working memory under the recorded floor')
    lanes=6 if available>=13 else 4
    block=96 if mode=='source' else lanes
    items=roster[cursor:cursor+block]
    lane_count=min(lanes,len(items))
    budget=authorize(state,1,limit)
    rid=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'_dh7-'+mode+'_'+uuid4().hex[:6]
    out=ROOT/'runs'/rid;out.mkdir()
    job={'run_id':rid,'pid':os.getpid(),'created':psutil.Process().create_time(),'compute_kind':'cpu',
         'job_kind':'DH7_'+mode,'workers':lane_count,'limit_seconds':limit}
    deadline=time.time()+limit
    with JOB_LOCK.open('x',encoding='utf-8') as f:
        json.dump(job,f)
    attempt={'mode':mode,'run_id':rid,'start':cursor,'end':cursor+len(items)}
    phase['runs'].append(attempt)
    atomic_json(out/'REGISTRATION.json',{'at':utcnow(),'identity':job,'protocol':phase['protocol'],
                                        'cursor':cursor,'deadline_unix':deadline,'budget':budget})
    used=state['budget_used']
    used['executed_research_experiments']+=1
    state['research_stage']['regular_raw_runs']+=1
    state.update(active_job=job,active_run_id=rid)
    publish(state,phase,mode+'_active','Monitor only the single owned DH7 bounded job')
    print(job,flush=True)
    guard=KillOnCloseJob()
    workers=[]
    failure=None
    try:
        env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1','CUDA_VISIBLE_DEVICES':'','OMP_NUM_THREADS':'1',
             'MKL_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1'}
        for i in range(lane_count):
            lane=out/f'lane-{i:02d}';lane.mkdir()
            args=lane/'PARAMETERS.json'
            atomic_json(args,{'binding':phase['protocol'],'items':items[i::lane_count],'mode':mode,
                              'deadline':deadline,'excluded':sorted(blocked) if mode=='source' else []})
            with (lane/'stdout.log').open('xb') as stdout,(lane/'stderr.log').open('xb') as stderr:
                proc=subprocess.Popen([sys.executable,'-B',str(ROOT/'scripts/main_action_worker.py'),str(args)],
                                      cwd=ROOT,env=env,stdout=stdout,stderr=stderr)
                workers.append((proc,lane))
                try:
                    guard.assign(proc.pid)
                except BaseException:
                    proc.terminate()
                    proc.wait(timeout=20)
                    raise
            atomic_json(lane/'PROCESS.json',{'pid':proc.pid,'created':psutil.Process(proc.pid).create_time()})
        while any(proc.poll() is None for proc,_ in workers):
            if time.time()>=deadline:
                raise TimeoutError('DH7 registered job exceeded the original hard time')
            if any(proc.poll() not in (None,0) for proc,_ in workers):
                raise RuntimeError('A bounded DH7 worker has exited')
            time.sleep(2)
        receipts=[]
        for i,(proc,lane) in enumerate(workers):
            if proc.returncode:
                raise RuntimeError(f'{lane.name} exited {proc.returncode}')
            receipt=lane/'RESULT.json'
            result=read_json(receipt)
            rows=ledger(result['journal'])
            if [r['task' if mode=='source' else 'case'] for r in rows]!=items[i::lane_count]:
                raise ValueError('Lane returned a different frozen source roster')
            for row in rows:
                if mode=='source':
                    verify(row['source'])
                    trace=row['source_trace_sha256']
                    if trace in blocked:
                        raise ValueError('Repeated full BO3 source reached job merge')
                    blocked.add(trace)
            if result['banks']:
                verify(result['banks'])
            receipts.append(ref(receipt))
        report=out/'CHUNK_RESULT.json'
        atomic_json(report,{'at':utcnow(),'mode':mode,'binding':phase['protocol'],'lanes':receipts,'start':cursor,'end':cursor+len(items)})
        attempt['result']=ref(report)
        phase[mode+'_cursor']=cursor+len(items)
    except Exception as exc:
        failure=str(exc)
    finally:
        guard.close()
        for proc,_ in workers:
            if proc.poll() is None:
                proc.wait(timeout=20)
        spent=time.monotonic()-started
        report=out/'attempts.json'
        atomic_json(report,[{'status':'failed' if failure else 'complete','failure':failure,'counted_execution_seconds':spent}])
        attempt['attempt']=ref(report)
        used['cpu_job_wall_hours']+=spent/3600
        used['new_workspace_artifacts_gib']+=sum(f.stat().st_size for f in out.rglob('*') if f.is_file())/GIB
        if read_json(JOB_LOCK)!=job:
            raise ValueError('DH7 job identity no longer matches its exclusive lease')
        state.update(active_job=None,active_run_id=None,last_run_id=rid)
        tail='failed' if failure else 'complete' if phase[mode+'_cursor']==len(roster) else 'partial'
        publish(state,phase,mode+'_'+tail,'Harvest the verified current cursor before starting another job')
        JOB_LOCK.unlink()
    if failure:
        raise RuntimeError(failure)
    print(attempt,flush=True)


def review(state,phase):
    if phase['status']!='label_complete':
        raise ValueError('All frozen score sources must be sampled first')
    plan=read_json(verify(phase['protocol']))
    binding=read_json(verify(phase['binding']))
    rows=load_records(phase,'source')
    labels=load_records(phase,'label')
    if [x['case'] for x in labels]!=binding['fixed_native_score_roster']:
        raise ValueError('High-precision score roster does not match the freeze')
    label_map={r['case']['source_trace_sha256']:r for r in labels}
    cases=[]
    all_main=[]
    changed=[]
    states=Counter()
    positives=[]
    complete_worlds,total_worlds=0,0
    for row in rows:
        main=row['nonforced_other_contexts'].get('0',0)
        if not main:
            continue
        task=row['task']
        slot={'seat':task['seat'],'opponent':task['opponent']}
        result=label_map.get(row['source_trace_sha256'])
        contribution=[0.,0.,0.]
        if result:
            stats=result.get('statistics',{})
            if result.get('label')=='positive':
                positives.append(slot)
            label=result.get('label','unavailable')
            states[label]+=1
            total_worlds+=128
            complete_worlds+=sum(x['complete_worlds'] for x in stats.values())
            value=stats.get('factual',{}).get('paired_point',[0.,-1.,1.])
            weight=result['case']['source_inclusion_weight']*row['eligible']
            changed.append({**slot,'weight':weight,'diff':value})
            contribution=[x*weight for x in value]
        rivals=row['competing_pad_or_attack']
        if rivals:
            cases.append({**slot,'weight':rivals,'diff':[x/rivals for x in contribution]})
        all_main.append({**slot,'weight':main,'diff':[x/main for x in contribution]})
    effects={'all_eligible':interval(cases,FIELDS,'diff','weight'),'actual_changes':interval(changed,FIELDS,'diff','weight'),
             'all_main_descriptive':interval(all_main,FIELDS,'diff','weight')}
    gates=plan['opportunity_admission']
    results=effect_gates(effects,gates)
    stable={'robust_sources':len(positives)>=gates['minimum_robust_category_sources'],
            'opponents':len({r['opponent'] for r in positives})>=gates['minimum_opponents'],
            'seats':all(sum(r['seat']==seat for r in positives)>=gates['minimum_each_seat'] for seat in (0,1)),
            'representative':bool(labels) and sum(len(x.get('statistics',{}))==2 for x in labels)/len(labels)>=gates['minimum_representative_scored_coverage'],
            'complete_worlds':bool(total_worlds) and complete_worlds/total_worlds>=gates['minimum_terminal_label_coverage']}
    passed=all(results.values()) and all(stable.values())
    final=STUDY/'DEVELOPMENT_RESULT.json'
    outcome={'at':utcnow(),'candidate':'Use Mind Bend instead of playing a legal Poké Pad at the frozen DH1-off root',
        'protocol':phase['protocol'],'source_and_label_binding':phase['binding'],
        'coverage':binding['source_summary'],'score_source_count':len(labels),'score_labels':dict(states),
        'effective_worlds':[complete_worlds,total_worlds],'weighted_terminal_effects':effects,
        'effect_gates':results,'coverage_gates':stable,'one_component_admitted':passed,
        'chunk_receipts':[j['result'] for j in phase['runs']],'training_steps':0,'formal_BO3':0,
        'classification':'admitted_to_candidate_development' if passed else 'specific_hypothesis_not_admitted'}
    atomic_json(final,outcome)
    phase['development']=ref(final)
    state['budget_used']['new_workspace_artifacts_gib']+=final.stat().st_size/GIB
    publish(state,phase,'candidate_development_admitted' if passed else 'hypothesis_not_admitted',
            'Apply independent candidate holdout only to a supported frozen intervention')
    print(phase['development'],outcome['score_labels'],results,stable,flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=('freeze','source','bind-labels','label','review'))
    cli=parser.parse_args()
    with exclusive(LOCK):
        s=state_for_study()
        if cli.mode=='freeze':
            freeze(s)
        else:
            phase=s['forward_phases'][STAGE]
            if cli.mode=='bind-labels':
                bind_labels(s,phase)
            elif cli.mode=='review':
                review(s,phase)
            else:
                chunk(s,phase,cli.mode)
