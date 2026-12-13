"""One finite serial baseline correction, followed by unchanged frozen inference."""
from pathlib import Path
import math,os,subprocess,sys,time
import psutil
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,utcnow
from ptcg_lab.processes import KillOnCloseJob
from scripts.freeze_PB2_main_scheme import ref


def main():
    sp=ROOT/'research/autonomy/state.json';lp=ROOT/'research/autonomy/latest-continuation.json';pp=ROOT/'research/autonomy/policy.json'
    state=read_json(sp);phase=state['forward_phases']['PB2'];fix=phase['baseline_repair'];protocol=read_json(ROOT/fix['protocol']['path']);base=(ROOT/fix['protocol']['path']).parent
    folder=base/'finite-executor-001';folder.mkdir(exist_ok=False);end=time.time()+4*3600;steps=[]
    atomic_json(folder/'EXECUTION.json',{'at':utcnow(),'PID':os.getpid(),'created':psutil.Process().create_time(),
        'deadline_unix':end,'authority':fix['authority'],'protocol':fix['protocol'],'max_native_segments':2,
        'same_controller_no_new_Goal_chat_agents_heartbeat':True,'no_new_training':True})
    def execute(operation,seconds):
        assert end-time.time()>seconds+120
        state=read_json(sp);phase=state['forward_phases']['PB2'];policy=read_json(pp);assert not state['active_job'] and not state['active_run_id']
        used=state['budget_used']['cpu_job_wall_hours'];phase_used=used-phase['baseline_budget_used']['cpu_job_wall_hours']
        before={'phase_CPU':phase['CPU_hours_max'],'project_CPU':policy['budget']['cpu_job_wall_hours_max'],
            'phase_eval_raw':phase['raw_limits']['evaluation'],'project_raw':policy['budget']['executed_research_experiments_max']}
        phase['CPU_hours_max']=max(phase['CPU_hours_max'],math.ceil(phase_used+seconds/3600*1.3+.25))
        policy['budget']['cpu_job_wall_hours_max']=max(policy['budget']['cpu_job_wall_hours_max'],math.ceil(used+seconds/3600*1.3+12+.25))
        if operation=='baseline_repair':
            remaining=2-sum(step['operation']=='baseline_repair' for step in steps);needed=math.ceil(remaining*1.3)
            phase['raw_limits']['evaluation']=max(phase['raw_limits']['evaluation'],len(phase['evaluation_run_ids'])+needed)
            policy['budget']['executed_research_experiments_max']=max(policy['budget']['executed_research_experiments_max'],state['budget_used']['executed_research_experiments']+needed+6)
        after={'phase_CPU':phase['CPU_hours_max'],'project_CPU':policy['budget']['cpu_job_wall_hours_max'],
            'phase_eval_raw':phase['raw_limits']['evaluation'],'project_raw':policy['budget']['executed_research_experiments_max']}
        if before!=after:
            receipt=folder/f'AUTO-BUDGET-{len(steps):03}.json';atomic_json(receipt,{'at':utcnow(),'authority':phase['authority'],
                'measured_CPU_used':used,'next_bounded_job_seconds':seconds,'margin':.3,'old':before,'new':after,'final8GPU12CPU6raw_preserved':True});phase['budget_amendments'].append(ref(receipt))
        state.update(status='running',current_phase='PB2_FAIR_BASELINE_CORRECTION',updated_at=utcnow());phase['baseline_repair']['status']='running';atomic_json(pp,policy);atomic_json(sp,state)
        job=KillOnCloseJob()
        try:
            child=subprocess.Popen([str(ROOT/'.venv/Scripts/python.exe'),'-X','utf8','-u','-B','scripts/pb2_cpu_job.py',operation,'--seconds',str(seconds)],cwd=ROOT)
            job.assign(child.pid);code=child.wait(timeout=seconds+60)
        finally:job.close()
        state=read_json(sp);phase=state['forward_phases']['PB2'];rid=phase['last_evaluation_run_id' if operation=='baseline_repair' else 'last_data_run_id']
        phase['baseline_repair'].setdefault('run_ids',[]).append(rid);state['updated_at']=utcnow();atomic_json(sp,state)
        latest=read_json(lp);latest.update(at=utcnow(),current_phase=state['current_phase'],PB2=phase,budget_snapshot=state['budget_used']);atomic_json(lp,latest)
        steps.append({'at':utcnow(),'operation':operation,'run_id':rid,'exit_code':code});atomic_json(folder/'PROGRESS.json',{'steps':steps})
        assert code==0,'Original failure, outcomes and fees retained; diagnose before continuing'
        return read_json(ROOT/'runs'/rid/'metrics.json')
    try:
        for _ in range(protocol['native_normal_segments_max']):
            result=execute('baseline_repair',3600)
            assert not result['errors'] and not result['invalid_actions'],'New error retained; no automatic replacement'
            if result['complete']:break
        assert result['complete'],'Finite240-slot correction stopped at complete-BO3 checkpoint'
        result=execute('baseline_analysis',1800);assert result['complete'] and result['all_BO3_reliable'] and result['actual_complete_BO3']==6800
        state=read_json(sp);phase=state['forward_phases']['PB2'];original=read_json(ROOT/protocol['original_final_report']['path'])
        report=base/'PB2_CORRECTED_FINAL_REPORT.json';assert not report.exists()
        atomic_json(report,{'at':utcnow(),'complete':True,'classification':result['classification'],'original_report':protocol['original_final_report'],
            'correction_protocol':phase['baseline_repair']['protocol'],'correction_provenance':ref(base/'CORRECTION_PROVENANCE.json'),
            'native_analysis':ref(base/'analysis/FROZEN_NATIVE_COMPARISON_RESULTS.json'),'native_frozen_result_slots':6800,'native_complete_BO3':6800,
            'additional_native_BO3':240,'original240_error_attempts_and_costs_preserved':True,
            'offline_audit':original['offline_audit'],'offline_teacher':original['offline_teacher'],'training_summary':original['training_summary'],
            'corrected_PPO_effects':result['comparisons'],'corrective_reanalysis_not_new_blind_validation':True,
            'budget_used':state['budget_used'],'no_new_training_champion_submission':True,'steps':steps})
        phase['original_final_report']=protocol['original_final_report'];phase['final_report']=ref(report)
        phase['baseline_repair'].update(status='evaluation_complete',report=ref(report));phase['next_action']='Interpret corrected PPO comparisons and prepare next strength proposal; no training authorized'
        state.update(status='analysis_pending',current_phase='PB2_CORRECTED_BASELINES_EVALUATED',updated_at=utcnow(),next_action=phase['next_action'])
        atomic_json(sp,state);latest=read_json(lp);latest.update(at=utcnow(),PB2=phase,current_phase=state['current_phase'],next_action=state['next_action'],budget_snapshot=state['budget_used']);atomic_json(lp,latest)
        atomic_json(folder/'COMPLETE.json',{'at':utcnow(),'report':ref(report),'steps':steps,'next_analysis_and_proposal_pending':True})
    except BaseException as exc:
        atomic_json(folder/'FAILED.json',{'at':utcnow(),'error':str(exc),'steps':steps,'all_outcomes_fees_and_old_results_retained':True});raise


if __name__=='__main__':main()
