"""Admit only actual latest-B FP32/PPO/cold evidence, then allow original-state continuation."""
import copy,sys
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root));sys.path.insert(0,str(root/'scripts'))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.tr17_framework import validate_report,validate_manifest_local
from ptcg_lab.tr17_gpu_checks import validate_parity_metrics
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from tr17_control_support import reference
from tr17_science_pipeline import support

BASE=root/'research/autonomy/activations/TR17-full-scheme-AB-20261104'
DEST=BASE/'science-b001-recovery-20261105'
SCIENCE='20261105T035922Z_tr17-b-science-001_fe278e'

def main():
 with support('B_actual_full_input_numeric_PPO_cold_archive_delta_and_forward_admission'):
  state=read_json(root/'research/autonomy/state.json');phase=state['forward_phases']['TR17']
  if state.get('active_job') or state.get('active_run_id') or phase['scientific_training_admitted']:
   raise ValueError('Idle engineering terminal and scientific hold required')
  if phase['arms']['B']['latest_scientific_source']!=SCIENCE or phase['arms']['B']['actual_new_unique']!=8362:
   raise ValueError('Latest scientific B state changed; engineering state must never be adopted')
  case_path=BASE/'case-execution/tr17-b-latest-numeric-cut-001.json';case=read_json(case_path)
  if case['exit_code'] or not case['complete'] or not case['engineering_only']:
   raise ValueError('Actual completed disposable GPU case required')
  rid=case['run_id'];run=root/'runs'/rid;cfg=read_json(run/'config.json')
  if cfg['source_run_id']!=SCIENCE or cfg.get('TR17_engineering_case')!='cut' or not cfg['engineering_only']:
   raise ValueError('Actual latest-B independent disposable cut required')
  lease=read_json(run/'remote-job.json');validate_no_unreconciled_remote(root,{'remote_job':lease})
  metrics=read_json(run/'metrics.json');cold=read_json(run/'remote-results/framework-v2-cold-recovery.json')
  parity=read_json(run/'remote-results/TR17-real-input-parity.json')
  bptt=read_json(run/'remote-results/TR17-real-full-BPTT.json')
  nextstep=read_json(run/'remote-results/TR17-cold-next-step-comparison.json')
  exact=read_json(run/'remote-results/latest-exact-GPU-restore.json')
  refstep=read_json(run/'remote-results/TR17-next-step-reference.json')
  if not metrics['complete'] or metrics['scientific_decision_credit'] or not cold['complete'] or len(cold['two_points'])!=2:
   raise ValueError('Genuine disposable GPU role and two cold points required')
  validate_parity_metrics(parity)
  if not parity['complete'] or parity['real_decisions']!=8402 or not parity['full_complete_game_hidden_replay']:
   raise ValueError('All exact original8402 decisions must pass, without filtering')
  if not bptt['complete'] or not bptt['loss_on_second_decision_reaches_first_hidden'] or bptt['hidden_detached_or_TBPTT']:
   raise ValueError('Actual GRU/zone full BPTT proof incomplete')
  if not nextstep['complete'] or not nextstep['fresh_process'] or nextstep['cold_next_step_max_abs']>5e-6:
   raise ValueError('Actual cold next-step comparison failed')
  if nextstep['real_native_complete_decisions']!=8402 or refstep['uninterrupted_repeatability_max_abs']>5e-6:
   raise ValueError('Full8402 next-step/repeatability input differs')
  if not exact['complete'] or not exact['model_optimizer_all_RNG_exact'] or exact['source_run_id']!=SCIENCE or exact['version']!=108 or exact['actual_unique']!=847482:
   raise ValueError('Exact scientific latest-B CUDA restore was not verified')
  original_ref=read_json(DEST/'before/research/autonomy/state.json')['forward_phases']['TR17']['both_arm_acceptance']
  if sha256(root/original_ref['path'])!=original_ref['sha256']:raise ValueError('Prior real both-arm evidence changed')
  original=validate_report(read_json(root/original_ref['path']))
  runtime=cfg['framework_v3_manifest'];current=validate_manifest_local(root,{'framework_v3_manifest':runtime})['runtime_sources']
  prior=read_json(root/original['runtime_manifest']['path'])['runtime_sources']
  changed=sorted(k for k in set(current)|set(prior) if current.get(k)!=prior.get(k))
  expected=['ptcg_lab/tr17_fp32_norm.py','ptcg_lab/tr17_parity_diagnosis.py','ptcg_lab/tr17_policy_extensions.py',
            'ptcg_lab/tr17_scope.py','ptcg_lab/tr17_server.py','ptcg_lab/tr17_server_worker.py']
  if changed!=expected:raise ValueError('Unaccepted PPO/native/driver/serialization/environment change: '+repr(changed))
  binding=read_json(DEST/'NUMERICAL_PATH_CANDIDATE_BOUND.json')
  for name,digest in binding['candidate_source_hashes'].items():
   if current[name]!=digest:raise ValueError('Delivered numeric implementation differs')
  archive_case=read_json(BASE/'case-execution/tr17-b-numeric-latest-archive-001.json')
  if archive_case['exit_code'] or not archive_case['complete'] or not archive_case['engineering_only']:
   raise ValueError('Actual bounded CPU archive difference must complete before admission')
  output=root/'runs'/archive_case['run_id']
  archived=read_json(output/'metrics.json')
  if archived['source_run_id']!=rid:raise ValueError('Actual CPU archive proof belongs to a different source')
  if not archived['complete'] or not archived['all_full_original_hashes_verified'] or not archived['within_800_seconds']:
   raise ValueError('New latest complete archive/ACK/cadence delta incomplete')
  if archived['actual_unique']!=847482 or archived['latest_pending_decisions']!=8402 or not archived['checked_points'][-1]['partial_PPO']:
   raise ValueError('Disposable clone must preserve originalfull pending and positive partial state')
  index=read_json(root/'runs'/SCIENCE/'remote-results/recovery-v2.json')
  if sha256(root/'runs'/SCIENCE/'remote-results/recovery-v2.json')!='ac0b22cb99b844740711c89207061a849d4fc5050a9890f6af438ec1da74575a':
   raise ValueError('Original scientific source changed during engineering work')
  # Start from the initial general two-arm record, rather than carrying
  # A-specific v117/cursor/gap fields into the new B-specific admission.
  initial_path=BASE/'TR17_BOTH_ARM_ACCEPTANCE.json'
  if sha256(initial_path)!='5869cb3211b3dc37ba6d8895c36d4227023cae675d991f2a301e52079ef51719':
   raise ValueError('Initial real two-arm acceptance changed')
  result=copy.deepcopy(validate_report(read_json(initial_path)))
  result.update(at=utcnow(),runtime_manifest=runtime,framework_v3_manifest_sha256=runtime['sha256'],
   original_both_arm_GPU_native_history_privacy_and_clock_evidence_reused=original_ref,
   original_initial_two_arm_acceptance_reused=reference(root,initial_path),
   B_latest_numerical_candidate_binding=reference(root,DEST/'NUMERICAL_PATH_CANDIDATE_BOUND.json'),
   actual_new_B_GPU_difference_run=rid,actual_new_B_GPU_difference=reference(root,run/'metrics.json'),
   actual_new_B_full_input_parity=reference(root,run/'remote-results/TR17-real-input-parity.json'),
   actual_new_B_full_BPTT=reference(root,run/'remote-results/TR17-real-full-BPTT.json'),
   actual_new_B_two_point_cold=reference(root,run/'remote-results/framework-v2-cold-recovery.json'),
   actual_new_B_cold_next_step=reference(root,run/'remote-results/TR17-cold-next-step-comparison.json'),
   actual_new_B_full_archive=reference(root,output/'metrics.json'),
   actual_new_B_archive_catalog=reference(root,output/'verified-archive-catalog.json'),
   B_GPU_numeric_path='math_SDPA_and_strict_FP32_two_pass_LayerNorm',B_CPU_sampling_and_inference_original=True,
   same_B_forward_equation_parameters_Adam_schema_precision_and_PPO=True,
   original_A_runtime_not_reexecuted_and_endpoint_remains_sealed=True,
   B_frozen_metric_tolerance_unchanged=1e-4,cold_next_step_tolerance_unchanged=5e-6,
   all_engineering_scientific_decision_credit=0,engineering_checkpoints_never_scientific_source=True,
   actual_latest_scientific_source=SCIENCE,actual_latest_generation=index['points'][-1]['generation'],
   actual_latest_scientific_original_bytes_and_pending=read_json(DEST/'POSTFLIGHT_COMPLETE.json')['proof'],
   actual_latest_unique=847482,actual_stage_new_unique=8362,actual_latest_unoptimized_pending=8402,actual_latest_BO3_cursor=88,
   original_B_5007_766_GPU_seconds_failure_and_all_diagnostic_costs_retained=True,
   latest_exact_GPU_model_Adam_all_RNG_CPU_sampler_pending_and_cursor_restore_required_before_new_science=True,
   no_scientific_training_precedes_this_admission=False,original_initial_two_arm_admission_preceded_science=True,
   old_failures_fees_tickets_full_local_server_data_and_final_reserves_unchanged=True)
  validate_report(result)
  path=DEST/'TR17_FORWARD_B_NUMERIC_REPAIR_ACCEPTED.json'
  if path.exists():raise ValueError('Forward acceptance is immutable')
  atomic_json(path,result);ref=reference(root,path)
  phase.update(both_arm_acceptance=ref,accepted_runtime_manifest=runtime,forward_numerical_repair_acceptance=ref,
   forward_checkpoint_repair_acceptance=ref,scientific_training_admitted=True,
   next_action='Skip sealed A; resume only original scientific Bv108/847482/+8362/full8402 pending/cursor88, then fixed9750BO3.')
  phase['arms']['B'].update(status='numeric_delta_accepted_exact_latest_scientific_restore_pending',fresh_exact_GPU_restore_required=True)
  state.update(updated_at=utcnow(),status='ready_to_resume',current_phase='TR17_B_LATEST_v108_NUMERIC_REPAIR_ACCEPTED',next_action=phase['next_action'])
  atomic_json(root/'research/autonomy/state.json',state)
  print({'accepted':True,'proof':ref,'actual_scientific_B_source':SCIENCE,'remaining_B_unique':91638})

if __name__=='__main__':main()
