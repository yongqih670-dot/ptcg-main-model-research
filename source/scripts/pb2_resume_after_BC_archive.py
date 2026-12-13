"""Adopt the existing return worker, then restore one serial frozen evaluation flow."""
from pathlib import Path
import os,subprocess,sys,time
import psutil
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.processes import KillOnCloseJob
from scripts.freeze_PB2_main_scheme import ref

def main():
    sp=ROOT/'research/autonomy/state.json';lp=ROOT/'research/autonomy/latest-continuation.json'
    base=ROOT/'research/autonomy/activations/PB2-coverage-20261111';folder=base/'final-recovery-finite-executor-001';folder.mkdir(exist_ok=False)
    existing='20261113T170441Z_pb2-final_native_collect_e18de2';archive=ROOT/'runs'/existing
    state=read_json(sp);assert state['active_run_id']==existing
    identity=state['active_job'];assert abs(psutil.Process(identity['pid']).create_time()-identity['created'])<.01
    end=read_json(base/'final-finite-executor-001/EXECUTION.json')['deadline_unix']
    atomic_json(folder/'EXECUTION.json',{'at':utcnow(),'PID':os.getpid(),'created':psutil.Process().create_time(),
      'controller_thread_id':state['controller_thread_id'],'deadline_unix':end,'adopted_existing_return_worker':identity,
      'scope':'Wait for existing immutable BC return; one CPU package-isolation repair check; only remaining frozen C/D slots, statistics, original500 offline; no baseline replay or new training'})
    print({'stage':'waiting_for_existing_BC_archive','run_id':existing,'no_second_heavy_job':True},flush=True)
    while True:
        state=read_json(sp)
        if state['active_run_id'] is None:break
        assert state['active_run_id']==existing
        assert time.time()<end-12*3600,'Original bounded controller window cannot accommodate further frozen jobs'
        try:process=psutil.Process(identity['pid'])
        except psutil.NoSuchProcess:raise RuntimeError('Existing archive worker vanished; preserve its original prefix and diagnose before another action')
        assert abs(process.create_time()-identity['created'])<.01
        time.sleep(10)
    assert read_json(archive/'attempts.json')[-1]['result']=='completed' and read_json(archive/'metrics.json')['complete']
    source=ROOT/'runs/20261113T113715Z_pb2-final_native_169127';assert read_json(source/'ORIGINAL_COMPLETE_NATIVE_ARCHIVE_RETURNED.json')['complete']
    steps=[{'at':utcnow(),'stage':'original_BC1700_archive_returned','receipt':ref(source/'ORIGINAL_COMPLETE_NATIVE_ARCHIVE_RETURNED.json')}]
    def execute(argv,maximum,env=None):
        job=KillOnCloseJob()
        try:
            child=subprocess.Popen([str(ROOT/'.venv/Scripts/python.exe'),'-X','utf8','-B',*argv],cwd=ROOT,env=env)
            job.assign(child.pid);code=child.wait(timeout=min(maximum,end-time.time()))
        finally:job.close()
        assert code==0,'Preserve original failed case and receipts; diagnose before another attempt'
    try:
        execute(['scripts/pb2_cpu_job.py','package_isolation','--seconds','1800'],1860)
        state=read_json(sp);phase=state['forward_phases']['PB2'];run=ROOT/'runs'/phase['last_engineering_run_id'];metrics=read_json(run/'metrics.json')
        assert metrics['complete'] and metrics['original_conflicts_reproduced']==metrics['same_public_input_isolated_actions_legal']==2
        assert metrics['new_native_BO3']==metrics['new_optimizer_steps']==0
        for row in metrics['source_bindings']:assert sha256(ROOT/row['path'])==row['sha256']
        proof=base/'final-BC-archive-recovery-20261114/package-isolation-proof/PACKAGE_PROCESS_ISOLATION_ACCEPTED.json'
        assert read_json(proof)==metrics
        phase.update(package_process_isolation_repair=ref(proof),original_parent_BC_reliability_failed=True,
            original_errors_will_not_be_replaced=True,next_action='Only untouched C/D frozen slots with accepted process isolation; original baselines remain invalid and no overall strength gate claim')
        # The prior read-only error-log query and small source preparation are
        # reconciled only now, with no active worker and no cached state writer.
        pending=read_json(base/'final-BC-archive-recovery-20261114/BC_ALL_ERROR_CAUSES_READONLY.json')['CPU_seconds_pending']
        fee=folder/'FOLLOWUP_CPU.json';amount=pending+30
        atomic_json(fee,{'at':utcnow(),'CPU_seconds':amount,'read_only_error_probe_seconds':pending,
           'conservative_source_read_edit_and_control_allowance_seconds':30,'new_raw':0,'model_or_optimizer_steps':0})
        state['budget_used']['cpu_job_wall_hours']+=amount/3600;phase['support_CPU_receipts'].append(ref(fee))
        phase['CPU_seconds_charged']=(state['budget_used']['cpu_job_wall_hours']-phase['baseline_budget_used']['cpu_job_wall_hours'])*3600
        state.update(updated_at=utcnow(),last_completed_action='Original BC full archive recovered; both package conflicts reproduced and same-input process-isolated actions accepted')
        atomic_json(sp,state);latest=read_json(lp);latest.update(at=utcnow(),PB2=phase,budget_snapshot=state['budget_used'],
            current_finite_executor={'active':True,'status':'running','execution':ref(folder/'EXECUTION.json')},next_action=phase['next_action']);atomic_json(lp,latest)
        steps.append({'at':utcnow(),'stage':'CPU_package_isolation_accepted','proof':ref(proof)});atomic_json(folder/'PROGRESS.json',{'steps':steps})
        print({'stage':'archive_and_package_repair_complete','original_BC_slots':1700,'BC_errors_retained':120,'new_engineering_native_BO3':0},flush=True)
        execute(['scripts/pb2_final_finite_executor.py'],max(1,end-time.time()),dict(os.environ,PTCG_PB2_FINAL_EXECUTOR_CASE='final-finite-executor-002'))
        atomic_json(folder/'COMPLETE.json',{'at':utcnow(),'original_baseline_errors_retained':True,'followup_protocol_complete':True,'steps':steps})
    except BaseException as exc:
        atomic_json(folder/'FAILED.json',{'at':utcnow(),'error':str(exc),'steps':steps,'all_original_outcomes_attempts_and_costs_retained':True});raise

if __name__=='__main__':main()
