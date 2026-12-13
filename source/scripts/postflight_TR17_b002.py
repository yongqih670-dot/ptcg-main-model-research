"""Seal the latest complete failed B002 state without any scientific retry."""
import os,sys,time
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root));sys.path.insert(0,str(root/'scripts'))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.tr17_archive_audit import run as audit
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from tr17_control_support import reference,baseline_digest
from tr17_science_pipeline import support,update_volume

RID='20261105T085825Z_tr17-b-science-002_c35819'
BASE=root/'research/autonomy/activations/TR17-full-scheme-AB-20261104'
DEST=BASE/'science-b002-recovery-20261105'

def main():
 with support('B002_latest_full_state_failure_and_complete_archive_sealing'):
  state=read_json(root/'research/autonomy/state.json');phase=state['forward_phases']['TR17']
  if state.get('active_job') or state.get('active_run_id'):raise ValueError('One idle reconciled controller required')
  run=root/'runs'/RID;lease=read_json(run/'remote-job.json');validate_no_unreconciled_remote(root,{'remote_job':lease})
  attempts=read_json(run/'attempts.json');charge=attempts[-1]['counted_execution_seconds']
  if len(attempts)!=1 or attempts[-1]['status']!='failed':raise ValueError('Original failed attempt must remain')
  if charge+1800>28800 or time.time()+1800>lease['deadline_unix']:raise ValueError('Original bounded support allowance unavailable')
  if (DEST/'POSTFLIGHT_STARTED.json').exists():raise ValueError('Inspect existing support; never repeat silently')
  DEST.mkdir()
  for name in ['research/autonomy/state.json','research/autonomy/policy.json','research/autonomy/latest-continuation.json',
   'AGENTS.md','research/autonomy/CURRENT_GOAL.md','ptcg_lab/tr17_rl_core.py','ptcg_lab/tr17_policy_extensions.py',
   'ptcg_lab/tr17_fp32_norm.py','ptcg_lab/tr17_parity_diagnosis.py','ptcg_lab/tr17_train.py','ptcg_lab/tr17_gpu_checks.py']:
   p=DEST/'before'/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes((root/name).read_bytes())
  atomic_json(DEST/'POSTFLIGHT_STARTED.json',{'at':utcnow(),'original_GPU_seconds':charge,'original_attempts':reference(root,run/'attempts.json'),
   'maximum_support_seconds':1800,'no_new_GPU_science_raw_or_attempt':True})
  registration=DEST/'LATEST_STATE_REGISTRATION.json'
  failed=read_json(run/'remote-results/TR17-real-input-parity-failed.json')
  atomic_json(registration,{'at':utcnow(),'failed_run_id':RID,'recovery_index_sha256':sha256(run/'remote-results/recovery-v2.json'),
   'observed_failure':failed,'root_cause_observed':'Latestv110 CPU/GPU selected joint logp parity failed before next optimizer transaction; previous v108 equivalent FP32 repair is insufficient for this new state.',
   'fresh_exact_latest_GPU_restore_required_before_science':True,'original_failure_and_charges_retained':True})
  phase['scientific_training_admitted']=False
  state.update(status='recovering',current_phase='TR17_B_v110_NUMERICAL_SOURCE_DIAGNOSIS',next_action='Verify latest full state, then root-cause trace on all8335 complete pending; no scientific restart until original gates pass.')
  atomic_json(root/'research/autonomy/state.json',state)
  output=DEST/RID;output.mkdir();os.environ['PTCG_JOB_RUN_ID']=RID;os.environ['PTCG_JOB_DEADLINE_UNIX']=str(time.time()+1800)
  audit({'project_path':str(root),'source_run_id':RID,'failure_recovery':reference(root,registration),
   'baseline_update_digest':baseline_digest(root),'latest_only':True},output)
  proof=read_json(output/'metrics.json')
  if proof['actual_unique']!=864283 or proof['new_unique']!=25163 or proof['latest_pending_decisions']!=8335 or proof['latest_point']['generation']!=19 or not proof['within_800_seconds']:
   raise ValueError('Latest actual complete state differs from terminal observation')
  state=read_json(root/'research/autonomy/state.json');phase=state['forward_phases']['TR17'];entry=phase['arms']['B']
  if any(x['run_id']==RID for x in entry['accepted_segments']):raise ValueError('Never duplicate source credit')
  delta=proof['new_unique']-entry['actual_new_unique']
  if delta!=16801:raise ValueError('Science increment differs')
  entry['accepted_segments'].append({'run_id':RID,'new_decisions_this_segment':delta,'charged_GPU_seconds':charge,
   'proof':reference(root,output/'metrics.json'),'pending_decisions':8335,'source_attempt_failed':True,'fresh_exact_GPU_restore_required':True})
  entry.update(actual_new_unique=25163,latest_scientific_source=RID,latest_full_state_proof=reference(root,output/'metrics.json'),
   latest_server_version=110,status='latest_v110_full_CPU_verified_numeric_root_trace_required',fresh_exact_GPU_restore_required=True)
  phase['scientific_recovery_required']=reference(root,registration)
  state.update(updated_at=utcnow(),next_action='Only latest Bv110/864283/+25163/full8335pending/cursor179 after exact restore and accepted numerical difference; preserve A seal and fixed9750BO3.')
  atomic_json(root/'research/autonomy/state.json',state);update_volume(state)
  atomic_json(DEST/'POSTFLIGHT_COMPLETE.json',{'at':utcnow(),'complete':True,'source_run_id':RID,
   'proof':reference(root,output/'metrics.json'),'catalog':reference(root,output/'verified-archive-catalog.json'),
   'latest_unique':864283,'stage_unique':25163,'latest_unoptimized_pending':8335,'cursor':179,
   'all598_ACKs_and_latest_original_graph_verified':proof['archive_ACKs']==598,
   'original_GPU_seconds_8300_094_retained':True,'missing_archive_bytes':0,'fresh_GPU_and_numeric_delta_still_required':True})
  print({'verified':True,'latest_unique':864283,'B_new_unique':25163,'pending':8335,'cursor':179,'missing_bytes':0})

if __name__=='__main__':main()
