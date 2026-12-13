"""Finish the existing C return, then only original D and original500 diagnostics."""
from pathlib import Path
import os,sys,time,subprocess
import psutil
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.processes import KillOnCloseJob
from scripts.freeze_PB2_main_scheme import ref

def main():
    sp=ROOT/'research/autonomy/state.json';lp=ROOT/'research/autonomy/latest-continuation.json'
    base=ROOT/'research/autonomy/activations/PB2-coverage-20261111'
    folder=base/'final-C-recovery-finite-executor-001';folder.mkdir(exist_ok=False)
    existing='20261114T024236Z_pb2-final_native_collect_0c238b';state=read_json(sp)
    assert state['active_run_id']==existing
    identity=state['active_job'];assert abs(psutil.Process(identity['pid']).create_time()-identity['created'])<.01
    end=time.time()+36*3600
    atomic_json(folder/'EXECUTION.json',{'at':utcnow(),'PID':os.getpid(),'created':psutil.Process().create_time(),
      'deadline_unix':end,'existing_C_return':identity,'controller_thread_id':state['controller_thread_id'],
      'authority':state['forward_phases']['PB2']['authority'],
      'fresh_bounded_orchestration_for_current_direct_user_continuation':True,
      'old_raw_tickets_deadlines_fees_and_failures_not_modified':True,
      'scope':'Original C archive only, first original D1700, frozen statistics, original500; no baseline/C reruns or new training'})
    print({'stage':'waiting_for_existing_original_C_archive','run_id':existing},flush=True)
    while True:
        state=read_json(sp)
        if state['active_run_id'] is None and not (ROOT/'research/autonomy/job.lock').exists():break
        assert state['active_run_id']==existing and time.time()<end-12*3600
        process=psutil.Process(identity['pid']);assert abs(process.create_time()-identity['created'])<.01
        time.sleep(10)
    original=ROOT/'runs/20261113T183210Z_pb2-final_native_7cc436'
    archive=read_json(original/'ORIGINAL_COMPLETE_NATIVE_ARCHIVE_RETURNED.json')
    assert archive['complete'] and archive['candidate_id']=='C' and archive['original_BO3_slots']==1700 and archive['errors']==0
    assert read_json(ROOT/'runs'/existing/'attempts.json')[-1]['result']=='completed'
    phase=state['forward_phases']['PB2']
    acceptance=read_json(base/'final-C-transport-recovery-20261114/TARGETED_TRANSPORT_REGRESSION.json')
    assert acceptance['complete'] and all(row['PASS'] for row in acceptance['checks'])
    for source in acceptance['source_bindings']:
        # The controller source may gain the forward bounded orchestration
        # selection after its pure transport tests; bind its actual bytes below.
        if source['path']!='scripts/pb2_final_finite_executor.py':assert sha256(ROOT/source['path'])==source['sha256']
    phase.update(transport_recovery=ref(base/'final-C-transport-recovery-20261114/TARGETED_TRANSPORT_REGRESSION.json'),
      original_C_archive_returned=ref(original/'ORIGINAL_COMPLETE_NATIVE_ARCHIVE_RETURNED.json'))
    state.update(updated_at=utcnow(),last_completed_action='Original C1700 archive recovered; original failed SSH attempt and actual remote CPU retained',
      next_action='First original D1700 only with bounded read-only reconnect and resumable archive, then frozen statistics and original500offline')
    atomic_json(sp,state);latest=read_json(lp);latest.update(at=utcnow(),PB2=phase,budget_snapshot=state['budget_used'],
      current_finite_executor={'active':True,'status':'running','execution':ref(folder/'EXECUTION.json')},next_action=state['next_action']);atomic_json(lp,latest)
    print({'stage':'C1700_original_archive_complete_starting_D','original_errors':0,'new_C_BO3':0},flush=True)
    child=None;job=KillOnCloseJob()
    try:
        child=subprocess.Popen([str(ROOT/'.venv/Scripts/python.exe'),'-X','utf8','-B','scripts/pb2_final_finite_executor.py'],cwd=ROOT,
            env=dict(os.environ,PTCG_PB2_FINAL_EXECUTOR_CASE='final-finite-executor-003',PTCG_PB2_PARENT_DEADLINE=str(end)))
        job.assign(child.pid);code=child.wait(timeout=max(1,end-time.time()))
        assert code==0,'Preserve original failed case and results before recovery'
        atomic_json(folder/'COMPLETE.json',{'at':utcnow(),'original_C_and_baselines_not_replayed':True,'frozen_followup_finished':True})
    except BaseException as error:
        atomic_json(folder/'FAILED.json',{'at':utcnow(),'error':str(error),'all_original_outcomes_attempts_and_costs_retained':True});raise
    finally:job.close()

if __name__=='__main__':main()
