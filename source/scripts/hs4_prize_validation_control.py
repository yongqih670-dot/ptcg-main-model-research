"""Freeze planning, then execute unopened independent source and scoring blocks."""
import argparse
from collections import Counter
from math import ceil
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time
from uuid import uuid4

import psutil

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json,read_json,utcnow
from ptcg_lab.processes import KillOnCloseJob
from scripts.hs4_attack_follow_report import read_rows
from scripts.hs4_prize_reply_control import STUDY,load,publish
from scripts.hs4_prize_validation_report import evaluate,gates,size_plan
from scripts.hs4_register import AUTONOMY,ref,verify
from scripts.hs4_run_local import save
from scripts.hs4_value_control import JOB_LOCK,LOCK

VALIDATOR='scripts/hs4_prize_reply_validation.py'
SOURCE='scripts/hs4_prize_validation_source.py'
STATISTICS='scripts/hs4_prize_validation_report.py'


def budget_values(state,seconds,raw,disk_bytes=0):
    policy=read_json(AUTONOMY/'policy.json'); cap=policy['budget']; used=state['budget_used']
    protected=policy['stopping']['new_raw_research_runs_reserved_final']; final=cap['cpu_job_wall_hours_reserved_final']
    keys=('cpu_job_wall_hours_max','executed_research_experiments_max','new_workspace_artifacts_gib_max')
    previous={key:cap[key] for key in keys}
    cap['cpu_job_wall_hours_max']=max(previous[keys[0]],ceil((used['cpu_job_wall_hours']+final+seconds/3600+.3)*100)/100)
    cap['executed_research_experiments_max']=max(previous[keys[1]],used['executed_research_experiments']+raw+protected)
    cap['new_workspace_artifacts_gib_max']=max(previous[keys[2]],ceil(used['new_workspace_artifacts_gib']+disk_bytes/2**30+1))
    return policy,previous,{key:cap[key] for key in keys}


def register_planning():
    began=time.monotonic()
    with exclusive(LOCK):
        state,phase=load()
        if phase['status']!='independent_preparation':
            raise ValueError('The same-world component development needs to pass admission')
        audit=read_json(verify(phase['protocol'])); m=read_json(verify(phase['component_development']))
        if not m['admitted_to_independent_preparation']:
            raise ValueError('Configured component criteria were not met')
        for item in read_json(verify(phase['component_protocol']))['runtime']:
            verify(item)
        continuation=read_json(verify(audit['continuity_protocol']))
        path=STUDY/'INDEPENDENT_RUNIN_PROTOCOL.json'; limit=4200
        search={'worlds':8,'minimum_selection_pairs':14,'minimum_selection_each_judge':6,'minimum_leaf_edge':.025,
                'terminal_step_limit':continuation['native']['terminal_step_limit'],'terminal_turn_limit':continuation['native']['terminal_turn_limit'],
                'action_limit':192,'rng':{'calibration':20261125981,'selection':20261125982,'terminal':20261125983}}
        gates_config={'minimum_calibration_sources':100,'minimum_calibration_per_seat':20,'max_absolute_bias':.15,
                     'minimum_changed_sources':30,'minimum_changed_per_seat':8,'minimum_changed_opponents':4,
                     'minimum_terminal_coverage':.80,'min_changed_terminal_gain':.025}
        policy,old,new=budget_values(state,limit,1)
        atomic_json(path,{'at':utcnow(),'audit_protocol':phase['protocol'],'component':phase['component_protocol'],
            'development':phase['component_development'],'development_folds':[0,1],'source_BO3':1536,'fold_seed':20261125980,
            'search':search,'thresholds':gates_config,'bootstrap':{'bootstrap':20000,'seed':20261125987},
            'design':'Run in on the already opened, fixed selection folds 0–1 only to estimate case rate, variance, and exact cost. '
                     'No tuning. The sole change in candidate selection is the retreat-attack responder; two fixed judges, paired public '
                     'worlds, frozen A defender choices, same predictor and edge cutoff. Retain A on incomplete or low-edge search. '
                     'After choosing, separately score both actions in a common independent paired terminal bank under both frozen original judges. '
                     'Compare new search to both frozen A and the search without the repair. Calibration uses A’s factual root arm, '
                     'with an independent proposal bank and matched repayment horizon. RNG keys use visible actor root SHA and independent domain seeds.',
            'formal_if_passed':'Both endpoints must pass. Then compare plausible whole-series effect to +5 points and preregister balanced powered official BO3.',
            'runtime':[ref(ROOT/f) for f in (VALIDATOR,STATISTICS,'scripts/hs4_attack_continuity_worker.py',
                'ptcg_lab/hs4_prize_response.py','scripts/hs4_prize_reply_component.py','ptcg_lab/hs3_hand_reset.py')],
            'hard_seconds':limit,'budget_before':old,'budget_after':new})
        atomic_json(AUTONOMY/'policy.json',policy)
        phase.update(status='planning_admitted',planning_protocol=ref(path))
        publish(state,'planning_admitted','Run the fixed validation design on old folds for cost and source power',began,(path,))
        print(json.dumps({'planning':phase['planning_protocol'],'science_scope':'old BO3 only'}),flush=True)


def dispatch(mode):
    began=time.monotonic()
    with exclusive(LOCK):
        state,phase=load()
        if phase['status']!=mode+'_admitted':
            raise ValueError('Expected a registered work unit')
        is_planning=mode=='planning'; prereg=phase['planning_protocol' if is_planning else 'blind_protocol']
        contract=read_json(verify(prereg))
        for file in contract['runtime']:
            verify(file)
        index=0 if is_planning else phase.get(mode+'_next',0)
        block=None if is_planning else contract['source_orders'][index]
        limit=contract['hard_seconds'] if is_planning else read_json(verify(block))[mode+'_seconds']
        policy=read_json(AUTONOMY/'policy.json'); cap=policy['budget']; used=state['budget_used']
        disk=2**30 if is_planning else read_json(verify(block))['estimated_bytes']
        if (used['cpu_job_wall_hours']+limit/3600>cap['cpu_job_wall_hours_max']-cap['cpu_job_wall_hours_reserved_final']
                or used['executed_research_experiments']+1>cap['executed_research_experiments_max']-policy['stopping']['new_raw_research_runs_reserved_final']
                or shutil.disk_usage(ROOT).free<(20*2**30+disk)
                or used['new_workspace_artifacts_gib']+disk/2**30>cap['new_workspace_artifacts_gib_max']):
            raise ValueError('Immutable block exceeds remaining protected budget')
        rid=time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())+f'_hs4-prize-reply-{mode}-{index}_'+uuid4().hex[:6]
        run=ROOT/'runs'/rid; run.mkdir(); deadline=time.time()+limit
        params=run/'PARAMETERS.json'
        atomic_json(params,{'validation_protocol':prereg,'mode':mode,'deadline_unix':deadline,'block':block,
                            'source_blocks':([phase['source_metrics'][index]] if mode=='blind-pairs' else [])})
        identity={'run_id':rid,'pid':psutil.Process().pid,'created':psutil.Process().create_time(),
                  'job_kind':f'HS4_prize_reply_{mode}','compute_kind':'cpu','limit_seconds':limit,'block_index':index}
        with JOB_LOCK.open('x',encoding='utf-8') as stream:
            json.dump(identity,stream)
        atomic_json(run/'REGISTRATION.json',{'at':utcnow(),'identity':identity,'parameters':ref(params),'ordinary_research_raw':True})
        phase.update(status=mode+'_active')
        phase['runs'].setdefault(mode,[]).append(rid); used['executed_research_experiments']+=1
        state['research_stage']['regular_raw_runs']+=1
        state.update(active_job=identity,active_run_id=rid,current_phase='HS4_PRIZE_REPLY_'+mode.upper()+'_ACTIVE',
                     next_action='Monitor this exact serialized independent block')
        save(state); print(json.dumps(identity),flush=True)
        guard=KillOnCloseJob(); error=None; pid=None
        try:
            with (run/'worker-stdout.log').open('wb') as stdout,(run/'worker-stderr.log').open('wb') as stderr:
                child=subprocess.Popen([sys.executable,str(ROOT/(SOURCE if mode=='blind-source' else VALIDATOR)),str(params)],
                                       cwd=ROOT,stdout=stdout,stderr=stderr)
                pid=child.pid
                try:
                    guard.assign(pid)
                except BaseException:
                    child.terminate(); child.wait(timeout=20); raise
                try:
                    if child.wait(timeout=max(1,deadline-time.time())):
                        error=f'{mode} worker exited {child.returncode}'
                except subprocess.TimeoutExpired:
                    guard.close(); child.wait(timeout=30); error=f'{mode} reached immutable deadline'
        except Exception as exc:
            error=str(exc)
        finally:
            guard.close()
        attempt=run/'attempts.json'
        atomic_json(attempt,[{'attempt':1,'status':'failed' if error else 'complete','worker_pid':pid,
                            'counted_execution_seconds':time.monotonic()-began,'GPU_seconds':0,'error':error}])
        if read_json(JOB_LOCK)!=identity:
            raise ValueError('Registered job identity changed during execution')
        used['new_workspace_artifacts_gib']+=sum(f.stat().st_size for f in run.rglob('*') if f.is_file())/2**30
        phase.setdefault(mode+'_attempts',[]).append(ref(attempt))
        stage=mode+'_failed'
        if not error:
            out=ref(run/'METRICS_INDEX.json'); m=read_json(verify(out))
            if (m['protocol']!=prereg or not m['complete'] or m['mode']!=mode
                    or m['source_BO3']!=(contract['source_BO3'] if is_planning else read_json(verify(block))['source_BO3'])):
                raise ValueError('Validation does not prove the registered block size')
            if is_planning:
                stage='planning_archived'; phase['planning_metrics']=out
            elif mode=='blind-source':
                phase.setdefault('source_metrics',[]).append({'cohort':m['cohort'],'metrics':out})
                stage='blind-pairs_admitted' if index+1==phase['active_blind_block_end'] else 'blind-source_admitted'
                phase[mode+'_next']=index+1
            else:
                phase.setdefault('blind_pair_metrics',[]).append(out)
                stage='blind_complete_unopened' if index+1==phase['active_blind_block_end'] else 'blind-pairs_admitted'
                phase[mode+'_next']=index+1
        phase['status']=stage
        if error:
            phase['failure']=error
        state.update(active_job=None,active_run_id=None,last_run_id=rid)
        publish(state,stage,'Continue the frozen blocks or report the primary gates only after the last block',began)
        JOB_LOCK.unlink()
        if error:
            raise RuntimeError(error)
        print(json.dumps({'mode':mode,'exited':stage,'metrics':out}),flush=True)


def freeze_blind():
    began=time.monotonic()
    with exclusive(LOCK):
        state,phase=load()
        if phase['status']!='planning_archived':
            raise ValueError('The fixed development run-in must be complete')
        dev=read_json(verify(phase['planning_protocol'])); audit=read_json(verify(phase['protocol']))
        cont=read_json(verify(audit['continuity_protocol'])); roster=read_json(verify(cont['source_roster']))
        m=read_json(verify(phase['planning_metrics'])); rows=read_rows(m['journal']); census=read_rows(m['census'])
        result=evaluate(rows,census,roster,dev)
        original=read_json(verify(cont['development_schedule']))
        old_stage=state['forward_phases']['HS4']['attackcontinuity']
        past_cost=[]
        for source in old_stage['extra_sources']:
            recovery=read_json(verify(source['metrics']))
            past_cost.append(verify(recovery['source_archive']).stat().st_size/recovery['source_BO3'])
        bytes_per_source=ceil(max(past_cost)*3.6)
        max_storage=(shutil.disk_usage(ROOT).free-22*2**30)//bytes_per_source
        plan=size_plan(result,read_json(verify(phase['component_development'])),max_storage)
        stats=STUDY/'INDEPENDENT_RUNIN_RESULTS.json'
        atomic_json(stats,{'at':utcnow(),'protocol':phase['planning_protocol'],'run':phase['planning_metrics'],
            'power_plan':plan,'physical_free_bytes':shutil.disk_usage(ROOT).free,'bytes_per_new_source_budget':bytes_per_source,
            'result':result,'fresh_independent_BO3_opened':0})
        phase['planning_result']=ref(stats)
        if not plan['plan_viable']:
            phase['status']='independent_not_feasible'
            publish(state,phase['status'],'Archive insufficient support or physical capacity for the paired independent result',began,(stats,))
            print(json.dumps(plan),flush=True)
            return
        sources=plan['fixed_sources']; exclusions=STUDY/'INDEPENDENT_EXCLUSION_INDEX.json'
        known=set(read_json(verify(cont['historical_exclusions']))['keys'])
        for r in read_rows(audit['previous_census']):
            known.update((r['source_SHA256'],r['public_trajectory_SHA256']))
        atomic_json(exclusions,{'at':utcnow(),'whole_source_and_trajectory_sha256':sorted(known)})
        files=[stats,exclusions]; orders=[]; stage_costs=[]
        attempt=read_json(verify(phase['planning_attempts'][-1]))[0]
        source_time=max(old_stage['source_cost_seconds']/2048,
                        read_json(verify(old_stage['expand_attempt']))[0]['counted_execution_seconds']/1024)
        for i,offset in enumerate(range(0,sources,1024),1):
            amount=min(1024,sources-offset); schedule=STUDY/f'BLIND_BLOCK_{i:03d}_SCHEDULE.json'
            order=STUDY/f'BLIND_BLOCK_{i:03d}_ORDER.json'
            atomic_json(schedule,{**original,'at':utcnow(),'policy_seed':20261126000+i,'source_BO3':amount,
                                  'opponents':[{**x,'BO3':amount//8} for x in original['opponents']]})
            source_limit=ceil(1.3*source_time*amount)+850
            pair_limit=ceil(1.55*attempt['counted_execution_seconds']*amount/len(census))+1050
            atomic_json(order,{'at':utcnow(),'ordinal':i,'cohort':f'independent-{i:03d}','source_BO3':amount,
                'schedule':ref(schedule),'blind-source_seconds':source_limit,'blind-pairs_seconds':pair_limit,
                'estimated_bytes':amount*bytes_per_source+2**26,'transport_retries_max':8})
            files.extend((schedule,order)); orders.append(ref(order))
            stage_costs.append((source_limit+pair_limit,amount*bytes_per_source+2**26))
        dst=STUDY/'BLIND_PREREGISTRATION.json'
        extra_runtime=[ref(ROOT/f) for f in (SOURCE,'scripts/hs4_attack_continuity_recover_source.py','ptcg_lab/evaluate.py')]
        early=plan['first_joint_readout_sources']; first_blocks=ceil(early/1024)
        first_seconds=sum(x[0] for x in stage_costs[:first_blocks])
        first_disk=sum(x[1] for x in stage_costs[:first_blocks])+2**30
        policy,old,new=budget_values(state,first_seconds,first_blocks*2,first_disk)
        atomic_json(dst,{**dev,'at':utcnow(),'development_power':phase['planning_result'],'source_BO3':sources,
            'first_joint_readout_sources':early,'first_joint_readout_blocks':first_blocks,
            'blind_comparison_constant':plan['constant'],'baseline_constant_offset':plan['constant_offset_from_development'],
            'preexisting_hashes':ref(exclusions),'source_orders':orders,'budget_before':old,'budget_after':new,
            'budget_applies_to':'The first joint readout only. The already frozen tail gets a prospective allocation only if the futility gate does not stop.',
            'runtime':[*dev['runtime'],*extra_runtime],
            'stopping':'Each fixed stage completes before its outcomes are opened. One preplanned early negative decision is permitted only '
                'if the entire 95 percent source-cluster calibration-bias interval lies outside ±15 points with sufficient source coverage. '
                'Both endpoints are still computed. No early positive decision and no sample additions for sign or significance. '
                'If the interval overlaps the allowed range, execute the rest of the already frozen plan.'})
        atomic_json(AUTONOMY/'policy.json',policy)
        phase.update(status='blind-source_admitted',blind_protocol=ref(dst),active_blind_block_end=first_blocks)
        publish(state,phase['status'],'Begin the fresh locked complete series blocks without outcome inspection',began,(*files,dst))
        print(json.dumps({'blind':phase['blind_protocol'],'sources':sources,'blocks':len(orders),'power_plan':plan}),flush=True)


def score_blind():
    started=time.monotonic()
    with exclusive(LOCK):
        state,phase=load()
        if phase['status']!='blind_complete_unopened':
            raise ValueError('All preregistered paired independent blocks must close before opening results')
        cfg=read_json(verify(phase['blind_protocol'])); diagnostic=read_json(verify(phase['protocol']))
        cont=read_json(verify(diagnostic['continuity_protocol'])); roster=read_json(verify(cont['source_roster']))
        census=[]; rows=[]
        for unit in phase['blind_pair_metrics']:
            r=read_json(verify(unit)); census.extend(read_rows(r['census'])); rows.extend(read_rows(r['journal']))
        stage_limit=phase['active_blind_block_end']; interim=stage_limit<len(cfg['source_orders'])
        want=cfg['first_joint_readout_sources'] if interim else cfg['source_BO3']
        if (len(census)!=want or len({r['source_SHA256'] for r in census})!=len(census)
                or len({r['public_trajectory_SHA256'] for r in census})!=len(census)
                or [r['source_SHA256'] for r in census if r['selected']]!=[r['source_SHA256'] for r in rows]):
            raise ValueError('Independent joint blocks do not have the frozen disjoint whole-source support')
        result=evaluate(rows,census,roster,cfg); checks=gates(result,cfg['thresholds'])
        ci=result['calibration'].get('corrected/bias',{}).get('CI95'); margin=cfg['thresholds']['max_absolute_bias']
        futile=bool(checks['calibration']['whole_source_coverage'] and ci and (ci[1]<-margin or ci[0]>margin))
        if interim and not futile:
            tail=[read_json(verify(item)) for item in cfg['source_orders'][stage_limit:]]
            seconds=sum(x['blind-source_seconds']+x['blind-pairs_seconds'] for x in tail)
            disk=sum(x['estimated_bytes'] for x in tail)+2**30
            if shutil.disk_usage(ROOT).free<20*2**30+disk:
                status='blind_capacity_limited'; target=STUDY/'BLIND_RESULTS.json'
            else:
                status='blind-source_admitted'; target=STUDY/'BLIND_INTERIM_RESULTS.json'
                policy,old,new=budget_values(state,seconds,len(tail)*2,disk)
                amendment=STUDY/'BLIND_TAIL_BUDGET.json'
                atomic_json(amendment,{'at':utcnow(),'protocol':phase['blind_protocol'],'retained_source_BO3':len(census),
                    'bias_exclusion_gate_triggered':False,'old':old,'new':new,'frozen_remaining_blocks':len(tail)})
                atomic_json(AUTONOMY/'policy.json',policy)
                phase.update(active_blind_block_end=len(cfg['source_orders']),blind_tail_budget=ref(amendment))
        else:
            status='formal_feasibility' if (not interim and all(all(group.values()) for group in checks.values())) else 'blind_not_admitted'
            target=STUDY/'BLIND_RESULTS.json'
        atomic_json(target,{'at':utcnow(),'protocol':phase['blind_protocol'],'metrics':phase['blind_pair_metrics'],
            'score_runtime':ref(Path(__file__)),'source_seat_and_opponent':[
                {'opponent':k[0],'seat':k[1],'BO3':v} for k,v in Counter((r['opponent_id'],r['candidate_seat']) for r in census).items()],
            'checks':checks,'status':status,'early_negative_calibration':interim and futile,'formal_BO3':0,**result})
        phase.update(status=status)
        phase['blind_interim_result' if status=='blind-source_admitted' else 'blind_result']=ref(target)
        publish(state,status,'Apply both independent gates to the same sampled full sources',started,(target,))
        print(json.dumps({'status':status,'blind_result':ref(target),'source_BO3':len(census),'checks':checks}),flush=True)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('mode',choices=('register-planning','planning','freeze-blind','blind-source','blind-pairs','score-blind'))
    chosen=cli.parse_args().mode
    if chosen=='register-planning':
        register_planning()
    elif chosen=='freeze-blind':
        freeze_blind()
    elif chosen=='score-blind':
        score_blind()
    else:
        dispatch(chosen)
