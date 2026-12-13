"""Seal only the requested pause after the existing finite executor exits."""
from pathlib import Path
import importlib.util,json,os,sys
import psutil
R=Path(__file__).resolve().parents[5];sys.path.insert(0,str(R));sys.path.insert(0,str(R/'scripts'))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from nt1_science_pipeline import support,update_volume,verify_delivery

def ref(path):return {'path':Path(path).relative_to(R).as_posix(),'sha256':sha256(path)}

def run():
 folder=Path(__file__).resolve().parent;base=folder.parent;rid='20261109T112313Z_nt1-d0-science-001_7aea65';source=R/'runs'/rid
 final=folder/'PAUSED_FINAL_RECEIPT.json'
 if final.exists():raise ValueError('Immutable pause already sealed')
 state_path=R/'research/autonomy/state.json';state=read_json(state_path)
 if state.get('active_job') or state.get('active_run_id'):raise ValueError('Original job accounting must finish first')
 identity=read_json(base/'FINITE_EXECUTION_STATUS.json')
 try:
  p=psutil.Process(identity['pid'])
  if p.is_running() and abs(p.create_time()-identity['create_time'])<.01:raise ValueError('Finite executor still alive')
 except psutil.NoSuchProcess:pass
 import msvcrt
 with (base/'finite-execution.lock').open('r+b') as lock:
  lock.seek(0);msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1);msvcrt.locking(lock.fileno(),msvcrt.LK_UNLCK,1)
 if state['controller_thread_id']!='00000000-0000-0000-0000-fcbc2c63864c':raise ValueError('Sole controller differs')
 authority=R/'research/autonomy/authorizations/NT1-user-pause-20261109.json'
 if read_json(authority)['verbatim_user_text']!='先暂停目前的工作' or not (R/'research/autonomy/STOP').exists():raise ValueError('Direct pause authority missing')
 validate_no_unreconciled_remote(R,{'remote_job':read_json(source/'remote-job.json')});verify_delivery()
 with support('user_requested_pause_original_state_verification_and_sealing'):
  proof_path=folder/'PRESERVED_STATE_VERIFICATION.json'
  if not proof_path.exists():
   spec=importlib.util.spec_from_file_location('nt1_pause_verification',folder/'verify_preserved_pause_state.py')
   module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);module.verify()
  proof=read_json(proof_path)
  if not proof['complete'] or proof['actual_new_complete_effective_unique']!=15191:raise ValueError('Stopped state preservation proof incomplete')
  # Materialize only captured original metadata; never invent a passed cold report.
  capture=read_json(folder/'TERMINAL_ORIGINAL_EVIDENCE_CAPTURE.json')
  for name,item in capture['files'].items():
   original=R/item['path'];target=source/'remote-results'/name
   if target.exists():
    if sha256(target)!=item['sha256']:raise ValueError('Existing terminal original evidence differs: '+name)
   else:target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(original.read_bytes())
  before=folder/'FINITE_EXECUTION_EXIT_ORIGINAL.json'
  if not before.exists():before.write_bytes((base/'FINITE_EXECUTION_STATUS.json').read_bytes())
  state=read_json(state_path);phase=state['forward_phases']['NT1'];arm=phase['arms']['D0'];point=proof['two_points'][-1]
  if state.get('active_job') or state.get('active_run_id'):raise ValueError('No new job may race pause sealing')
  attempts=read_json(source/'attempts.json');charged=sum(row.get('counted_execution_seconds',row['seconds']) for row in attempts)
  arm.update(actual_new_unique=15191,latest_scientific_source=rid,latest_server_version=122,
   latest_full_state_proof=ref(proof_path),paused_latest_state_proof=ref(proof_path),scientific_training_started=True,
   status='paused_by_user_partial_PPO_preserved',resume_requires_latest_exact_GPU_Adam_allRNG_partial_restore=True)
  arm.setdefault('reconciled_paused_segments',[]).append({'run_id':rid,'new_effective_unique':15191,
   'charged_GPU_job_seconds':charged,'proof':ref(proof_path),'original_attempt_status_and_exit_code_retained':True,
   'normal_fresh_GPU_cold_postflight_completed':False,'direct_resume_not_admitted':True})
  phase.update(status='paused',scientific_training_started=True,scientific_training_admitted=False,
   paused_by_user=True,paused_at=utcnow(),user_pause_authority=ref(authority),paused_latest_point=point,
   no_automatic_new_jobs=True,resume_requires_explicit_user_instruction=True)
  state.update(status='paused_by_user',current_phase='NT1_USER_PAUSED',current_user_pause=True,
   user_pause_authority=ref(authority),updated_at=utcnow(),
   next_action='Wait for explicit user resume. Preserve latest D0gen27/rev739/8322pending/partial2; no training, evaluation, engineering or candidate deployment. Original Goal remains paused.')
  atomic_json(state_path,state);update_volume(state)
  volume_path=R/'research/autonomy/CURRENT_VOLUME.json';volume=read_json(volume_path)
  for family in volume['families']:
   if family['hypothesis_id']=='NT1-D0':family['scientific_status']='paused_by_user'
  atomic_json(volume_path,volume);state=read_json(state_path);state['scale_ledger']=ref(volume_path);atomic_json(state_path,state)
  atomic_json(base/'FINITE_EXECUTION_STATUS.json',{**identity,'status':'user_paused','paused_at':utcnow(),
   'original_exit_receipt':ref(before),'pause_authority':ref(authority),'paused_state':ref(proof_path),
   'original_postflight_exit1_preserved_user_stop_gate_aborted_cold_check':True,'automatic_continuation':False})
  note='\n\n2026-11-09 direct user instruction "先暂停目前的工作" supersedes NT1 continuation until explicit user resume. Exact owned GPU6 service lease136/invocationecd00c9782364be68f8d2e5233292120 has stopped and its cgroup is absent/empty. D0 science001 '+rid+' is paused at v122/effective954435 (+15191 of100000), latest generation27/revision739, full8322pending/48completeBO3/cursor140/partial2 optimizersteps preserved; partial decisions are not credited. Both latest points26/27, every original archive ACK and full model/Adam/allRNG/CPU-sampler/pending semantics are verified. Original service exit1 and wrapper failure receipts remain: the training driver checkpointed normally for the user request; the same stop gate then aborted cold recovery before model restore. No new science, engineering or evaluation is admitted. D1 and frozen endpoint evaluation have not started. STOP and state user-pause gates remain; original Goal stays paused. Any future resume must use latest same-arm gen27/rev739, exact GPU/Adam/allRNG/CPU-sampler/partial-cursor restore, never original fork restart. Capacity hardlink preparation remains UNACCEPTED/undeployed; no data deduplication or production source change occurred. Full local/server original data and all costs/counts retained. Proof: '+proof_path.relative_to(R).as_posix()+' (sha256 '+sha256(proof_path)+').\n'
  docs=[]
  for name in ('AGENTS.md','research/autonomy/CURRENT_GOAL.md'):
   target=R/name;data=target.read_bytes();backup=folder/(target.name+'.before-user-pause.bin')
   if backup.exists():raise ValueError('Pause documentation backup already exists')
   backup.write_bytes(data);target.write_bytes(data+note.encode('utf-8'));docs.append({'path':name,'before':ref(backup),'after_sha256':sha256(target)})
  atomic_json(folder/'DOCUMENTATION_PAUSE_APPEND.json',{'at':utcnow(),'authority':ref(authority),'files':docs,'authority_not_expanded':True})
 # Include the completed support timer in final accounting.
 state=read_json(state_path);phase=state['forward_phases']['NT1'];used=state['budget_used'];baseline=phase['baseline_budget_used']
 result={'at':utcnow(),'status':'paused_by_direct_user','complete_pause_preservation':True,'pause_authority':ref(authority),
  'run_id':rid,'preserved_state':ref(folder/'PRESERVED_STATE_VERIFICATION.json'),
  'D0_new_complete_effective_unique':15191,'D0_target_remaining':84809,'D1_new_scientific_decisions':0,'evaluation_new_BO3':0,
  'latest_version':122,'latest_model_revision':739,'latest_generation':27,'pending_complete_decisions':8322,'partial_optimizer_steps_preserved':2,
  'owned_GPU_service_stopped_empty_cgroup':True,'local_finite_executor_exited_lock_released':True,
  'original_attempts':ref(source/'attempts.json'),'original_terminal':ref(source/'remote-terminal.json'),
  'budget_used_snapshot':used,'NT1_actual_charged_hours':{'GPU_job_hours':used['gpu_job_wall_hours']-baseline['gpu_job_wall_hours'],
   'CPU_job_hours':used['cpu_job_wall_hours']-baseline['cpu_job_wall_hours']},
  'all_original_fees_failures_counts_retained':True,'full_original_data_local_server_retained':True,
  'automatic_resume':False,'original_Goal_unchanged_paused':True,'champion_changed':False,'submission_made':False}
 atomic_json(final,result);state=read_json(state_path);state['forward_phases']['NT1']['pause_receipt']=ref(final);atomic_json(state_path,state)
 continuation=R/'research/autonomy/latest-continuation.json';row=read_json(continuation)
 row.update(at=utcnow(),current_phase=state['current_phase'],active_run_id=None,active_job_identity=None,active_exec_session_id=None,
  NT1=state['forward_phases']['NT1'],budget_snapshot=state['budget_used'],next_action=state['next_action'],
  NT1_user_pause={'authority':ref(authority),'sealed':True,'receipt':ref(final),'automatic_continuation_prohibited':True},
  platform_original_Goal_still_paused_incomplete=True)
 row['NT1_latest_audited_live_scientific_observation']={'at':utcnow(),'scope':'Terminal user-paused state, not live.','proof':ref(folder/'PRESERVED_STATE_VERIFICATION.json'),
  'run_id':rid,'generation':27,'version':122,'model_revision':739,'stage_new_effective_unique':15191,'pending_complete_decisions':8322,'partial_positive_optimizer_steps':2}
 atomic_json(continuation,row)
 return {'status':'paused','receipt':ref(final),'D0_new_effective_unique':15191,'latest_partial_steps':2,'no_active_jobs':True}

if __name__=='__main__':print(json.dumps(run(),ensure_ascii=False))
