"""After native inference, finish only the original500-source frozen CPU diagnostics."""
from pathlib import Path
import argparse,math,os,subprocess,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.processes import KillOnCloseJob
from scripts.freeze_PB2_main_scheme import ref

def main():
    began=time.monotonic()
    parser=argparse.ArgumentParser();group=parser.add_mutually_exclusive_group();group.add_argument('--recover-audit-upload',action='store_true');group.add_argument('--recover-teacher',action='store_true');args=parser.parse_args()
    recovery=args.recover_audit_upload or args.recover_teacher
    original_parent_deadline=read_json(ROOT/'research/autonomy/activations/PB2-coverage-20261111/final-finite-executor-001/EXECUTION.json')['deadline_unix']
    parent_deadline=float(os.environ.get('PTCG_PB2_PARENT_DEADLINE',original_parent_deadline))
    end=time.time()+24*3600 if recovery else min(time.time()+24*3600,parent_deadline)
    sp=ROOT/'research/autonomy/state.json';lp=ROOT/'research/autonomy/latest-continuation.json';pp=ROOT/'research/autonomy/policy.json'
    state=read_json(sp);phase=state['forward_phases']['PB2'];assert not state['active_job'] and not state['active_run_id']
    base=ROOT/'research/autonomy/activations/PB2-coverage-20261111';native=base/'final-native-v1'
    assert read_json(native/'analysis/FROZEN_NATIVE_COMPARISON_RESULTS.json')['complete']
    schedule=read_json(native/'FROZEN_SCHEDULE.json');assert all(phase['arms'][r]['training_finished'] for r in ['BC','C','D'])
    if recovery:
        number=1
        prefix='offline-teacher-recovery-executor' if args.recover_teacher else 'offline-upload-recovery-executor'
        while (base/f'{prefix}-{number:03}').exists():number+=1
        folder=base/f'{prefix}-{number:03}'
    else:folder=base/'offline-finite-executor-001'
    folder.mkdir(exist_ok=False)
    if args.recover_teacher:
        sealed=ROOT/phase['four_fixed_models_sealed']['path'];assert sha256(sealed)==phase['four_fixed_models_sealed']['sha256']
        audit=ROOT/'runs'/phase['offline_audit_run_id'];assert read_json(audit/'metrics.json')['complete'] and read_json(audit/'attempts.json')[-1]['result']=='completed'
        failed=ROOT/'runs'/phase['offline_teacher_run_id'];assert read_json(failed/'attempts.json')[-1]['result']=='failed' and not (failed/'remote-job.json').exists()
        atomic_json(folder/'EXECUTION.json',{'at':utcnow(),'deadline_unix':end,'parent_request':'repair frozen offline workflow',
            'completed_audit':ref(audit/'metrics.json'),'original_failed_teacher':failed.name,'skip_completed_native_download_audit':True,
            'no_new_sources_models_or_training':True})
    elif args.recover_audit_upload:
        sealed=ROOT/phase['four_fixed_models_sealed']['path'];assert sha256(sealed)==phase['four_fixed_models_sealed']['sha256']
        failed=ROOT/'runs'/phase['offline_audit_run_id'];attempt=read_json(failed/'attempts.json');assert attempt[-1]['result']=='failed'
        assert not (failed/'remote-job.json').exists() and not (failed/'metrics.json').exists()
        assert read_json(ROOT/'runs'/phase['offline_download_run_id']/'metrics.json')['all500_downloaded']
        source=read_json(failed/'SOURCE_INPUTS.json').get('original_capsule_source') or ref(failed/'SOURCE_INPUTS.json')
        assert sha256(ROOT/source['path'])==source['sha256']
        phase['offline_audit_recovery_source']=source
        atomic_json(folder/'EXECUTION.json',{'at':utcnow(),'deadline_unix':end,'parent_request':'repair stopped original500 offline workflow',
            'original_failed_audit':failed.name,'original_capsule':phase['offline_audit_recovery_source'],
            'skip_completed_native_analysis_and_download':True,'no_new_sources_models_or_training':True})
    else:
        sealed=folder/'FOUR_FIXED_MODELS_SEALED.json'
        for spec in schedule['policies'].values():assert sha256(ROOT/spec['path']/'model.pt')==spec['model_sha256']
        atomic_json(sealed,{'at':utcnow(),'models':schedule['policies'],'protocol':phase['main_science_protocol'],
           'all_actual_endpoints_sealed_before_test_opening':True,'no_further_training_model_selection_or_promotion':True})
    phase.update(four_fixed_models_sealed=ref(sealed),offline_test_reservation=state['forward_phases']['PB1']['offline_test_reservation'],
       supervision_split=state['forward_phases']['PB1']['supervision_split'],offline_test_semantic_inspection_started=True,
       status='frozen_offline_test',next_action='Only original500 source audit and fixed parent/BC/C/D teacher metrics; no new training')
    pending=base/'final-launch-20261113/PENDING_FOLLOWUP_CPU.json'
    settled=base/'final-launch-20261113/PENDING_FOLLOWUP_CPU_SETTLED.json'
    extra=read_json(pending)['CPU_seconds'] if pending.exists() and not settled.exists() else 0.
    fee=folder/'PREPARATION_CPU.json';cost=time.monotonic()-began+2+extra
    atomic_json(fee,{'at':utcnow(),'CPU_seconds':cost,'new_raw':0,'all_four_model_hashes_verified':True,
        'prior_during_native_preparation_settled':ref(pending) if pending.exists() else None,'prior_CPU_seconds':extra})
    phase['support_CPU_receipts'].append(ref(fee));state['budget_used']['cpu_job_wall_hours']+=cost/3600
    phase['CPU_seconds_charged']=(state['budget_used']['cpu_job_wall_hours']-phase['baseline_budget_used']['cpu_job_wall_hours'])*3600
    state.update(updated_at=utcnow(),current_phase='PB2_FROZEN_OFFLINE500',status='running');atomic_json(sp,state)
    steps=[]
    def execute(operation,seconds,field):
        assert end-time.time()>seconds+120
        state=read_json(sp);phase=state['forward_phases']['PB2'];policy=read_json(pp);used=state['budget_used']['cpu_job_wall_hours']
        old={'phase_CPU_hours':phase['CPU_hours_max'],'project_CPU_hours':policy['budget']['cpu_job_wall_hours_max'],
           'evaluation_raws':phase['raw_limits']['evaluation'],'project_research_raws':policy['budget']['executed_research_experiments_max']}
        phase['CPU_hours_max']=max(phase['CPU_hours_max'],math.ceil(used-phase['baseline_budget_used']['cpu_job_wall_hours']+seconds/3600*1.3+.5))
        policy['budget']['cpu_job_wall_hours_max']=max(policy['budget']['cpu_job_wall_hours_max'],math.ceil(used+seconds/3600*1.3+12+.5))
        remaining=2 if operation in ['offline_download','offline_audit'] else 1
        phase['raw_limits']['evaluation']=max(phase['raw_limits']['evaluation'],len(phase['evaluation_run_ids'])+math.ceil(remaining*1.3))
        policy['budget']['executed_research_experiments_max']=max(policy['budget']['executed_research_experiments_max'],
           state['budget_used']['executed_research_experiments']+math.ceil(remaining*1.3)+6)
        new={'phase_CPU_hours':phase['CPU_hours_max'],'project_CPU_hours':policy['budget']['cpu_job_wall_hours_max'],
           'evaluation_raws':phase['raw_limits']['evaluation'],'project_research_raws':policy['budget']['executed_research_experiments_max']}
        if old!=new:
            receipt=folder/('AUTO-BUDGET-'+str(len(steps)).zfill(3)+'.json');atomic_json(receipt,{'at':utcnow(),'authority':phase['authority'],
               'actual_CPU_hours_used':used,'next_bounded_job_seconds':seconds,'remaining_frozen_cases':remaining,'margin':.3,
               'old':old,'new':new,'final8GPU12CPU6raw_and_original500_fixed':True});phase['budget_amendments'].append(ref(receipt))
        atomic_json(pp,policy);atomic_json(sp,state)
        job=KillOnCloseJob()
        try:
            child=subprocess.Popen([str(ROOT/'.venv/Scripts/python.exe'),'-X','utf8','-B','scripts/pb2_cpu_job.py',operation,'--seconds',str(seconds)],cwd=ROOT)
            job.assign(child.pid);code=child.wait(timeout=seconds+60)
        finally:job.close()
        state=read_json(sp);phase=state['forward_phases']['PB2'];rid=phase['last_data_run_id' if operation=='offline_download' else 'last_evaluation_run_id']
        phase[field]=rid;state['updated_at']=utcnow();atomic_json(sp,state)
        latest=read_json(lp);latest.update(at=utcnow(),PB2=phase,budget_snapshot=state['budget_used'],current_phase=state['current_phase']);atomic_json(lp,latest)
        steps.append({'at':utcnow(),'operation':operation,'run_id':rid,'exit_code':code});atomic_json(folder/'PROGRESS.json',{'steps':steps})
        assert code==0,'Original failed CPU case and full artifacts retained; diagnose before another attempt'
        return read_json(ROOT/'runs'/rid/'metrics.json')
    try:
        if not recovery:execute('offline_download',7200,'offline_download_run_id')
        if not args.recover_teacher:execute('offline_audit',21600,'offline_audit_run_id')
        state=read_json(sp);phase=state['forward_phases']['PB2']
        opened=base/'offline500-v1/audit/FIRST_RESERVED_SOURCE_OPENED.json'
        if opened.exists():
            phase.update(test500_unopened=False,offline_test_first_source_opened=ref(opened))
            state['updated_at']=utcnow();atomic_json(sp,state)
        for segment in range(2):
            result=execute('offline_teacher',21600,'offline_teacher_run_id')
            if result['complete']:break
        assert result['complete'],'Finite teacher segments ended with full original checkpoint preserved'
        state=read_json(sp);phase=state['forward_phases']['PB2'];analysis=read_json(native/'analysis/FROZEN_NATIVE_COMPARISON_RESULTS.json')
        report=base/'PB2_FINAL_REPORT.json';assert not report.exists()
        atomic_json(report,{'at':utcnow(),'complete':True,'classification':analysis['classification'],
           'native_frozen_result_slots':6800,'native_complete_BO3':analysis['actual_complete_BO3'],
           'native_analysis':ref(native/'analysis/FROZEN_NATIVE_COMPARISON_RESULTS.json'),
           'offline_audit':ref(ROOT/'runs'/phase['offline_audit_run_id']/'metrics.json'),
           'offline_teacher':ref(ROOT/'runs'/phase['offline_teacher_run_id']/'metrics.json'),
           'training_summary':phase['training_completion'],'budget_used':state['budget_used'],'original_all500_outcomes_retained':True,
           'no_teacher_fit_strength_champion_submission_or_unseen_lineage_claim':True,'steps':steps})
        phase.update(status='complete',final_report=ref(report),next_action='Frozen PB2 complete; report all results and stop. No further science or promotion authorized.')
        state.update(status='completed',current_phase='PB2_COMPLETE',updated_at=utcnow(),last_completed_action='PB2 frozen6800native and original500offline evaluations completed',next_action=phase['next_action'])
        atomic_json(sp,state);latest=read_json(lp);latest.update(at=utcnow(),current_phase=state['current_phase'],PB2=phase,budget_snapshot=state['budget_used'],next_action=state['next_action']);atomic_json(lp,latest)
    except BaseException as exc:
        atomic_json(folder/'FAILED.json',{'at':utcnow(),'error':str(exc),'steps':steps,'all_original_outcomes_and_costs_retained':True});raise

if __name__=='__main__':main()
