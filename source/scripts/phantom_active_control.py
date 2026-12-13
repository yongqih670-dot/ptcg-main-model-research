"""Run the fixed public last-color attachment experiment against frozen DH1-off."""
from collections import Counter,defaultdict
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

import numpy as np
import psutil

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json,read_json,utcnow
from ptcg_lab.processes import KillOnCloseJob
from scripts.damage_counter_expansion import ledger
from scripts.decision_opportunity_probe import rank
from scripts.hs4_action_loss_control import authorize
from scripts.hs4_register import AUTONOMY,ref,verify
from scripts.hs4_run_local import save
from scripts.ko_guard_terminal_control import ENDPOINTS,paired,panel_intervals
from scripts.looking_prior_control import GIB,JOB_LOCK,LOCK,state_for_study
from scripts.phantom_energy_diagnostic import STUDY
from scripts.phantom_followup_control import STAGE as PARENT, rows

STAGE='DH6_PHANTOM_ACTIVE_ENERGY'


def publish(state,phase,status,message):
    phase['status']=status
    state.update(current_phase=f'{STAGE}_{status.upper()}',next_action=message)
    save(state)
    path=AUTONOMY/'latest-continuation.json'
    latest=read_json(path)
    latest[STAGE]=phase
    atomic_json(path,latest)


def freeze(state):
    old=state['forward_phases'][PARENT]
    if STAGE in state['forward_phases'] or old['status']!='archived_no_admission':
        raise ValueError('Require the prior independent stop to be archived')
    audit=STUDY/'SIX_NATIVE_REPLAYS.json'
    survey=STUDY/'ACTIVE_ENERGY_OLD_CENSUS.json'
    census=read_json(survey)
    fixture=STUDY/'NATIVE_ATTACH_FIXTURE.json'
    smoke=read_json(fixture)
    verify(smoke['runtime'])
    if census['six_case_replay']!=ref(audit) or len(smoke['worlds'])!=2 or smoke['new_independent_BO3']!=0:
        raise ValueError('Missing the six-pair diagnostic or exact native mechanics evidence')
    for source in census['runtime']:
        verify(source)
    prior=read_json(verify(old['protocol']))
    panel=list(read_json(verify(prior['panel']))['opponents'])
    if len(panel)!=8:
        raise ValueError('The frozen opponent panel must contain exactly eight policies')
    rate=census['counts']['changed_sources']/census['counts']['BO3']
    if rate<=0:
        raise ValueError('No mechanical source evidence for a fresh public hypothesis')
    n=256*min(4,max(2,math.ceil(32/(rate*256))))
    tasks=[]
    for wave in range(n//256):
        cells=[(o,s,i) for o in panel for s in (0,1) for i in range(16*wave,16*(wave+1))]
        random.Random(202612069702+wave).shuffle(cells)
        for opponent,seat,replicate in cells:
            k=len(tasks)
            tasks.append({'id':980000+k,'mode':'off','opponent':opponent,'seat':seat,'replicate':replicate,
                          'matched_slot':980000+k,'policy_seed':202612069300+2*k})
    exclusion=set(prior['excluded_full_BO3'])|{r['source_trace_sha256'] for r in rows(old,'survey')}
    budget_before=dict(state['budget_used'])
    budget=authorize(state,n//256+4,(n//256)*10800+4*7200)
    files=list({r['path']:r for r in [*prior['runtime'],*(ref(ROOT/p) for p in (
        'ptcg_lab/phantom_active_energy.py','ptcg_lab/phantom_reserve_energy.py','scripts/phantom_active_worker.py',
        'scripts/phantom_active_control.py','scripts/phantom_energy_diagnostic.py'))]}.values())
    for r in files:
        verify(r)
    path=STUDY/'PREREGISTRATION.json'
    atomic_json(path,{'at':utcnow(),'parent':old['decision'],'paired_diagnosis':ref(audit),'old_opportunity_census':ref(survey),
        'native_fixture':ref(fixture),'diagnosis':ref(STUDY/'DIAGNOSIS.md'),'calibration':prior['calibration'],
        'panel':prior['panel'],'frozen_DH1_off':state['forward_phases']['DH1']['endpoint'],'runtime':files,
        'hypothesis':'When frozen DH1-off already selects manual Basic Energy, transfer that exact decision to the native legal attachment that completes the final type on the already evolved active Dragapult ex, if the baseline action does not complete it. Prefer keeping the exact hand card. Scope excludes visible sleep and paralysis. No chosen reserve, delayed move, or attachment-order rewrite.',
        'blind_sources':n,'cohort_per_wave':256,'candidate_cap':64,'worlds_per_bank':16,'independent_score_banks':2,
        'sizing':'Four fixed balanced waves, 64 complete sources per opponent-seat cell, based on 17/512 prior visible opportunities and an expected 34 changed sources. Score up to 64 sources, one frozen hash-ranked eligible root per source, with balanced round-robin cells and inverse source/root sampling weights. No addition after opening the cohort.',
        'power_context':'32 paired worlds per source support mechanism and label precision. At the previous 3.32 percent source exposure, even a 95 percent Wilson upper bound near 5 percent leaves little space for the existing full-series target. Unknown terminal worlds count against admission. Scope failure will be retained rather than extending the cohort.',
        'all_opportunity_denominator':'Every selected manual attachment in the fresh complete source BO3 with an already evolved active Dragapult ex exactly one printed type short and neither visibly asleep nor paralyzed. Report the broader all-manual-attachments sensitivity, with zero for unchanged.',
        'pairing':'Retain the existing frozen calibrated native judge. Match initial root, visible legal choices, hidden allocations, RNG reset, opening memories and continuation windows. Candidate choice depends only on the acting player legal root and DH1-off choice. Score with two disjoint 16-world public banks and no factual hidden future. Only root action differs. Record native payment, immediate legal attack and whether Phantom Dive is used this turn or next separately.',
        'gates':prior['gates'],'max_full_series_effect':'A series can differ only after its first real policy change. Use the inherited one-sided 95 percent Hoeffding upper bound on realized exposure. This is a feasibility screen, not a simulated BO3 strength result.',
        'tasks':tasks,'excluded_full_BO3':sorted(exclusion),'budget':budget})
    phase={'protocol':ref(path),'runs':[],'survey_cursor':0,'score_cursor':0,'initial_budget':budget_before}
    state['forward_phases'][STAGE]=phase
    state['budget_used']['new_workspace_artifacts_gib']+=sum(p.stat().st_size for p in STUDY.iterdir() if p.is_file())/GIB
    state['budget_used']['cpu_job_wall_hours']+=smoke['seconds']/3600
    publish(state,phase,'survey_ready','Collect the prescribed fresh complete source BO3')
    print(phase['protocol'],{'old_exposure':rate,'fresh_sources':n,'cap':64},flush=True)
    return phase


def launch(state,phase,mode,assignments,extra,limit):
    started=time.monotonic()
    budget=authorize(state,1,limit)
    deadline=time.time()+limit
    free=psutil.virtual_memory().available/GIB
    if free<8:
        raise OSError('Insufficient protected memory for the new native job')
    width=min(len(assignments),8 if free>=15 else 6 if free>=12 else 4)
    name=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'_phantom-active-'+mode+'_'+uuid4().hex[:6]
    root=ROOT/'runs'/name
    root.mkdir()
    identity={'run_id':name,'pid':os.getpid(),'created':psutil.Process().create_time(),'compute_kind':'cpu',
              'job_kind':'DH6_public_phantom_active_energy_'+mode,'workers':width,'limit_seconds':limit}
    with JOB_LOCK.open('x',encoding='utf-8') as lock:
        json.dump(identity,lock)
    job={'run_id':name,'mode':mode}
    phase['runs'].append(job)
    atomic_json(root/'REGISTRATION.json',{'at':utcnow(),'identity':identity,'deadline':deadline,
                                         'protocol':phase['protocol'],'budget':budget})
    budget_state=state['budget_used']
    budget_state['executed_research_experiments']+=1
    state['research_stage']['regular_raw_runs']+=1
    state.update(active_job=identity,active_run_id=name)
    publish(state,phase,mode+'_active','Wait for owned source or score receipts')
    print(identity,flush=True)
    hold=KillOnCloseJob()
    children=[]
    error=None
    key='tasks' if mode=='survey' else 'cases'
    try:
        env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1','CUDA_VISIBLE_DEVICES':'','OMP_NUM_THREADS':'1',
             'MKL_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1'}
        for i in range(width):
            home=root/f'lane-{i:02d}'
            home.mkdir()
            cfg=home/'PARAMETERS.json'
            subset=assignments[i::width]
            atomic_json(cfg,{'protocol':phase['protocol'],'mode':mode,'deadline':deadline,key:subset,**extra})
            with (home/'stdout.log').open('xb') as so,(home/'stderr.log').open('xb') as se:
                child=subprocess.Popen([sys.executable,'-B',str(ROOT/'scripts/phantom_active_worker.py'),str(cfg)],
                                       cwd=ROOT,env=env,stdout=so,stderr=se)
                children.append((child,home,subset))
                try:
                    hold.assign(child.pid)
                except BaseException:
                    child.terminate()
                    child.wait(timeout=20)
                    raise
            atomic_json(home/'PROCESS.json',{'pid':child.pid,'created':psutil.Process(child.pid).create_time()})
        while any(child.poll() is None for child,_,_ in children):
            if time.time()>=deadline or any(child.poll() not in (None,0) for child,_,_ in children):
                raise RuntimeError('Native child failed or exhausted the hard deadline')
            time.sleep(2)
        reports=[]
        for child,home,subset in children:
            if child.returncode:
                raise RuntimeError(f'{home.name} did not complete')
            result=read_json(home/'RESULT.json')
            actual=ledger(result['journal'])
            field='task' if mode=='survey' else 'case'
            if [r[field] for r in actual]!=subset:
                raise ValueError('Completed native roster differs from schedule')
            reports.append(result)
        dest=root/'RESULT.json'
        atomic_json(dest,{'at':utcnow(),'lanes':reports,'count':len(assignments)})
        job['result']=ref(dest)
        phase[mode+'_cursor']+=len(assignments)
    except Exception as exc:
        error=str(exc)
    finally:
        hold.close()
        for child,_,_ in children:
            if child.poll() is None:
                child.wait(timeout=20)
        elapsed=time.monotonic()-started
        receipt=root/'attempts.json'
        atomic_json(receipt,[{'status':'failed' if error else 'complete','failure':error,'counted_execution_seconds':elapsed}])
        job['attempt']=ref(receipt)
        budget_state['cpu_job_wall_hours']+=elapsed/3600
        budget_state['new_workspace_artifacts_gib']+=sum(p.stat().st_size for p in root.rglob('*') if p.is_file())/GIB
        if read_json(JOB_LOCK)!=identity:
            raise ValueError('Unexpected active job identity')
        state.update(active_job=None,active_run_id=None,last_run_id=name)
        publish(state,phase,mode+'_failed' if error else mode+'_partial','Complete only the fixed registered roster')
        JOB_LOCK.unlink()
    if error:
        raise RuntimeError(error)


def survey(state,phase):
    plan=read_json(verify(phase['protocol']))
    tasks=plan['tasks']
    while phase['survey_cursor']<len(tasks):
        current=sorted(rows(phase,'survey'),key=lambda r:r['task']['id'])
        digests={r['source_trace_sha256'] for r in current}
        size=len(current)
        if size!=phase['survey_cursor'] or len(digests)!=size or digests.intersection(plan['excluded_full_BO3']):
            raise ValueError('Incorrect complete-source ledger')
        launch(state,phase,'survey',tasks[size:size+256],{'already_seen':sorted(digests)},10800)
    sources=sorted(rows(phase,'survey'),key=lambda r:r['task']['id'])
    digests={r['source_trace_sha256'] for r in sources}
    if [r['task'] for r in sources]!=tasks or len(digests)!=len(sources) or digests.intersection(plan['excluded_full_BO3']):
        raise ValueError('Final cohort identity or balance changed')
    publish(state,phase,'survey_complete','Freeze root sample before opening any terminal bank')


def bind_labels(state,phase):
    plan=read_json(verify(phase['protocol']))
    buckets=defaultdict(list)
    seen=rows(phase,'survey')
    for r in seen:
        eligible=r['opportunities']
        if not eligible:
            continue
        task=r['task']
        pick=min(eligible,key=lambda v:rank(str(task['policy_seed']),'phantom-root',v['step']))
        buckets[task['opponent'],task['seat']].append({**{k:r[k] for k in ('task','source','source_trace_sha256')},
            **pick,'roots_changed_in_source':len(eligible)})
    for group in buckets.values():
        group.sort(key=lambda e:rank(str(e['task']['policy_seed']),'phantom-source',0))
    chosen=[]
    for level in range(max(map(len,buckets.values()),default=0)):
        for cell in sorted(buckets):
            if len(chosen)==plan['candidate_cap']:
                break
            if level<len(buckets[cell]):
                chosen.append(buckets[cell][level])
    selected=Counter((r['task']['opponent'],r['task']['seat']) for r in chosen)
    for case in chosen:
        t=case['task']
        key=t['opponent'],t['seat']
        case['weight']=case['roots_changed_in_source']*len(buckets[key])/selected[key]
    out=STUDY/'LABEL_ROSTER.json'
    atomic_json(out,{'at':utcnow(),'protocol':phase['protocol'],'cases':chosen,
                     'fresh_complete_BO3':len(seen),'all_change_sources':sum(map(len,buckets.values())),
                     'all_scope_roots':sum(r['in_scope'] for r in seen),
                     'manual_attachments':sum(r['manual_attach'] for r in seen),'all_terminal_labels_read':0})
    phase['labels']=ref(out)
    state['budget_used']['new_workspace_artifacts_gib']+=out.stat().st_size/GIB
    publish(state,phase,'score_ready','Score the prospectively fixed fresh roots only')
    print(phase['labels'],{'roots':len(chosen),'change_sources':sum(map(len,buckets.values()))},flush=True)


def run_scores(state,phase):
    cases=read_json(verify(phase['labels']))['cases']
    while phase['score_cursor']<len(cases):
        i=phase['score_cursor']
        launch(state,phase,'score',cases[i:i+16],{'label_roster':phase['labels']},7200)
    publish(state,phase,'score_complete','Compute the preregistered readout')


def review(state,phase):
    plan=read_json(verify(phase['protocol']))
    gates=plan['gates']
    sources=rows(phase,'survey')
    actual=rows(phase,'score')
    roster=read_json(verify(phase['labels']))['cases']
    indices={r['task']['id']:i for i,r in enumerate(sources)}
    keys=[(r['task']['opponent'],r['task']['seat']) for r in sources]
    if len(keys)!=len(plan['tasks']) or len(set(Counter(keys).values()))!=1 or len(set(keys))!=16:
        raise ValueError('Unbalanced final official source cohort')
    if sorted((x['case'] for x in actual),key=lambda r:r['task']['id'])!=sorted(roster,key=lambda r:r['task']['id']):
        raise ValueError('Not all registered scored source roots were returned')
    matrix=np.zeros((len(sources),len(ENDPOINTS),4))
    exposure=0
    coverage=Counter()
    for i,row in enumerate(sources):
        changed=len(row['opportunities'])
        exposure+=bool(changed)
        coverage.update(changed=changed,unchanged=row['in_scope']-changed,manual=row['manual_attach'])
        matrix[i,0,3]=changed
        matrix[i,1,3]=row['in_scope']
        matrix[i,2,3]=row['manual_attach']
    details,weak,positives=[],[],[]
    mechanical,total,complete=0,0,0
    mechanism=Counter()
    unsupported=0
    for label in actual:
        case=label['case']
        if label['banks']:
            banks=ledger(label['banks'])
        else:
            unsupported+=1
            banks=[{'pairs':[{'seed':16*bank+i,'arms':{tag:{'terminal':None} for tag in ('base','guarded')}}
                             for i in range(16)]} for bank in (0,1)]
        worlds=[r for b in banks for r in b['pairs']]
        if [len(b['pairs']) for b in banks]!=[16,16] or len({r['seed'] for r in worlds})!=32:
            raise ValueError('Wrong independent seed or pair count')
        for reality in worlds:
            a,b=(reality['arms'][tag] for tag in ('base','guarded'))
            paid=b.get('after_attachment',{}).get('front')==case['alternative']['recipient']
            if paid and 'after_attachment' in a and a['after_attachment']['front'] is None:
                mechanical+=1
                for arm,record in (('base',a),('candidate',b)):
                    for event in ('post_attach_phantom_legal','current_phantom_used','opponent_turn_completed',
                                  'next_phantom_legal','next_phantom_used'):
                        mechanism[f'{arm}_{event}']+=bool(record[event])
                    mechanism[f'{arm}_opponent_prize']+=bool(record['opponent_prize'])
                    mechanism[f'{arm}_known_opponent_prize']+=record['opponent_prize'] is not None
        metric=paired(worlds,'guarded','base')
        halves=[paired(b['pairs'],'guarded','base')['paired_point'][0] for b in banks]
        total+=len(worlds)
        complete+=metric['complete_worlds']
        i=indices[case['task']['id']]
        matrix[i,:3,:3]+=case['weight']*np.array(metric['paired_point'])
        supported=metric['paired_point'][0]>=gates['changed_action_min'] and metric['conservative_95'][0]>0 and min(halves)>0
        item={'task':case['task'],'step':case['step'],'paired':metric,'halves':halves,'robust':supported,
              'action':case['alternative'],'banks':label['banks'],'unavailable':label.get('unavailable')}
        details.append(item)
        if supported: positives.append(case['task'])
        if min(halves)>0: weak.append(case['task'])
    intervals=panel_intervals(matrix,keys) if actual else {}
    hit=intervals.get('guard_vs_base_changed')
    full=intervals.get('guard_vs_base_all')
    seat=Counter(t['seat'] for t in positives)
    n=len(sources)
    upper=min(1.,exposure/n+math.sqrt(math.log(20)/(2*n)))
    evaluated=sum(d['banks'] is not None for d in details)
    decision={'mechanical_pairs':bool(total and mechanical/total>=gates['terminal_completion_floor']),
              'public_coverage':bool(details and evaluated/len(details)>=gates['coverage_floor']),
              'terminal_pair_coverage':bool(total and complete/total>=gates['terminal_completion_floor']),
              'robust_sources':len(positives)>=gates['minimum_robust_positive_sources'] and
                      len({t['opponent'] for t in positives})>=gates['minimum_opponents'] and min(seat[0],seat[1])>=gates['minimum_per_seat'],
              'actual_change_gain':bool(hit and hit['point']>=gates['changed_action_min'] and hit['censoring_inclusive_95'][0]>0),
              'all_candidate_gain':bool(full and full['point']>=gates['all_candidate_opportunities_min'] and full['censoring_inclusive_95'][0]>0),
              'maximum_series_exposure':upper>=gates['formal_bo3_gain_minimum']}
    out=STUDY/'INDEPENDENT_TERMINAL_RESULT.json'
    atomic_json(out,{'at':utcnow(),'protocol':phase['protocol'],'labels':phase['labels'],'complete_source_BO3':n,
        'opponent_seat_balance':sorted([o,s,v] for (o,s),v in Counter(keys).items()),'changed_sources':exposure,
        'first_divergence_upper_95':upper,'roots_by_status':coverage,'score_source_count':len(details),
        'unsupported_scored_roots':unsupported,'scheduled_world_pairs':total,'complete_pairs':complete,
        'exact_payment_pairs':mechanical,'path_counts':mechanism,
        'actual_change_terminal_delta':hit,'all_opportunities_terminal_delta':full,
        'all_manual_attachments_terminal_delta':intervals.get('prize_vs_base_changed'),
        'robust_sources':len(positives),'both_positive_bank_sources':len(weak),'details':details,
        'gates':decision,'admitted':all(decision.values())})
    phase['terminal_result']=ref(out)
    state['budget_used']['new_workspace_artifacts_gib']+=out.stat().st_size/GIB
    publish(state,phase,'independent_admitted' if all(decision.values()) else 'independent_not_admitted','Archive the prespecified independent decision')
    print(phase['terminal_result'],decision,{'change':hit,'all':full,'robust':len(positives)},flush=True)


if __name__=='__main__':
    with exclusive(LOCK):
        state=state_for_study()
        phase=state['forward_phases'].get(STAGE)
        if phase is None:
            phase=freeze(state)
        if phase['status'] in ('survey_ready','survey_partial'):
            survey(state,phase)
        if phase['status']=='survey_complete':
            bind_labels(state,phase)
        if phase['status'] in ('score_ready','score_partial'):
            run_scores(state,phase)
        if phase['status']=='score_complete':
            review(state,phase)
