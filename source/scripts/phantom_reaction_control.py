"""Register and run one public own-front correction on fresh sources."""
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
from scripts.hs4_register import ref,verify
from scripts.ko_guard_terminal_control import ENDPOINTS,paired,panel_intervals
from scripts.looking_prior_control import GIB,JOB_LOCK,LOCK,state_for_study
from scripts.phantom_followup_control import rows
from scripts.phantom_reaction_audit import PARENT, STAGE, STUDY, publish


def freeze(state,phase):
    old=state['forward_phases'][PARENT]
    if phase['status']!='trace_complete' or old['status']!='archived_no_admission':
        raise ValueError('Requires closed old attachment study and exact native reaction audit')
    audit=STUDY/'REACTION_DIAGNOSIS.json'
    development=STUDY/'DEVELOPMENT_CENSUS.json'
    census=read_json(development)
    fixture=STUDY/'NATIVE_ATTACK_FIXTURE.json'
    smoke=read_json(fixture)
    diagnostics=read_json(audit)
    if (diagnostics['trace']!=phase['trace_receipt'] or census['diagnosis']!=ref(audit)
            or len(smoke['worlds'])!=2 or not all(r['mechanical'] for r in smoke['worlds'])):
        raise ValueError('Missing exact trace and the independent native action fixture')
    for source in census['runtime']:
        verify(source)
    prior=read_json(verify(old['protocol']))
    panel=list(read_json(verify(prior['panel']))['opponents'])
    if len(panel)!=8:
        raise ValueError('The frozen opponent panel must contain exactly eight policies')
    rate=census['counts']['change_sources']/census['counts']['sources']
    if rate<=0:
        raise ValueError('No mechanical source evidence for a fresh public hypothesis')
    n=256*min(4,max(2,math.ceil(40/(rate*256))))
    tasks=[]
    for wave in range(n//256):
        cells=[(o,s,i) for o in panel for s in (0,1) for i in range(16*wave,16*(wave+1))]
        random.Random(202612070602+wave).shuffle(cells)
        for opponent,seat,replicate in cells:
            k=len(tasks)
            tasks.append({'id':990000+k,'mode':'off','opponent':opponent,'seat':seat,'replicate':replicate,
                          'matched_slot':990000+k,'policy_seed':202612070100+2*k})
    exclusion=set(prior['excluded_full_BO3'])|{r['source_trace_sha256'] for r in rows(old,'survey')}
    budget=authorize(state,n//256+4,(n//256)*10800+4*7200)
    files=list({r['path']:r for r in [*prior['runtime'],*(ref(ROOT/p) for p in (
        'ptcg_lab/phantom_reaction_rule.py','scripts/phantom_reaction_worker.py','scripts/phantom_reaction_control.py',
        'scripts/phantom_reaction_audit.py','scripts/phantom_reaction_readout.py','scripts/split_ko_trace_worker.py'))]}.values())
    for r in files:
        verify(r)
    path=STUDY/'PREREGISTRATION.json'
    atomic_json(path,{'at':utcnow(),'parent':old['decision'],'old_trace_protocol':phase['protocol'],
        'paired_diagnosis':ref(audit),'old_opportunity_census':ref(development),
        'native_fixture':ref(fixture),'calibration':prior['calibration'],
        'panel':prior['panel'],'frozen_DH1_off':state['forward_phases']['DH1']['endpoint'],'runtime':files,
        'hypothesis':'At a native choose-new-active prompt, when the current opponent has a paid printed attack that can KO the baseline choice, choose a legal replacement that survives the current foe’s paid printed damage, brings at least the same currently funded printed damage against that foe, and gives at most the same prize cards. Prefer the largest surviving margin; preserve the observed baseline elsewhere.',
        'blind_sources':n,'cohort_per_wave':256,'candidate_cap':64,'worlds_per_bank':16,'independent_score_banks':2,
        'sizing':'Fixed 512 to 1024 balanced fresh complete sources aiming for 40 changed sources from the terminal-blind old census. Cap the score roster at 64 independent sources, one preset hash-ranked root per included source, with opponent-seat round robin and inverse selection weighting. No outcome-driven enrollment.',
        'all_opportunity_denominator':'Every choose-new-active native prompt with a legal alternative that matches or exceeds the currently funded printed damage of the baseline selection against the visible active and costs no more prizes. Original selection must have a funded attack. Count unchanged eligible roots as zero. Report all choose-new-active prompts separately.',
        'pairing':'Retain the calibrated native judge, frozen actor, official opponent memory and continuation horizon. Match roots, native legal alternatives, sampled worlds, randomized future draws and budgets. Two disjoint 16-world public banks are independent of selection. Verify new active identities immediately. Measure the next full opponent window after our next playable turn, excluding prizes already pending at an opponent-turn promotion root.',
        'gates':prior['gates'],'max_full_series_effect':'A series can differ only after its first real policy change. Use the inherited one-sided 95 percent Hoeffding upper bound on realized exposure. This is a feasibility screen, not a simulated BO3 strength result.',
        'tasks':tasks,'excluded_full_BO3':sorted(exclusion),'budget':budget})
    phase.update(trace_protocol=phase['protocol'],protocol=ref(path),survey_cursor=0,score_cursor=0)
    state['budget_used']['new_workspace_artifacts_gib']+=sum(p.stat().st_size for p in (path,audit,development,fixture))/GIB
    state['budget_used']['cpu_job_wall_hours']+=(smoke['seconds']+census['seconds'])/3600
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
    name=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'_reaction-'+mode+'_'+uuid4().hex[:6]
    root=ROOT/'runs'/name
    root.mkdir()
    identity={'run_id':name,'pid':os.getpid(),'created':psutil.Process().create_time(),'compute_kind':'cpu',
              'job_kind':'DH6_public_own_front_survival_'+mode,'workers':width,'limit_seconds':limit}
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
                child=subprocess.Popen([sys.executable,'-B',str(ROOT/'scripts/phantom_reaction_worker.py'),str(cfg)],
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
                     'promotion_prompts':sum(r['family_count'] for r in seen),'all_terminal_labels_read':0})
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
        coverage.update(changed=changed,unchanged=row['in_scope']-changed,promotions=row['family_count'])
        matrix[i,0,3]=changed
        matrix[i,1,3]=row['in_scope']
        matrix[i,2,3]=row['family_count']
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
            mechanical+=bool(reality.get('mechanical'))
            if 'opponent_prizes' in a and 'opponent_prizes' in b:
                for arm,record in (('base',a),('candidate',b)):
                    for event in ('promoted_KO_in_reply','first_upcoming_own_attack','opponent_used_counter_against_promoted'):
                        mechanism[f'{arm}_{event}']+=bool(record[event])
                    mechanism[f'{arm}_opponent_prize']+=bool(record['opponent_prize'])
                    mechanism[f'{arm}_opponent_prize_cards']+=record['opponent_prizes']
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
        'confirmed_native_new_active_pairs':mechanical,'path_counts':mechanism,
        'actual_change_terminal_delta':hit,'all_opportunities_terminal_delta':full,
        'all_promotions_terminal_delta':intervals.get('prize_vs_base_changed'),
        'robust_sources':len(positives),'both_positive_bank_sources':len(weak),'details':details,
        'gates':decision,'admitted':all(decision.values())})
    phase['terminal_result']=ref(out)
    state['budget_used']['new_workspace_artifacts_gib']+=out.stat().st_size/GIB
    publish(state,phase,'independent_admitted' if all(decision.values()) else 'independent_not_admitted','Archive the prespecified independent decision')
    print(phase['terminal_result'],decision,{'change':hit,'all':full,'robust':len(positives)},flush=True)


if __name__=='__main__':
    with exclusive(LOCK):
        state=state_for_study()
        phase=state['forward_phases'][STAGE]
        if phase['status']=='trace_complete':
            freeze(state,phase)
        if phase['status'] in ('survey_ready','survey_partial'):
            survey(state,phase)
        if phase['status']=='survey_complete':
            bind_labels(state,phase)
        if phase['status'] in ('score_ready','score_partial'):
            run_scores(state,phase)
        if phase['status']=='score_complete':
            review(state,phase)
