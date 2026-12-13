"""Close the sole authorized window from actual terminal evidence; no relaunch."""
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.systemd_job import identity,terminal
from ptcg_lab.remote_lease import sync_remote_intent,validate_no_unreconciled_remote
from ptcg_lab.archive_compressed import verify_archive

rid='20261027T132356Z_authorized-parent-numeric-600s_b612a4'
run=ROOT/'runs'/rid;sp=ROOT/'research/autonomy/state.json';state=read_json(sp)
assert not state.get('active_job') and not state.get('active_run_id')
assert not (ROOT/'research/autonomy/job.lock').exists()
assert state['last_run_id']==rid
task=state['research_stage']['engineering_tasks']['CONTINUOUS_PREPARED_PARENT_NUMERIC_VERIFY_AUTHORIZED_WINDOW']
assert task['run_ids']==[rid] and task['status']=='started'
attempts=read_json(run/'attempts.json');assert len(attempts)==1
assert attempts[0]['status']=='failed' and 0<attempts[0]['seconds']<=600
reference=read_json(run/'latest-remote-observation-reference.json')
assert sha256(ROOT/reference['path'])==reference['sha256']
observed=read_json(ROOT/reference['path']);lease=read_json(run/'remote-job.json')
assert observed['terminal_observation'] and observed['read_only'] and observed['identity']==lease['identity']
props={**observed['service_properties'],'unit':lease['unit']}
assert identity(props,observed['host_boot_id'])==lease['identity'] and terminal(props)
assert not props['ControlGroup'] and not observed['gpu_processes'] and observed['own_memory_current_bytes']==0
rp=run/'remote-terminal.json';assert not rp.exists()
atomic_json(rp,{**lease,'at':utcnow(),'service_properties':props,
    'host_boot_id':observed['host_boot_id'],'server_unix':observed['server_unix'],
    'actual_terminal_observation':reference,'full_archive_completion_claimed':False})
lease.update(terminal_receipt_path=rp.relative_to(ROOT).as_posix(),terminal_receipt_sha256=sha256(rp))
atomic_json(run/'remote-job.json',lease);sync_remote_intent(ROOT,state,rid)
validate_no_unreconciled_remote(ROOT,state)
bootstrap=observed['files']['derived-gpu-bootstrap.json']['data']
fresh=observed['files']['derived-gpu-restore.json']['data']
failure=observed['files']['failure.json']['data']
assert bootstrap['complete'] and fresh['complete'] and fresh['same_GPU_fresh_process_rng_and_outputs_exact']
assert fresh['optimizer_steps_executed']==0 and fresh['model_tensors']==127 and fresh['optimizer_states']==97
assert fresh['cursor']=={'version':5,'trained_decisions':35422,'next_series_id':222}
assert failure['error']=='TimeoutError: Prepared inspection archive ACK deadline'
archive=run/'online-archive';acks=[]
for path in sorted((archive/rid/'acks').glob('*.json')):
    ack=read_json(path);assert ack['run_id']==rid and ack['lease_epoch']==lease['lease_epoch']
    verify_archive(archive,ack)
    acks.append({k:ack[k] for k in ['object','sha256','bytes']})
assert len(acks)==4
total_expected=46232309+810+6*19529025
report=ROOT/'research/autonomy/engineering/continuous-authorized-600s-result-20261027.json'
assert not report.exists()
atomic_json(report,{'at':utcnow(),'run_id':rid,'classification':'engineering_acceptance_failed_archive_deadline',
    'overall_acceptance_passed':False,'same_exact_invocation_terminal_verified':True,
    'service_properties':props,'terminal_receipt':{'path':rp.relative_to(ROOT).as_posix(),'sha256':sha256(rp)},
    'authorization':read_json(run/'config.json')['engineering_window_authorization'],
    'requested_seconds':600,'charged_GPU_job_seconds':attempts[0]['seconds'],
    'full_model_optimizer_RNG_same_GPU_fresh_process_passed':True,
    'numerical_restore':fresh,'numerical_observation':reference,'failure':failure,
    'actual_local_ACKs_full_reconstruction_verified':acks,
    'archive_original_bytes_expected':total_expected,'archive_original_bytes_ACKed':sum(a['bytes'] for a in acks),
    'remaining_history_objects':4,'all_original_remote_objects_preserved':True,
    'root_cause':'Full numerical restore succeeded, but retransferring the full parent and six 19.53MB historical models exceeded the archive ACK deadline. The600s acceptance budget underestimated total transfer work.',
    'new_games':0,'optimizer_steps_executed':0,'new_actual_unique_PPO_decisions':0,
    'TR11_scientific_training_started':False,'TR11_hypothesis_unspent':True,
    'new_acceptance_launches_remaining':0,'no_automatic_retry_or_deadline_extension':True,
    'all_old_costs_attempts_stops_and_final_reserves_preserved':True,
    'future_work_if_separately_authorized':'Use existing hash-verified local archives for byte-preserving reuse of unchanged parent/history objects, and measure remaining transfer before registering another acceptance. No new GPU job is started by this report.',
    'budget_snapshot':state['budget_used']})
result={'path':report.relative_to(ROOT).as_posix(),'sha256':sha256(report)}
task.update(status='failed',closed_at=utcnow(),remaining_original_attempts=0,
    classification='full_numerical_restore_passed_full_archive_ACK_deadline_failed',result_evidence=result,
    attempts_evidence={'path':(run/'attempts.json').relative_to(ROOT).as_posix(),'sha256':sha256(run/'attempts.json')})
assert not state['research_stage']['hypotheses']['TR11']['run_ids']
state.update(status='ready',updated_at=utcnow(),current_phase='TR11_AUTHORIZED_WINDOW_CLOSED_ARCHIVE_DEADLINE',
    next_action='Authorized600s acceptance launch exhausted and terminal verified. Preserve passed numerical restore and four actual ACKs; no further engineering launch or TR11 science. Report truthful failure and stop under this request.')
state['last_authorized_parent_window_result']=result;atomic_json(sp,state)
lp=ROOT/'research/autonomy/latest-continuation.json';latest=read_json(lp)
latest.update(at=utcnow(),current_phase=state['current_phase'],project_status=state['status'],
    active_run_id=None,exec_session_id=None,active_job_identity=None,remote_job_identity=None,
    last_remote_job_identity=lease,budget_snapshot=state['budget_used'],next_action=state['next_action'],
    last_authorized_parent_window_result=result,TR11_scientific_training_started=False,
    remaining_authorized_acceptance_launches=0)
latest['known_limitations']=[v for v in latest['known_limitations'] if 'Await human revised requirements' not in v]
latest['known_limitations'].append('The authorized600s engineering acceptance failed its full archive deadline; numerical restore passed. No extra acceptance launch or scientific training is authorized before actual acceptance.')
atomic_json(lp,latest)
pp=ROOT/'research/proposals/continuous_mainline_v1/PROGRESS_20261027.json';progress=read_json(pp)
backup=pp.with_name('PROGRESS.before-authorized-600s-closure-20261027.json');assert not backup.exists()
atomic_json(backup,progress)
progress.update(at=utcnow(),status='authorized_window_failed_closed_no_relaunch',no_active_controlled_jobs=True,
    scientific_training_started=False,new_actual_PPO_decisions=0,budget_snapshot=state['budget_used'],
    authorized_window_result=result,continuation=state['next_action'])
progress['failed_engineering'].append({'run_id':rid,'status':'failed','charged_GPU_job_seconds':attempts[0]['seconds'],
    'cause':failure['error'],'full_fresh_process_numerical_restore_passed':True})
progress['TR11']['science_config_not_yet_bound_to_actual_acceptance']=True
progress['next_distinct_component']=None
progress['latest_validation'].update(live_GPU_numeric_acceptance_pending=False,
    full_GPU_numeric_restore_passed=True,full_archive_route_acceptance_passed=False,
    no_extra_acceptance_launch_authorized=True)
atomic_json(pp,progress)
print({'run_id':rid,'terminal_verified':True,'overall_passed':False,'numerical_restore_passed':True,
    'ACKed_original_bytes':sum(a['bytes'] for a in acks),'expected_original_bytes':total_expected,
    'GPU_job_seconds':attempts[0]['seconds'],'new_games':0,'new_PPO_decisions':0,
    'TR11_started':False,'report':result})
