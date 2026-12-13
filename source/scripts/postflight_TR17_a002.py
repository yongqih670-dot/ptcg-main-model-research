"""Complete latest failed-raw CPU verification; preserve all old costs and data."""
import os,sys,time,json
from pathlib import Path
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root));sys.path.insert(0,str(root/'scripts'))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.tr17_archive_audit import run as audit
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from tr17_control_support import reference,baseline_digest
from tr17_science_pipeline import update_volume
RID='20261104T180235Z_tr17-a-science-002_fe33c2';run=root/'runs'/RID
base=root/'research/autonomy/activations/TR17-full-scheme-AB-20261104';dest=base/'science-a002-recovery-20261105'

def main():
 began=time.monotonic();state=read_json('research/autonomy/state.json')
 if state.get('active_job') or state.get('active_run_id'):raise ValueError('One controller/task; previous raw must be closed')
 lease=read_json(run/'remote-job.json');validate_no_unreconciled_remote(root,{'remote_job':lease})
 attempts=read_json(run/'attempts.json');charge=attempts[-1]['counted_execution_seconds']
 if charge+1800>28800 or time.time()+1800>lease['deadline_unix']:raise ValueError('Original failed raw support allowance insufficient')
 if (dest/'POSTFLIGHT_STARTED.json').exists():raise ValueError('Inspect previous finite support before continuation')
 probe=read_json(dest/'READONLY_RECOVERY_AND_CAPABILITY.json')
 if probe['complete_postcheckpoint_BO3'] or probe['latest_point_generation']!=76:raise ValueError('Additional complete tail requires explicit preservation')
 for name in ['research/autonomy/state.json','research/autonomy/policy.json','research/autonomy/latest-continuation.json',
  'ptcg_lab/active_clock.py','ptcg_lab/tr17_clock_health.py','ptcg_lab/tr17_server_agent.py','ptcg_lab/tr17_prepare.py',
  'ptcg_lab/tr17_server.py','ptcg_lab/tr17_cadence_acceptance.py','scripts/tr17_control_support.py',
  'research/autonomy/activations/TR17-full-scheme-AB-20261104/FINITE_EXECUTION_STATUS.json',
  'research/autonomy/activations/TR17-full-scheme-AB-20261104/FINITE_EXECUTION_SOURCE_MANIFEST.json']:
  p=dest/'before'/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes((root/name).read_bytes())
 deadline=time.time()+1800
 atomic_json(dest/'POSTFLIGHT_STARTED.json',{'at':utcnow(),'maximum_CPU_seconds':1800,'original_GPU_seconds':charge,
  'original_attempts_sha256':sha256(run/'attempts.json'),'no_new_raw_attempt_service_or_science':True})
 try:
  registration=dest/'LATEST_STATE_REGISTRATION.json'
  atomic_json(registration,{'at':utcnow(),'failed_run_id':RID,'recovery_index_sha256':sha256(run/'remote-results/recovery-v2.json'),
   'root_cause':'Active clock record stale31.825704seconds; durable clock fsync publication reached49.438194seconds.',
   'fresh_exact_latest_GPU_restore_required_before_science':True,'all_checkpoint_gaps_within800_seconds':True,
   'original_failure_and_charges_retained':True})
  output=dest/RID;output.mkdir();os.environ['PTCG_JOB_RUN_ID']=RID;os.environ['PTCG_JOB_DEADLINE_UNIX']=str(deadline)
  audit({'project_path':str(root),'source_run_id':RID,'failure_recovery':reference(root,registration),
   'baseline_update_digest':baseline_digest(root),'latest_only':True},output)
  proof=read_json(output/'metrics.json')
  if proof['actual_unique']!=921942 or proof['new_unique']!=82822 or proof['latest_pending_decisions']!=0 or not proof['within_800_seconds']:
   raise ValueError('Actual complete latest state differs')
  interruption={'source_run_id':RID,'source_index_sha256':proof['source_v2_index_sha256'],'source_generation':76,
   'inflight_sha256':probe['inflight_sha256'],'series_id':463,'next_series_id_after_exclusion':464,
   'unfinished_BO3_not_training_data':True,'evidence':reference(root,dest/'READONLY_RECOVERY_AND_CAPABILITY.json')}
  state=read_json('research/autonomy/state.json');phase=state['forward_phases']['TR17'];entry=phase['arms']['A']
  delta=proof['new_unique']-entry['actual_new_unique']
  if delta!=66274:raise ValueError('Scientific incremental count differs')
  entry.setdefault('accepted_segments',[]).append({'run_id':RID,'new_decisions_this_segment':delta,
   'charged_GPU_seconds':charge,'proof':reference(root,output/'metrics.json'),'pending_decisions':0,
   'source_attempt_failed':True,'fresh_exact_GPU_restore_required':True})
  entry.update(actual_new_unique=82822,latest_scientific_source=RID,latest_full_state_proof=reference(root,output/'metrics.json'),
   latest_server_version=117,status='latest_CPU_verified_clock_repair_and_GPU_restore_required',failed_source_interruption=interruption)
  phase.update(scientific_training_admitted=False,scientific_recovery_required=reference(root,registration))
  state.update(status='recovering',current_phase='TR17_A_v117_CLOCK_HEALTH_REPAIR_REQUIRED',updated_at=utcnow(),
   next_action='Repair clock health disk-sync coupling; exact latestv117/921942 restore, exclude unfinished463 and continue fixed targets.')
  atomic_json(root/'research/autonomy/state.json',state);update_volume(state)
  atomic_json(dest/'POSTFLIGHT_COMPLETE.json',{'at':utcnow(),'complete':True,'source_run_id':RID,
   'proof':reference(root,output/'metrics.json'),'catalog':reference(root,output/'verified-archive-catalog.json'),
   'all1677_original_ACKs_verified':True,'missing_original_objects':0,'new_original_bytes_transferred':0,
   'latest_unique':921942,'stage_unique':82822,'unfinished_series_exclusion':interruption,
   'fresh_exact_GPU_restore_still_required':True})
  print({'complete':True,'actual_unique':921942,'new_unique':82822,'remaining_A':17178,'missing_archive_bytes':0})
 finally:
  seconds=time.monotonic()-began;state=read_json('research/autonomy/state.json')
  cost=dest/'POSTFLIGHT_CPU_ACCOUNTING.json'
  atomic_json(cost,{'at':utcnow(),'measured_CPU_seconds':seconds,'original_GPU_seconds_unchanged':charge,
   'within1800_support_and_original8h24h':seconds<=1800 and seconds+charge<=28800 and time.time()<lease['deadline_unix']})
  state['budget_used']['cpu_job_wall_hours']+=seconds/3600
  state['forward_phases']['TR17'].setdefault('terminal_support_CPU_receipts',[]).append(reference(root,cost))
  atomic_json(root/'research/autonomy/state.json',state)

if __name__=='__main__':main()
