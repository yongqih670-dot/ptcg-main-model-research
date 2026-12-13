"""Finite serial S0/S1/S2 development experiment, fixed410slots per arm."""
from pathlib import Path
import copy,math,os,subprocess,sys,time
import psutil
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,read_series,atomic_json,sha256,utcnow
from ptcg_lab.processes import KillOnCloseJob
from scripts.ptcg_ssh_transfer import return_reserve_seconds
SP=ROOT/'research/autonomy/state.json';PP=ROOT/'research/autonomy/policy.json';LP=ROOT/'research/autonomy/latest-continuation.json'


def ref(path):return {'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path)}


def save(state):
    state['updated_at']=utcnow();atomic_json(SP,state);latest=read_json(LP)
    latest.update(at=utcnow(),HS1=state['forward_phases']['HS1'],current_phase=state['current_phase'],
        next_action=state['forward_phases']['HS1']['next_action'],budget_snapshot=state['budget_used']);atomic_json(LP,latest)


def partial_resume(root, config, schedule, arm):
    prior=config.get('partial_resume',{}).get(arm)
    if not prior:return 0,None,0
    run=root/'runs'/prior['run_id']
    attempt=read_json(run/'attempts.json')
    assert len(attempt)==1 and attempt[0]['exit_code']==0 and attempt[0]['result']=='completed'
    for key in ('metrics','series'):
        assert sha256(root/prior[key]['path'])==prior[key]['sha256']
    metrics=read_json(root/prior['metrics']['path']);rows=read_series(root/prior['series']['path'])
    assert not metrics['complete'] and metrics['candidate_id']==arm and metrics['schedule']==config['schedule']
    assert len(rows)==metrics['series_returned']==prior['completed_BO3'] and 0<len(rows)<410
    assert 1<=prior['completed_segments']<6
    assert all(metrics['summary'][k]==0 for k in ('errors','invalid_actions','internal_random_fallbacks','timeouts'))
    tasks={v['series_id']:v for v in schedule['tasks'][arm]}
    assert len({v['series_id'] for v in rows})==len(rows)
    for row in rows:
        task=tasks[row['series_id']]
        assert row['candidate_id']==arm and row['opponent_id']==task['opponent_id']
        assert row['candidate_seat']==row['series_id']%2 and row['statuses']==['DONE','DONE']
        assert row['result']!='error' and not row['policy_invalid_count'] and not row['internal_random_fallback_count']
    return len(rows),prior['run_id'],prior['completed_segments']


def main():
    program=Path(sys.argv[1]).resolve();assert program.is_relative_to(ROOT);config=read_json(program);folder=program.parent
    end=min(time.time()+86400,config.get('deadline_unix',float('inf')))
    for binding in config['sources']:assert sha256(ROOT/binding['path'])==binding['sha256']
    state=read_json(SP);phase=state['forward_phases']['HS1'];assert not state['active_run_id'] and not phase.get('search_finite_sequence')
    if config.get('archive_recovery_required'):
        recovery=read_json(ROOT/config['archive_recovery_required']['path'])
        assert recovery['accepted'] and recovery['actual_complete_BO3']==410
        for key in ('metrics','series'):
            assert phase['search_completed']['S0'][key]==recovery[key]
            assert sha256(ROOT/recovery[key]['path'])==recovery[key]['sha256']
    identity={'pid':os.getpid(),'created':psutil.Process().create_time(),'program':ref(program),'deadline_unix':end,'controller_thread_id':state['controller_thread_id']}
    phase['search_finite_sequence']=identity;atomic_json(folder/'process.json',identity);save(state)
    schedule=read_json(ROOT/config['schedule']['path']);assert sha256(ROOT/config['schedule']['path'])==config['schedule']['sha256']
    settings=config['settings'];last_durations=config['forecast_BO3_seconds'];index=0
    def amend(remaining_seconds,raws,ticket,evidence):
        state=read_json(SP);phase=state['forward_phases']['HS1'];policy=read_json(PP);assert state['active_run_id'] is None
        seconds=max(remaining_seconds*1.3,ticket);old={'phase_CPU':phase['CPU_hours_max'],'project_CPU':policy['budget']['cpu_job_wall_hours_max'],'phase_evaluation_raw':phase['raw_limits']['evaluation'],'project_research_raw':policy['budget']['executed_research_experiments_max']}
        phase['CPU_hours_max']=max(phase['CPU_hours_max'],math.ceil(phase['CPU_seconds_charged']/3600+seconds/3600));phase['combined_hours_max']=phase['CPU_hours_max']+phase['GPU_hours_max']
        policy['budget']['cpu_job_wall_hours_max']=max(policy['budget']['cpu_job_wall_hours_max'],math.ceil(state['budget_used']['cpu_job_wall_hours']+seconds/3600+12))
        phase['raw_limits']['evaluation']=max(phase['raw_limits']['evaluation'],len(phase['evaluation_run_ids'])+raws)
        policy['budget']['executed_research_experiments_max']=max(policy['budget']['executed_research_experiments_max'],state['budget_used']['executed_research_experiments']+math.ceil(raws*1.3)+6)
        override=policy['execution']['forward_phase_overrides']['HS1'];override.update(CPU_hours_max=phase['CPU_hours_max'],combined_hours_max=phase['combined_hours_max'],raw_limits=phase['raw_limits'])
        receipt=folder/f'budget-{len(phase["budget_amendments"])+1:03}.json';atomic_json(receipt,{'at':utcnow(),'authority':phase['authority'],'actual_evidence':evidence,'remaining_seconds':remaining_seconds,'minimum_new_ticket_seconds':ticket,'old':old,
            'new':{'phase_CPU':phase['CPU_hours_max'],'project_CPU':policy['budget']['cpu_job_wall_hours_max'],'phase_evaluation_raw':phase['raw_limits']['evaluation'],'project_research_raw':policy['budget']['executed_research_experiments_max']},
            'rule':'Measured remaining need plus30pct, only future budgets/tickets; old fees/attempts/deadlines retained','final8GPU12CPU6raw_unchanged':True})
        phase['budget_amendments'].append(ref(receipt));atomic_json(PP,policy);save(state)
    try:
        for arm in ('S0','S1','S2'):
            state=read_json(SP);phase=state['forward_phases']['HS1']
            if arm in phase.get('search_completed',{}):
                prior=phase['search_completed'][arm]
                for key in ('metrics','series'):
                    assert sha256(ROOT/prior[key]['path'])==prior[key]['sha256']
                complete=read_json(ROOT/prior['metrics']['path'])
                assert complete['complete'] and complete['candidate_id']==arm and complete['series_returned']==410
                assert all(complete['summary'][k]==0 for k in ('errors','invalid_actions','internal_random_fallbacks','timeouts'))
                continue
            completed,previous,first_segment=partial_resume(ROOT,config,schedule,arm)
            for segment in range(first_segment,6):
                for binding in config['sources']:assert sha256(ROOT/binding['path'])==binding['sha256'],'Frozen search source changed'
                state=read_json(SP);phase=state['forward_phases']['HS1'];assert state['active_run_id'] is None and state['controller_thread_id']==identity['controller_thread_id']
                setting=copy.deepcopy(settings[arm]);remaining=410-completed
                return_seconds=return_reserve_seconds(410,config['forecast_bytes_per_BO3'],config['measured_return_bytes_per_second'])
                estimate=remaining*last_durations[arm]+return_seconds+180
                ticket=min(21600,max(3600,math.ceil(estimate*1.3/300)*300))
                assert return_seconds+300<ticket and time.time()+ticket+60<end
                future=[a for a in ('S0','S1','S2') if a not in phase.get('search_completed',{})]
                total=estimate+sum(410*last_durations[a]+settings[a]['return_reserve_seconds'] for a in future if a!=arm)
                needed=math.ceil(estimate/21600)+sum(max(1,math.ceil((410*last_durations[a]+settings[a]['return_reserve_seconds'])/21600)) for a in future if a!=arm)
                amend(total,needed,ticket,config['measurement'])
                state=read_json(SP);phase=state['forward_phases']['HS1'];setting.update(ticket_seconds=ticket,return_reserve_seconds=return_seconds)
                if previous:setting['previous_run']=previous
                if arm=='S2':setting['analysis_inputs']={a:phase['search_completed'][a]['series'] for a in ('S0','S1')}
                phase['search_job_configurations']['search_native']=setting;phase.update(status='search_evaluation',active_stage='native_'+arm,next_action='Finish frozen410BO3 per S0/S1/S2 and both predeclared comparisons; no PPO admission yet')
                state['current_phase']='HS1_FROZEN_D_SEARCH_'+arm;save(state)
                index+=1;command=[str(ROOT/'.venv/Scripts/python.exe'),'-X','utf8','-u','-B',str(ROOT/'scripts/hs1_cpu_job.py'),'search_native','--seconds',str(ticket)]
                owner=KillOnCloseJob()
                try:
                    with (folder/f'{index:02}-{arm}.stdout.log').open('wb') as out,(folder/f'{index:02}-{arm}.stderr.log').open('wb') as err:
                        child=subprocess.Popen(command,cwd=ROOT,stdout=out,stderr=err);owner.assign(child.pid);code=child.wait(timeout=ticket+60)
                    assert code==0,'Original search raw failed; keep all outcomes and repair from its original source'
                finally:owner.close()
                state=read_json(SP);phase=state['forward_phases']['HS1'];rid=phase['last_evaluation_run_id'];run=ROOT/'runs'/rid
                result=read_json(run/'metrics.json');assert result['candidate_id']==arm
                now=result['series_returned'];assert now>completed
                assert result['summary']['errors']==0,'Search reliability failed; retain the error slot and stop, never replace it silently'
                if result['complete']:
                    output=ROOT/setting['output_folder'];phase.setdefault('search_completed',{})[arm]={'run_id':rid,'metrics':ref(output/'metrics.json'),'series':ref(output/'series.jsonl')}
                    save(state);break
                previous=rid;last_durations[arm]=max(last_durations[arm],result['summary']['series_seconds_total']/now);completed=now
            else:raise RuntimeError('Fixed410slots remain incomplete after six finite segments; preserve progress')
        state=read_json(SP);phase=state['forward_phases']['HS1'];source=ROOT/settings['S2']['output_folder']/'SEARCH_COMPARISON_RESULTS.json';result=read_json(source)
        assert result['complete'] and result['actual_BO3']==1230
        phase['search_result']=ref(source);phase['status']='search_promising' if result['search_promising_gate_passed'] else 'search_not_supported';phase['active_stage']='search_stage_complete'
        phase['next_action']='Prepare fixed T0/T1 real difference and on-policy search-distillation only' if result['search_promising_gate_passed'] else 'Search failed frozen promising gate; report complete results and stop this conditional route'
        phase['PPO_training_admitted']=False;state['current_phase']='HS1_SEARCH_STAGE_COMPLETE';save(state)
        atomic_json(folder/'COMPLETE.json',{'at':utcnow(),'search_result':ref(source),'promising':result['search_promising_gate_passed'],'no_new_training_or_champion_or_submission':True})
    except BaseException as exc:
        atomic_json(folder/'STOPPED.json',{'at':utcnow(),'type':type(exc).__name__,'reason':str(exc)[:1200],'all_original_runs_fees_and_results_retained':True});raise


if __name__=='__main__':main()
