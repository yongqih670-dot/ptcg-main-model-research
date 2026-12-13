"""Sole local controller for matched HS2 WDL and independent action ranking."""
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
from scripts.hs2_hand_outcome_data import STAGE, STUDY
from scripts.hs4_action_loss_control import authorize
from scripts.hs4_register import AUTONOMY, OWNER, ref, verify
from scripts.hs4_run_local import save
from scripts.looking_prior_control import GIB, JOB_LOCK, LOCK, state_for_study

CREATED=1796549921


def publish(state,phase,status,next_action):
    phase['status']=status
    state.update(current_phase=f'{STAGE}_{status.upper()}',next_action=next_action)
    save(state)
    path=AUTONOMY/'latest-continuation.json'
    index=read_json(path)
    index[STAGE]=phase
    atomic_json(path,index)


def freeze(state):
    inv=STUDY/'SOURCE_INVENTORY.json'
    inventory=read_json(inv)
    reaction=state['forward_phases']['DH6_PHANTOM_REACTION']
    assert reaction['status']=='archived_no_admission'
    verify(reaction['decision'])
    verify(inventory['historical_selected_large'])
    assert len(inventory['pre_alignment_untouched_zip_member_pool'])==3330
    previous=read_json(verify(state['forward_phases']['DH6_PHANTOM_ACTIVE_ENERGY']['protocol']))
    verify(previous['calibration'])
    baseline=dict(state['budget_used'])
    budget=authorize(state,8,11*3600)
    protocol=STUDY/'PREREGISTRATION.json'
    atomic_json(protocol,{'at':utcnow(),'goal':{'created':CREATED,'thread_id':OWNER},'inventory':ref(inv),
      'baseline_checkpoint':inventory['historical_selected_large'],'previous_project_closure':reaction['decision'],
      'calibration':previous['calibration'],'official_sorting_panel':previous['panel'],
      'sorting_exclusion_parent':state['forward_phases']['DH6_PHANTOM_ACTIVE_ENERGY']['protocol'],
      'feature_runtime':[ref(ROOT/name) for name in ('ptcg_lab/hs2_features.py','ptcg_lab/hs2_model.py',
          'ptcg_lab/hs2_predictor.py','ptcg_lab/hs1_replay_labels.py','ptcg_lab/hs2_hand_outcome.py',
          'scripts/hs2_hand_outcome_data.py','scripts/hs2_hand_outcome_features.py')],
      'prediction':{'historical_matched_train':3072,'historical_development':192,'seeds':[20261206081,20261206082],
        'epochs':3,'complete_BO3_per_batch':16,'adamw_lr':.0008,'weight_decay':.01,
        'floor_training_series':2944,'floor_development_series':176,'precision':'CPU float32',
        'architecture':'Frozen selected-large HS2 encode_state; identical independently cloned old WDL head plus new, same-shaped bias-free 80/48 hand count encoder and residual WDL layers. Truth uses log(1+count) per card ID; off receives exact zeros. The original model is descriptive only.',
        'loss':'Only 3-class cross entropy loss/draw/win from current acting player. Each complete BO3 contributes unit sum, split equally over games, both physical actors and available early/mid/late windows. At most two fixed hash-sampled decisions per populated window, inclusion recorded. Stages are turns 1-4, 5-10, 11+.',
        'endpoint':'Use the sole endpoint after 3 epochs for each paired seed with identical per-epoch source order, no validation checkpoint selection. Primary estimate compares seed-ensemble probabilities; report paired seed results too.',
        'blind_selection':'Use previously unopened official raw remainder on Nov 13–15, isolated from every bound HS1/HS2 ID and trajectory plus top-score audit and the two sorting cohorts. Freeze sample jointly with models after development. Equal date counts, whole-source attempts, fixed hash ordering. No use of outcomes for enrolment.',
        'precision_rule':{'absolute_useful_Brier':.005,'target_95_halfwidth':.005,'min_qualified_target':800,
           'max_qualified_target':1500,'pre_fixed_attempt_reserve_pct':10,'min_eligible_fraction':.85,
           'planning_sd':'observed paired whole-BO3 SD on historical development; round fixed target up to date multiple'},
        'metrics':['three-class summed Brier: off minus truth','log-loss: off minus truth','accuracy','win calibration',
                   'stage, physical actor, first player, hand size, unknown card IDs and opponent subgroups'],
        'comparison':'One-sided decision claims only through the two-sided 95% interval. Useful improvement if lower bound >= .005. Rule out useful improvement if upper bound < .005. Otherwise inconclusive about useful magnitude. Show sign and 95% interval separately.',
        'bootstrap':{'n':20000,'seed':20261206107,'unit':'complete BO3 within date strata'}},
      'sorting':{'scope':'Fixed legal hand Basic Energy attachments that place the same card on distinct eligible own targets. Retain a neutral stage and a predefined development smoke prior to fresh unblinding. One root per BO3 within this family. This experiment is deliberately narrow.',
        'mapping':'Mean root-actor WDL utility after exactly one native hand-neutral action at the next same-actor prompt; terminal utility exact. Frozen heads and fixed equal world counts. Blank uses public prior only. Truth condition injects only the selected current multiset into worlds. A change of acting seat or possible opponent hand change makes the comparison unresolved.',
        'design':'64 balanced fresh complete BO3 (8 opponents × 2 physical seats × 4) reserved, independent from prediction replays. Actual current plus another distinct prior-compatible current hand when supported. Separate candidate, model and terminal streams. Preset 4 model worlds per arm/hand and two independent 4-world terminal banks per hand. Score every candidate in the same sampled terminal worlds.',
        'scores':'Terminal game utility 0/.5/1 with original DH1-off and frozen official opponents in the calibrated window; old fixed continuation beyond window. Preserve unsupported and censored outcomes. Report only differences with same candidates and same terminal worlds, blind result regardless of WDL result.'},
      'budget':budget})
    phase={'protocol':ref(protocol),'inventory':ref(inv),'runs':[],'initial_budget':baseline,
           'goal_created':CREATED}
    state['forward_phases'][STAGE]=phase
    state['budget_used']['new_workspace_artifacts_gib']+=(protocol.stat().st_size+inv.stat().st_size)/GIB
    publish(state,phase,'features_ready','Build the shared historical HS2 WDL feature cache')
    print(phase['protocol'],flush=True)
    return phase


def launch(state,phase,mode,assignments,script,limit,extras=None,width=None,*,publisher=publish):
    started=time.monotonic()
    free=psutil.virtual_memory().available/GIB
    if free<8:
        raise OSError('Shared host memory below the native research worker floor')
    if width is None:
        width=8 if free>=15 else 6 if free>=12 else 4
    width=min(len(assignments),width)
    allowed=authorize(state,1,limit)
    name=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+'_hs2-wdl-'+mode+'_'+uuid4().hex[:6]
    folder=ROOT/'runs'/name
    folder.mkdir()
    deadline=time.time()+limit
    identity={'run_id':name,'pid':os.getpid(),'created':psutil.Process().create_time(),'compute_kind':'cpu',
              'job_kind':phase.get('stage_identity',STAGE)+'_'+mode,'workers':width,'limit_seconds':limit}
    with JOB_LOCK.open('x',encoding='utf-8') as stream:
        json.dump(identity,stream)
    job={'mode':mode,'run_id':name}
    phase['runs'].append(job)
    atomic_json(folder/'REGISTRATION.json',{'identity':identity,'deadline':deadline,'budget':allowed,
                                           'protocol':phase['protocol']})
    used=state['budget_used']
    used['executed_research_experiments']+=1
    state['research_stage']['regular_raw_runs']+=1
    state.update(active_job=identity,active_run_id=name)
    publisher(state,phase,mode+'_active','Monitor the owned matched comparison')
    print(identity,flush=True)
    guard=KillOnCloseJob()
    lanes=[]
    failure=None
    try:
        env={**os.environ,'OMP_NUM_THREADS':'1','MKL_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1',
             'PYTHONDONTWRITEBYTECODE':'1','CUDA_VISIBLE_DEVICES':''}
        for lane in range(width):
            out=folder/f'lane-{lane:02d}'
            out.mkdir()
            cfg=out/'PARAMETERS.json'
            subset=assignments[lane::width]
            atomic_json(cfg,{'protocol':phase['protocol'],'mode':mode,'deadline':deadline,
                            'assignments':subset,**(extras or {})})
            with (out/'stdout.log').open('xb') as stdout,(out/'stderr.log').open('xb') as stderr:
                child=subprocess.Popen([sys.executable,'-B',str(ROOT/script),str(cfg)],cwd=ROOT,env=env,
                                       stdout=stdout,stderr=stderr)
                lanes.append((child,out,subset))
                try:
                    guard.assign(child.pid)
                except BaseException:
                    child.terminate()
                    child.wait(timeout=20)
                    raise
            atomic_json(out/'PROCESS.json',{'pid':child.pid,'created':psutil.Process(child.pid).create_time()})
        while any(p.poll() is None for p,_,_ in lanes):
            if time.time()>=deadline or any(p.poll() not in (None,0) for p,_,_ in lanes):
                raise RuntimeError('A research lane failed or exhausted its reserved hard limit')
            time.sleep(2)
        if any(p.returncode for p,_,_ in lanes):
            raise RuntimeError('A research lane exited nonzero')
        results=[ref(out/'RESULT.json') for _,out,_ in lanes]
        if any(read_json(verify(item))['attempted']!=len(items)
               for item,(_,_,items) in zip(results,lanes,strict=True)):
            raise ValueError('The registered source assignments are incomplete')
        result=folder/'RESULT.json'
        atomic_json(result,{'at':utcnow(),'lanes':results,'assigned':len(assignments),'mode':mode})
        job['result']=phase[mode]=ref(result)
    except Exception as exc:
        failure=str(exc)
    finally:
        guard.close()
        for child,_,_ in lanes:
            if child.poll() is None:
                child.wait(timeout=20)
        elapsed=time.monotonic()-started
        fee=folder/'attempts.json'
        atomic_json(fee,[{'status':'failed' if failure else 'complete','failure':failure,'wall_seconds':elapsed}])
        job['attempt']=ref(fee)
        used['cpu_job_wall_hours']+=elapsed/3600
        used['new_workspace_artifacts_gib']+=sum(p.stat().st_size for p in folder.rglob('*') if p.is_file())/GIB
        if read_json(JOB_LOCK)!=identity:
            raise ValueError('Owned WDL job lease changed')
        state.update(active_job=None,active_run_id=None,last_run_id=name)
        publisher(state,phase,mode+('_failed' if failure else '_complete'),'Verify the complete owned result before the next phase')
        JOB_LOCK.unlink()
    if failure:
        raise RuntimeError(failure)
    print(phase[mode],flush=True)
    return phase[mode]


def control(job):
    with exclusive(LOCK):
        state=state_for_study()
        phase=state['forward_phases'].get(STAGE) or freeze(state)
        if job=='features' and phase['status'] in ('features_ready','features_failed'):
            inventory=read_json(verify(phase['inventory']))
            pairs=[(part,s) for part in ('train','validation') for s in inventory['same_rows_to_both_arms'][part]]
            assignments=[{'part':part,'source':s,'order':i} for i,(part,s) in enumerate(pairs)]
            launch(state,phase,job,assignments,'scripts/hs2_hand_outcome_features.py',10800)
        elif job=='features':
            print(phase['status'],flush=True)
        else:
            raise ValueError(job)


if __name__=='__main__':
    control(sys.argv[1])
