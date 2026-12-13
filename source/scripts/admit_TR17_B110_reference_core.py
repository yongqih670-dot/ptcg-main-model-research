"""Admit the real reference-core delta, including original GPU-leaf Adam updates."""
import copy,io,sys
from pathlib import Path
import torch
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root));sys.path.insert(0,str(root/'scripts'))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.archive_compressed import verify_archive
from ptcg_lab.tr17_framework import validate_report,validate_manifest_local
from ptcg_lab.tr17_gpu_checks import validate_parity_metrics
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from tr17_control_support import reference
from tr17_science_pipeline import support

BASE=root/'research/autonomy/activations/TR17-full-scheme-AB-20261104'
DEST=BASE/'science-b002-recovery-20261105'
SCIENCE='20261105T085825Z_tr17-b-science-002_c35819'

def model_payload(run,point):
 ref=point['model']['object'];records=[read_json(p) for p in (run/'online-archive'/run.name/'acks').glob('*.json')]
 ack=next(a for a in records if a['sha256']==ref['sha256'] and a['object']==ref['path'])
 if ack['bytes']!=ref['bytes']:raise ValueError('Exact original model/Adam bytes differ')
 return torch.load(io.BytesIO(verify_archive(run/'online-archive',ack,collect=True)),map_location='cpu',weights_only=False)

def actual_GPU_leaf_updates(source,cut):
 from ptcg_lab.tr17_rl_core import load_full_actor
 from ptcg_lab.tr17_policy_extensions import value_parameter
 before_index=read_json(source/'remote-results/recovery-v2.json');after_index=read_json(cut/'remote-results/recovery-v2.json')
 before=model_payload(source,before_index['points'][-1]);after=model_payload(cut,after_index['points'][-1])
 cfg=read_json(source/'config.json');training=read_json(root/cfg['training_config_template'])
 model,_,_=load_full_actor(root/training['bundle_path'],training['parent_model_sha256'],'cpu',reset_value=False,model_extensions=training['model_extensions'])
 names=[n for n,p in model.named_parameters() if p.requires_grad and not value_parameter(n)]
 names.extend(n for n,p in model.named_parameters() if p.requires_grad and value_parameter(n))
 ids=[i for group in before['optimizer']['param_groups'] for i in group['params']]
 after_ids=[i for group in after['optimizer']['param_groups'] for i in group['params']]
 if len(names)!=len(ids) or ids!=after_ids:raise ValueError('Original Adam parameter grouping changed')
 result={}
 for name in ['base.blocks.0.qkv.weight','base.blocks.3.ffn.0.weight']:
  pid=ids[names.index(name)];left=before['optimizer']['state'][pid];right=after['optimizer']['state'][pid]
  old=float(left['step']);new=float(right['step']);delta=float((after['model'][name]-before['model'][name]).abs().max())
  if new!=old+1 or not delta>0 or not torch.isfinite(after['model'][name]).all():
   raise ValueError('Inherited original CUDA leaf did not receive a real cross-device gradient: '+name)
  result[name]={'Adam_step_before':old,'Adam_step_after':new,'weight_max_abs_change':delta,
   'original_CUDA_parameters_retained_by_unchanged_driver_and_optimizer':True}
 return {'complete':True,'actual_differentiable_CPU_core_to_original_CUDA_leaf_updates':result,
  'source_model_sha256':before_index['points'][-1]['model']['object']['sha256'],
  'engineering_model_sha256':after_index['points'][-1]['model']['object']['sha256']}

def main():
 with support('B110_actual_reference_core_cross_device_Adam_and_forward_admission'):
  state=read_json(root/'research/autonomy/state.json');phase=state['forward_phases']['TR17'];entry=phase['arms']['B']
  if state.get('active_job') or state.get('active_run_id') or phase['scientific_training_admitted']:raise ValueError('Idle held science required')
  if entry['latest_scientific_source']!=SCIENCE or entry['actual_new_unique']!=25163:raise ValueError('Latest scientific source changed')
  case_path=BASE/'case-execution/tr17-b-v110-reference-cut-001.json';case=read_json(case_path)
  if case['exit_code'] or not case['complete'] or not case['engineering_only']:raise ValueError('Actual completed disposable GPU cut required')
  run=root/'runs'/case['run_id'];cfg=read_json(run/'config.json')
  if cfg['source_run_id']!=SCIENCE or cfg.get('TR17_engineering_case')!='cut':raise ValueError('Wrong latest science clone')
  lease=read_json(run/'remote-job.json');validate_no_unreconciled_remote(root,{'remote_job':lease})
  parity=read_json(run/'remote-results/TR17-real-input-parity.json');validate_parity_metrics(parity)
  if not parity['complete'] or parity['real_decisions']!=8335 or not parity['full_complete_game_hidden_replay']:raise ValueError('Actual full8335 parity incomplete')
  bptt=read_json(run/'remote-results/TR17-real-full-BPTT.json');cold=read_json(run/'remote-results/framework-v2-cold-recovery.json')
  nextstep=read_json(run/'remote-results/TR17-cold-next-step-comparison.json');exact=read_json(run/'remote-results/latest-exact-GPU-restore.json')
  metrics=read_json(run/'metrics.json')
  progress=read_json(run/'remote-results/progress.json')
  if not progress['PPO_device'].startswith('cuda') or progress['model_state_revision']<=171:
   raise ValueError('Actual original CUDA learner positive update required')
  if not metrics['complete'] or metrics['scientific_decision_credit'] or not bptt['complete'] or bptt['hidden_detached_or_TBPTT']:
   raise ValueError('Real positive complete-game BPTT and zero science credit required')
  if not cold['complete'] or len(cold['two_points'])!=2 or not nextstep['complete'] or not nextstep['fresh_process'] or nextstep['real_native_complete_decisions']!=8335 or nextstep['cold_next_step_max_abs']>5e-6 or nextstep['uninterrupted_repeatability_max_abs']>5e-6:
   raise ValueError('Actual two-point/cold-next-step/repeatability proof incomplete')
  if not exact['complete'] or not exact['model_optimizer_all_RNG_exact'] or exact['source_run_id']!=SCIENCE or exact['version']!=110 or exact['actual_unique']!=864283:
   raise ValueError('Exact original v110 GPU restoration not verified')
  archive_case_path=BASE/'case-execution/tr17-b-v110-reference-archive-001.json';archive_case=read_json(archive_case_path)
  if archive_case['exit_code'] or not archive_case['complete']:raise ValueError('Actual bounded latest CPU archive difference required')
  output=root/'runs'/archive_case['run_id'];archive=read_json(output/'metrics.json')
  if archive['source_run_id']!=run.name or not archive['all_full_original_hashes_verified'] or not archive['within_800_seconds'] or archive['actual_unique']!=864283 or archive['latest_pending_decisions']!=8335 or not archive['checked_points'][-1]['partial_PPO']:
   raise ValueError('Exact new latest recovery graph/ACK/cadence proof incomplete')
  runtime=cfg['framework_v3_manifest'];current=validate_manifest_local(root,{'framework_v3_manifest':runtime})['runtime_sources']
  original_ref=read_json(DEST/'before/research/autonomy/state.json')['forward_phases']['TR17']['both_arm_acceptance']
  if sha256(root/original_ref['path'])!=original_ref['sha256']:raise ValueError('Prior accepted numerical/clock proof changed')
  prior=read_json(root/read_json(root/original_ref['path'])['runtime_manifest']['path'])['runtime_sources']
  changed=sorted(k for k in set(prior)|set(current) if prior.get(k)!=current.get(k))
  if changed!=['ptcg_lab/tr17_numerical_trace.py','ptcg_lab/tr17_policy_extensions.py','ptcg_lab/tr17_reference_core.py','ptcg_lab/tr17_server_worker.py']:
   raise ValueError('Unaccepted scientific driver/PPO/native/environment/state-format difference')
  leaves=actual_GPU_leaf_updates(root/'runs'/SCIENCE,run)
  leaf_path=DEST/'REFERENCE_CORE_ORIGINAL_GPU_LEAF_GRADIENTS.json';atomic_json(leaf_path,{'at':utcnow(),**leaves})
  initial_path=BASE/'TR17_BOTH_ARM_ACCEPTANCE.json'
  if sha256(initial_path)!='5869cb3211b3dc37ba6d8895c36d4227023cae675d991f2a301e52079ef51719':raise ValueError('Original initial acceptance changed')
  result=copy.deepcopy(validate_report(read_json(initial_path)))
  result.update(at=utcnow(),runtime_manifest=runtime,framework_v3_manifest_sha256=runtime['sha256'],
   original_initial_both_arm_evidence_reused=reference(root,initial_path),prior_native_clock_privacy_history_evidence_reused=original_ref,
   source_localizing_diagnosis=reference(root,DEST/'SOURCE_TRACE_REGISTERED.json'),reference_core_candidate=reference(root,DEST/'REFERENCE_CORE_CANDIDATE_REGISTERED.json'),
   actual_B_latest_GPU_case=reference(root,case_path),actual_B_full_input_parity=reference(root,run/'remote-results/TR17-real-input-parity.json'),
   actual_B_full_BPTT=reference(root,run/'remote-results/TR17-real-full-BPTT.json'),
   actual_B_two_point_cold=reference(root,run/'remote-results/framework-v2-cold-recovery.json'),actual_B_cold_next_step=reference(root,run/'remote-results/TR17-cold-next-step-comparison.json'),
   actual_CPU_full_archive=reference(root,output/'metrics.json'),actual_CPU_archive_catalog=reference(root,output/'verified-archive-catalog.json'),
   original_GPU_leaf_cross_device_Adam_updates=reference(root,leaf_path),
   B_inherited_trunk_placement='CPU original FP32 reference including default CPU SDPA, differentiably linked to original CUDA parameters',
   B_GPU_zone_GRU_residual_value_head_and_Adam_retained=True,B_CPU_sampling_and_A_unmodified=True,
   no_parameter_detach_learned_cache_precision_schema_or_PPO_change=True,
   actual_latest_scientific_source=SCIENCE,actual_latest_version=110,actual_latest_generation=19,actual_latest_unique=864283,
   actual_B_stage_new_unique=25163,actual_latest_unoptimized_pending=8335,actual_latest_BO3_cursor=179,
   actual_latest_scientific_full_original_state=entry['latest_full_state_proof'],
   actual_scientific_resume_must_not_adopt_engineering_updates=True,
   mandatory_latest_GPU_model_Adam_all_RNG_CPU_sampler_pending_and_cursor_restore_before_new_science=True,
   original_B002_failure_GPU_seconds_8300_094_and_all_other_failures_and_costs_preserved=True,
   frozen_parity_tolerance_unchanged=1e-4,cold_next_step_tolerance_unchanged=5e-6,
   no_scientific_training_precedes_this_admission=False,original_initial_two_arm_admission_preceded_science=True,
   science_targets_final_reserves_sharing_hardware_owned_storage_800s_limits_unchanged=True)
  validate_report(result)
  path=DEST/'TR17_FORWARD_REFERENCE_CORE_REPAIR_ACCEPTED.json'
  if path.exists():raise ValueError('Immutable forward acceptance already exists')
  atomic_json(path,result);ref=reference(root,path)
  phase.update(both_arm_acceptance=ref,accepted_runtime_manifest=runtime,forward_numerical_repair_acceptance=ref,
   forward_checkpoint_repair_acceptance=ref,scientific_training_admitted=True,
   next_action='Skip sealed A; resume only original scientific Bv110/864283/+25163/full8335 pending/cursor179, then fixed9750BO3.')
  entry.update(status='reference_core_accepted_latest_scientific_restore_pending',fresh_exact_GPU_restore_required=True)
  state.update(updated_at=utcnow(),status='ready_to_resume',current_phase='TR17_B_v110_REFERENCE_CORE_REPAIR_ACCEPTED',next_action=phase['next_action'])
  atomic_json(root/'research/autonomy/state.json',state)
  print({'accepted':True,'proof':ref,'remaining_B_unique':74837,'original_CUDA_leaf_gradient_proof':leaves})

if __name__=='__main__':main()
