"""Bind measured CPU engineering differences to the reused real GPU proof."""
import copy,hashlib,json,sys,difflib
from pathlib import Path
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root));sys.path.insert(0,str(root/'scripts'))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.tr17_framework import validate_report,validate_manifest_local
from tr17_control_support import reference
from tr17_science_pipeline import support
base=root/'research/autonomy/activations/TR17-full-scheme-AB-20261104';dest=base/'science-a001-recovery-20261105'
CPU_RUN='20261104T175945Z_tr17-checkpoint-reserve-difference-001_9829d1'

def verify_only_engineering_driver_changes():
 old=(dest/'before/ptcg_lab/tr17_train.py').read_text(encoding='utf8');new=(root/'ptcg_lab/tr17_train.py').read_text(encoding='utf8')
 reversed=new.replace('    from .tr17_checkpoint_reserve import CheckpointReserve\n    checkpoint_budget=CheckpointReserve()\n    unstaged_bytes=0;unstaged_references=0', '    unstaged_bytes=0')
 reversed=reversed.replace('    def checkpoint_reserve():\n        return checkpoint_budget.estimate(unstaged_bytes,unstaged_references,backend.sealed_state!=(version,model_revision))',
  '    def checkpoint_reserve():\n        model_bytes=64*2**20 if backend.sealed_state!=(version,model_revision) else 0\n        predicted=2*(unstaged_bytes+model_bytes)/(4*2**20)\n        return max(60,save_seconds*1.5+10,predicted*1.3+10)')
 reversed=reversed.replace('nonlocal last_cp,archive_state,save_seconds,recovery,unstaged_bytes,unstaged_references','nonlocal last_cp,archive_state,save_seconds,recovery,unstaged_bytes')
 reversed=reversed.replace('        last_cp=time.monotonic();save_seconds=last_cp-began\n        checkpoint_budget.observe(save_seconds);unstaged_bytes=0;unstaged_references=0',
  '        last_cp=time.monotonic();save_seconds=last_cp-began;unstaged_bytes=0')
 reversed=reversed.replace('                unstaged_references+=2\n','')
 if reversed!=old:raise ValueError('Training driver has an unreviewed mathematical or sampling change')
 diff=''.join(difflib.unified_diff(old.splitlines(True),new.splitlines(True),fromfile='original/tr17_train.py',tofile='forward/tr17_train.py'))
 (dest/'checkpoint-reserve-driver.diff').write_text(diff,encoding='utf8')
 return {'only_engineering_reserve_and_staging_counters_changed':True,
  'canonical_reversal_identical_to_original_driver':True,'diff':reference(root,dest/'checkpoint-reserve-driver.diff')}

def main():
 with support('forward_checkpoint_repair_source_binding_and_admission'):
  state=read_json(root/'research/autonomy/state.json');phase=state['forward_phases']['TR17']
  if state.get('active_job') or state.get('active_run_id') or phase['scientific_training_admitted']:raise ValueError('Closed jobs and explicit recovery hold required')
  proof_ref=phase['arms']['A']['latest_full_state_proof'];proof=read_json(root/proof_ref['path'])
  if sha256(root/proof_ref['path'])!=proof_ref['sha256'] or proof['actual_unique']!=855668 or proof['latest_pending_decisions']!=6957 or not proof['all_full_original_hashes_verified']:
   raise ValueError('Actual complete latest positive state differs')
  cpu=read_json(root/'runs'/CPU_RUN/'metrics.json')
  if not cpu['complete'] or cpu['optimizer_steps_executed'] or cpu['new_native_samples'] or not cpu['exact_source_codec_roundtrip']:
   raise ValueError('Actual zero-update CPU difference acceptance incomplete')
  original_ref=read_json(dest/'before/research/autonomy/state.json')['forward_phases']['TR17']['both_arm_acceptance']
  if sha256(root/original_ref['path'])!=original_ref['sha256']:raise ValueError('Original real two-arm GPU acceptance changed')
  original=validate_report(read_json(root/original_ref['path']))
  new_ref=read_json(base/'GPU_CANDIDATES_PREPARED.json')['runtime_manifest']
  if cpu['runtime_manifest']!=new_ref:raise ValueError('Actual CPU case runtime differs')
  current=validate_manifest_local(root,{'framework_v3_manifest':new_ref})
  old=read_json(root/original['runtime_manifest']['path'])
  changed=sorted(n for n in set(old['runtime_sources'])|set(current['runtime_sources']) if old['runtime_sources'].get(n)!=current['runtime_sources'].get(n))
  if changed!=['ptcg_lab/tr17_cadence_acceptance.py','ptcg_lab/tr17_checkpoint_reserve.py','ptcg_lab/tr17_train.py']:
   raise ValueError('Unaccepted model, PPO, native, format or environment difference')
  driver=verify_only_engineering_driver_changes()
  result=copy.deepcopy(original)
  result.update(at=utcnow(),runtime_manifest=new_ref,framework_v3_manifest_sha256=new_ref['sha256'],
   original_both_arm_GPU_acceptance_reused=original_ref,actual_new_CPU_difference_run=CPU_RUN,
   new_CPU_difference={'path':f'runs/{CPU_RUN}/metrics.json','sha256':sha256(root/'runs'/CPU_RUN/'metrics.json')},
   actual_latest_full_original_state=proof_ref,actual_latest_generation=21,
   historical_cadence_pass=False,historical_maximum_gap_seconds=834.0109736090526,
   historical_failed_attempt_and_6170_5_GPU_seconds_preserved=True,
   latest_exact_GPU_model_Adam_all_RNG_and_pending_restore_required_before_any_new_sampling=True,
   engineering_driver_difference=driver,unchanged_math_native_model_format_and_environment_evidence_reused=True,
   forward_reserve_minimum_seconds=240,hard_reliable_completed_commit_limit_seconds=800,
   forward_only_no_old_ticket_attempt_or_failure_rewrite=True)
  validate_report(result)
  path=dest/'TR17_FORWARD_CHECKPOINT_REPAIR_ACCEPTED.json';atomic_json(path,result);ref=reference(root,path)
  phase.update(original_both_arm_acceptance=original_ref,both_arm_acceptance=ref,
   accepted_runtime_manifest=new_ref,forward_checkpoint_repair_acceptance=ref,scientific_training_admitted=True,
   next_action='Resume A only from latestv109/855668/+16548 with6957 pending and exact GPU/RNG gate, then B and frozen9750BO3.')
  phase['arms']['A'].update(status='latest_CPU_verified_exact_GPU_restore_pending',fresh_exact_GPU_restore_required=True)
  state.update(updated_at=utcnow(),status='ready_to_resume',current_phase='TR17_A_LATEST_STATE_REPAIR_ACCEPTED',next_action=phase['next_action'])
  atomic_json(root/'research/autonomy/state.json',state)
  print({'accepted':True,'reference':ref,'latest_unique':855668,'pending':6957,'new_scientific_optimizer_steps':0})

if __name__=='__main__':main()
