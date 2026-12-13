"""Seal latest failed B state and accounting without starting training."""
import os, sys, time
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root));sys.path.insert(0,str(root/'scripts'))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.tr17_archive_audit import run as audit
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from tr17_control_support import reference,baseline_digest
from tr17_science_pipeline import support,update_volume

RID='20261105T035922Z_tr17-b-science-001_fe278e'
base=root/'research/autonomy/activations/TR17-full-scheme-AB-20261104'
dest=base/'science-b001-recovery-20261105'

def main():
 with support('B_parity_failure_latest_full_CPU_state_and_accounting'):
  state=read_json(root/'research/autonomy/state.json')
  if state.get('active_job') or state.get('active_run_id'):raise ValueError('One reconciled task only')
  run=root/'runs'/RID;lease=read_json(run/'remote-job.json')
  validate_no_unreconciled_remote(root,{'remote_job':lease})
  attempts=read_json(run/'attempts.json');charge=attempts[-1]['counted_execution_seconds']
  if len(attempts)!=1 or attempts[-1]['status']!='failed':raise ValueError('Original failed attempt required')
  if charge+1800>28800 or time.time()+1800>lease['deadline_unix']:raise ValueError('Original bounded support unavailable')
  dest.mkdir(exist_ok=True)
  if (dest/'POSTFLIGHT_STARTED.json').exists():raise ValueError('Inspect existing support first')
  for name in ['research/autonomy/state.json','research/autonomy/policy.json','research/autonomy/latest-continuation.json',
   'ptcg_lab/tr17_gpu_checks.py','ptcg_lab/tr17_policy_extensions.py','ptcg_lab/tr17_rl_core.py','ptcg_lab/tr17_train.py',
   'scripts/tr17_science_pipeline.py','scripts/launch_TR17_science.py',
   'research/autonomy/activations/TR17-full-scheme-AB-20261104/FINITE_EXECUTION_STATUS.json',
   'research/autonomy/activations/TR17-full-scheme-AB-20261104/FINITE_EXECUTION_SOURCE_MANIFEST.json']:
   p=dest/'before'/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes((root/name).read_bytes())
  atomic_json(dest/'POSTFLIGHT_STARTED.json',{'at':utcnow(),'original_GPU_seconds':charge,'maximum_support_seconds':1800,
   'original_attempts_sha256':sha256(run/'attempts.json'),'no_new_raw_attempt_GPU_or_science':True})
  registration=dest/'LATEST_STATE_REGISTRATION.json'
  atomic_json(registration,{'at':utcnow(),'failed_run_id':RID,'recovery_index_sha256':sha256(run/'remote-results/recovery-v2.json'),
   'root_cause_observed':'Frozen selected CPU/GPU logp parity gate failed at v108 before second PPO update; numerical source under investigation.',
   'fresh_exact_latest_GPU_restore_required_before_science':True,'original_failure_and_charges_retained':True})
  output=dest/RID;output.mkdir()
  os.environ['PTCG_JOB_RUN_ID']=RID;os.environ['PTCG_JOB_DEADLINE_UNIX']=str(time.time()+1800)
  audit({'project_path':str(root),'source_run_id':RID,'failure_recovery':reference(root,registration),
   'baseline_update_digest':baseline_digest(root),'latest_only':True},output)
  proof=read_json(output/'metrics.json')
  if proof['actual_unique']!=847482 or proof['new_unique']!=8362 or proof['latest_pending_decisions']!=8402 or not proof['within_800_seconds']:
   raise ValueError('Actual latest full B state differs')
  if proof['latest_point']['generation']!=13:raise ValueError('Latest generation differs')
  state=read_json(root/'research/autonomy/state.json');phase=state['forward_phases']['TR17'];entry=phase['arms']['B']
  if entry['actual_new_unique'] or entry.get('accepted_segments'):raise ValueError('Do not duplicate an accepted segment')
  entry.setdefault('accepted_segments',[]).append({'run_id':RID,'new_decisions_this_segment':8362,
   'charged_GPU_seconds':charge,'proof':reference(root,output/'metrics.json'),'pending_decisions':8402,
   'source_attempt_failed':True,'fresh_exact_GPU_restore_required':True})
  entry.update(actual_new_unique=8362,latest_scientific_source=RID,latest_full_state_proof=reference(root,output/'metrics.json'),
   latest_server_version=108,status='latest_CPU_verified_frozen_parity_repair_required',fresh_exact_GPU_restore_required=True)
  phase.update(scientific_training_admitted=False,scientific_recovery_required=reference(root,registration))
  state.update(status='recovering',current_phase='TR17_B_v108_NUMERICAL_PARITY_REPAIR_REQUIRED',updated_at=utcnow(),
   next_action='Preserve latest B v108/847482,8402 complete pending; diagnose and pass unchanged1e-4 CPU/GPU parity before continuation.')
  # Exact wrapper overhead was outside the already charged controlled child.
  fees=[]
  for label in ['tr17-live-clock-Linux-difference-001','tr17-a-science-003','tr17-b-science-001']:
   p=base/f'case-execution/{label}.json';r=read_json(p)
   fees.append({'evidence':reference(root,p),'additional_CPU_seconds':max(0,r['wrapper_seconds']-r['charged_seconds'])})
  overhead=dest/'RECONCILED_WRAPPER_CPU_OVERHEAD.json'
  amount=sum(x['additional_CPU_seconds'] for x in fees)
  atomic_json(overhead,{'at':utcnow(),'complete':True,'additional_CPU_seconds':amount,'cases':fees,
   'already_posted_child_GPU_CPU_costs_excluded':True,'charged_exactly_once':True,'original_receipts_unchanged':True})
  state['budget_used']['cpu_job_wall_hours']+=amount/3600
  phase.setdefault('terminal_support_CPU_receipts',[]).append(reference(root,overhead))
  atomic_json(root/'research/autonomy/state.json',state);update_volume(state)
  atomic_json(dest/'POSTFLIGHT_COMPLETE.json',{'at':utcnow(),'complete':True,'source_run_id':RID,
   'proof':reference(root,output/'metrics.json'),'catalog':reference(root,output/'verified-archive-catalog.json'),
   'latest_unique':847482,'stage_unique':8362,'latest_unoptimized_pending':8402,'cursor':88,
   'original_GPU_seconds_5007_766_retained':True,'wrapper_CPU_overhead':reference(root,overhead),
   'fresh_exact_GPU_restore_and_frozen_parity_still_required':True})
  continuation=read_json(root/'research/autonomy/latest-continuation.json')
  continuation['pending_CPU_support_accounting']={'status':'applied_once','receipt':reference(root,overhead)}
  atomic_json(root/'research/autonomy/latest-continuation.json',continuation)
  print({'complete':True,'actual_B_unique':847482,'B_new_unique':8362,'pending':8402,'CPU_overhead_posted':amount})

if __name__=='__main__':main()
