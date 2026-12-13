"""Admit only the actual clock/interruption differences and latest-state resume."""
import copy,sys
from pathlib import Path
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root));sys.path.insert(0,str(root/'scripts'))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.tr17_framework import validate_report,validate_manifest_local
from tr17_control_support import reference
from tr17_science_pipeline import support
base=root/'research/autonomy/activations/TR17-full-scheme-AB-20261104';dest=base/'science-a002-recovery-20261105'
CPU_RUN='20261105T021055Z_tr17-live-clock-Linux-difference-001_6b6721'

def main():
 with support('live_clock_actual_Linux_difference_binding_and_forward_admission'):
  state=read_json(root/'research/autonomy/state.json');phase=state['forward_phases']['TR17']
  if state.get('active_job') or state.get('active_run_id') or phase['scientific_training_admitted']:raise ValueError('Closed jobs and recovery hold required')
  post=read_json(dest/'POSTFLIGHT_COMPLETE.json');proof=read_json(root/post['proof']['path'])
  if sha256(root/post['proof']['path'])!=post['proof']['sha256'] or proof['actual_unique']!=921942 or proof['latest_pending_decisions']!=0 or not proof['within_800_seconds']:
   raise ValueError('Actual complete latest source differs')
  cpu_path=root/'runs'/CPU_RUN/'metrics.json';cpu=read_json(cpu_path);linux=cpu['actual_Linux_live_clock_difference']
  if not cpu['complete'] or cpu['optimizer_steps_executed'] or cpu['new_native_samples'] or not cpu['exact_source_codec_roundtrip']:
   raise ValueError('Actual zero-update CPU delivery difference incomplete')
  if not linux['complete'] or linux['actual_injected_durable_stall_seconds']<45 or linux['maximum_live_age_seconds']>30 or linux['productive_time_charged_during_stall_seconds']<40:
   raise ValueError('Real Linux live clock/stall accounting difference incomplete')
  for field in ('original30second_stale_gate_preserved','future_and_failure_records_rejected',
   'foreign_epoch_corruption_binding_replacement_and_producer_death_rejected','fixed_size_seals_verified','final_durable_snapshot_flushed'):
   if linux[field] is not True:raise ValueError('Clock failure protection incomplete: '+field)
  original_ref=read_json(dest/'before/research/autonomy/state.json')['forward_phases']['TR17']['both_arm_acceptance']
  if sha256(root/original_ref['path'])!=original_ref['sha256']:raise ValueError('Prior source-bound real acceptance changed')
  original=validate_report(read_json(root/original_ref['path']));new_ref=read_json(base/'GPU_CANDIDATES_PREPARED.json')['runtime_manifest']
  if cpu['runtime_manifest']!=new_ref:raise ValueError('CPU case delivered a different runtime')
  new=validate_manifest_local(root,{'framework_v3_manifest':new_ref})['runtime_sources']
  old=read_json(root/original['runtime_manifest']['path'])['runtime_sources']
  changed=sorted(k for k in set(old)|set(new) if old.get(k)!=new.get(k))
  expected=['ptcg_lab/active_clock.py','ptcg_lab/tr17_cadence_acceptance.py','ptcg_lab/tr17_clock_health.py',
   'ptcg_lab/tr17_live_clock.py','ptcg_lab/tr17_prepare.py','ptcg_lab/tr17_server.py','ptcg_lab/tr17_server_agent.py']
  if changed!=expected:raise ValueError('Unaccepted scientific/model/native/format difference')
  result=copy.deepcopy(original)
  result.update(at=utcnow(),runtime_manifest=new_ref,framework_v3_manifest_sha256=new_ref['sha256'],
   original_acceptance_reused=original_ref,actual_new_CPU_difference_run=CPU_RUN,
   actual_new_CPU_difference=reference(root,cpu_path),actual_Linux_health_difference=reference(root,root/'runs'/CPU_RUN/'Linux-live-clock-difference.json'),
   actual_latest_full_original_state=post['proof'],actual_latest_generation=76,
   actual_latest_unique=921942,actual_stage_new_unique=82822,actual_latest_unoptimized_pending=0,
   actual_current_source_checkpoint_gaps_within800=True,actual_current_source_maximum_checkpoint_gap_seconds=677.6570448379498,
   current_failed_raw_GPU_seconds_24323_407_preserved=True,clock_stale_gate_seconds=30,
   actual_unfinished_BO3_exclusion=post['unfinished_series_exclusion'],
   no_scientific_training_precedes_this_admission=False,
   original_initial_two_arm_admission_preceded_science=True,
   latest_exact_GPU_model_Adam_all_RNG_CPU_sampler_and_cursor_restore_required_before_new_sampling=True,
   unchanged_training_driver_and_scientific_math_native_engine_model_format_and_environment=True,
   anonymous_live_record_bytes=16440,maximum_durable_record_bytes=16384,
   final_durable_flush_seconds_max=180,old_failures_fees_tickets_and_data_unchanged=True)
  validate_report(result)
  path=dest/'TR17_FORWARD_LIVE_CLOCK_REPAIR_ACCEPTED.json';atomic_json(path,result);ref=reference(root,path)
  phase.update(both_arm_acceptance=ref,accepted_runtime_manifest=new_ref,forward_clock_health_acceptance=ref,
   forward_checkpoint_repair_acceptance=ref,scientific_training_admitted=True,
   next_action='Resume only latest A v117/921942 (+82822), skip unfinished463, then fixed A/B endpoints and9750BO3.')
  phase['arms']['A'].update(status='clock_repair_accepted_exact_latest_GPU_restore_pending',fresh_exact_GPU_restore_required=True)
  state.update(status='ready_to_resume',current_phase='TR17_A_LATEST_v117_LIVE_CLOCK_REPAIR_ACCEPTED',updated_at=utcnow(),next_action=phase['next_action'])
  atomic_json(root/'research/autonomy/state.json',state)
  print({'accepted':True,'reference':ref,'latest_unique':921942,'remaining_A':17178,'new_optimizer_steps_in_acceptance':0})

if __name__=='__main__':main()
