"""Admit fixed A/B science only from actual complete two-arm engineering evidence."""
import sys,json,hashlib,ast
from pathlib import Path
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.nt1_scope import AUTH
from ptcg_lab.nt1_framework import REQUIRED,validate_report,validate_manifest_local

def validate_native_damage(row):
 if not row['actor_visible_only'] or not row['no_search_or_hidden_engine_inputs'] or row['mismatches']:raise ValueError('Actual public native damage audit failed')
 records=row['native_damage_records'];errors=[abs(record['native_HP_change_abs']-record['predicted_damage']) for record in records]
 # Actual native overkill logs retain the uncapped attack damage. Preserve
 # both raw columns and require exact integer agreement at final admission.
 if any(errors):raise ValueError('Public dynamic damage differs from native raw HP log; HP-clamped agreement is insufficient')
 return {record['attack_id'] for record in records},len(records)

def admit(root,runs,archive_run_id,*,baseline_only=False):
 root=Path(root);state=read_json(root/'research/autonomy/state.json');phase=state['forward_phases']['NT1']
 hold=root/'research/autonomy/activations/NT1-TR17B-tactical-20261109/public-prize-difference-20261109/SCIENTIFIC_ADMISSION_HOLD.json'
 if hold.exists() and read_json(hold).get('active') and not baseline_only:
  raise ValueError('NT1 scientific admission held: public Briar prize semantics require accepted forward difference evidence')
 if state.get('active_job') or state.get('active_run_id'):raise ValueError('All actual engineering jobs must be reconciled')
 if phase.get('scientific_training_started') or any(phase['arms'][a]['actual_new_unique'] for a in ('D0','D1')):
  raise ValueError('Both-arm pretraining admission cannot be backdated after science')
 contract=phase['executable_common_contract']
 if sha256(root/contract['path'])!=contract['sha256']:raise ValueError('Common recurrent executable contract changed')
 archive=read_json(root/'runs'/archive_run_id/'metrics.json')
 if not archive.get('complete') or not archive.get('all_complete_original_bytes_hashes_semantic_state_and_ACKs_verified'):
  raise ValueError('Actual independent complete archive audit required')
 if not archive.get('outbox_keepalive_actual_file_commit_regression',{}).get('complete'):
  raise ValueError('Actual durable save callback during long virtual publication must pass')
 reports=archive['source_reports'];evidence={};checks={k:False for k in REQUIRED};damage_ids=set();damage_records=0
 def load(name,run_id,file,remote=True):
  path=root/'runs'/run_id/('remote-results' if remote else '')/file
  value=read_json(path);evidence[name]={'path':path.relative_to(root).as_posix(),'sha256':sha256(path)}
  return value
 for arm in ('D0','D1'):
  origin=runs[arm+'_origin'];partial=runs[arm+'_partial'];finish=runs[arm+'_finish']
  if any(source_id not in reports for source_id in (origin,partial,finish)):raise ValueError('All origin/partial/full-update full-byte proofs required')
  for source_id in (origin,partial,finish):
   ref=reports[source_id];path=root/ref['path']
   if sha256(path)!=ref['sha256']:raise ValueError('Actual full archive proof changed')
   proof=read_json(path)
   if not proof.get('all_full_original_hashes_verified') or not proof.get('local_full_state_recovery_verified') or not proof.get('within_800_seconds'):
    raise ValueError('Complete original byte/semantic/cadence proof incomplete')
  start=read_json(root/reports[origin]['path'])['frozen_start']
  if not start or not start['two_zero_update_points_verified'] or not start['no_engineering_samples_or_updates_in_origin']:
   raise ValueError('Independent zero-update scientific origin not sealed')
  cold=load(arm+'_cold_partial',partial,'framework-v2-cold-recovery.json')
  nextstep=load(arm+'_nextstep',partial,'NT1-cold-next-step-comparison.json')
  if not cold['complete'] or len(cold.get('two_points',[]))!=2 or not all(p['full_CPU_and_GPU_values_RNG_exact'] for p in cold['two_points']):
   raise ValueError('Actual two-point full CUDA/CPU/RNG partial recovery incomplete')
  if not nextstep['complete'] or nextstep['cold_next_step_max_abs']>5e-6 or nextstep['uninterrupted_repeatability_max_abs']>5e-6:
   raise ValueError('Actual next-step GPU continuation/repeatability outside frozen tolerance')
  restore=load(arm+'_exact_latest',finish,'latest-exact-GPU-restore.json')
  finish_cold=load(arm+'_cold_finish',finish,'framework-v2-cold-recovery.json')
  interruption=load(arm+'_native_interruption',finish,'NT1-native-sampling-interruption.json')
  snapshot=load(arm+'_snapshot',finish,'NT1-selfplay-snapshot-audit.json')
  final=read_json(root/reports[finish]['path'])
  if not restore['complete'] or not finish_cold['complete'] or final['new_PPO_updates']!=1 or final['new_unique']<=0:
   raise ValueError('One complete real native engineering update and actual cold recovery required')
  if not final.get('positive_B_and_new_tactical_Adam_evidence',{}).get('complete'):raise ValueError('Actual inherited B and new tactical Adam tensor deltas are required')
  if not interruption['complete'] or not interruption['actual_prior_full_update_committed'] or interruption['unfinished_decisions_optimized']!=0:
   raise ValueError('Actual native sampling interruption is incomplete')
  if interruption['checkpoint_next_series_id']!=interruption['unfinished_BO3_excluded']['series_id']+1:
   raise ValueError('Unfinished native BO3 cursor exclusion differs')
  if not any(e['event']=='partial_restore_keep_preupdate_opponent' for e in snapshot['events']) or not any(e['event']=='full_PPO_commit_snapshot_refresh' for e in snapshot['events']):
   raise ValueError('Partial frozen snapshot retention/full update refresh not actually exercised')
  config=read_json(root/'runs'/finish/'config.json');manifest=validate_manifest_local(root,config)
  execution=read_json(root/'runs'/finish/'metrics.json');prepared=read_json(root/'runs'/finish/'server-preparation.json')
  terminal=read_json(root/'runs'/finish/'remote-terminal.json');kernel=execution['kernel_initial']
  if prepared['root']!='/srv/storage2/project_user/ptcg-hybrid-v3' or prepared['capacity']['hard_max_bytes']!=304*2**30:
   raise ValueError('Fresh owned root and signed240GiB capacity admission differ')
  if execution['minimum_free_bytes']<20*2**30 or execution['peak_workspace_bytes']>304*2**30 or execution['gpu_index'] not in (4,5,6,7):
   raise ValueError('Actual disk reserve/project working set/GPU entitlement differs')
  if kernel['cpu.max'].split()!=['400000','100000'] or int(kernel['memory.max'])!=48*2**30:
   raise ValueError('Actual signed CPU/RAM maximum changed')
  if terminal['service_properties'].get('ControlGroup') or terminal['identity']!=execution['final_service_identity']:
   raise ValueError('Original actual controlled service identity is not terminal and empty')
  evidence[arm+'_finish_runtime']=config['framework_v3_manifest']
  parity=load(arm+'_probability_value_replay',partial,'NT1-real-input-parity.json')
  bptt=load(arm+'_real_BPTT',partial,'NT1-real-full-BPTT.json')
  adapter=load(arm+'_real_adapter',origin,'NT1-native-adapter-comparison.json')
  damage=load(arm+'_public_damage',origin,'NT1-native-public-damage-audit.json')
  covered,count=validate_native_damage(damage);damage_ids.update(covered);damage_records+=count
  if not parity['complete'] or max(parity[k] for k in ('all_action_probability_max_abs','selected_logp_max_abs','value_max_abs'))>1e-4:raise ValueError('NT1 actual recurrent parity failed')
  if not bptt['complete'] or not bptt['loss_on_second_decision_reaches_first_hidden'] or bptt['hidden_detached_or_TBPTT']:raise ValueError('NT1 actual complete-game BPTT failed')
  if not adapter['complete'] or not adapter['actual_zone_memory_dispatch'] or not adapter['opaque_private_future_fields_ignored'] or not adapter['round_reset_and_close_verified']:raise ValueError('NT1 adapter privacy/reset failed')
  if snapshot['weights']!={'fixed_diverse':0.,'historical_learner':0.,'latest_frozen_learner':1.,'weakness_training_opponents':0.}:raise ValueError('NT1 latest-only selfplay changed')
  phase['arms'][arm].update(frozen_start=start,GPU_acceptance_passed=True,status='engineering_baseline_accepted_science_held' if baseline_only else 'accepted_scientific_start_pending',
   latest_engineering_source=finish,runtime_and_start_state_not_frozen=False)
 # All engineering roles use the final source-bound native delivery. Numerical
 # partial comparisons may have an earlier local-only admission/diagnostic binding.
 if evidence['D0_finish_runtime']!=evidence['D1_finish_runtime']:raise ValueError('Final full-update runtimes differ between arms')
 runtime=evidence['D0_finish_runtime']
 if not all(read_json(root/reports[runs[arm+'_finish']]['path'])['local_and_server_full_recovery_verified'] for arm in ('D0','D1')):
  raise ValueError('Both final actual local/server recoveries required')
 if damage_ids!={120,195} or not damage_records:raise ValueError('Both dynamic attack formulas require actual native public HP-log evidence before science')
 cpu=read_json(root/phase['CPU_parent_fork_acceptance']['path'])
 if not cpu['complete'] or not cpu['all_parent_model_value_GRU_residual_and_Adam_fields_exact'] or not cpu['initial_new_parameters_equal']:raise ValueError('CPU B/Adam/equal capacity proof absent')
 checks.update(both_arm_inherited_B_Adam_and_equal_new_capacity=True,both_arm_complete_game_full_BPTT=True,
  both_arm_hidden_and_full_distribution_replay=True,both_arm_partial_PPO_and_next_step_within_repeatability=True,inference_adapter_privacy_reset_verified=True,
  both_arm_native_GPU_acceptance=True,both_arm_all_RNG_exact=True,both_arm_two_points_cold_restored=True,
  both_arm_archive_ACK_verified=True,whole_BO3_latest_only_selfplay_verified=True,
  reliable_cadence_and_outbox_keepalive_verified=True,capacity_and_process_identity_verified=True)
 result={'at':utcnow(),'complete':True,'authority':AUTH,'scientific_decision_credit':0,
  'engineering_baseline_only':baseline_only,'scientific_training_admission_permitted':not baseline_only,
  'framework_v3_manifest_sha256':runtime['sha256'],'runtime_manifest':runtime,**checks,
  'actual_engineering_runs':runs,'actual_full_archive_run':archive_run_id,'evidence':evidence,
  'frozen_starts':{a:phase['arms'][a]['frozen_start'] for a in ('D0','D1')},
  'all_failed_raw_attempts_and_charges_retained':True,'parent_pending_zero':True,'native_damage_attack_ids':sorted(damage_ids),'native_damage_records':damage_records,'native_raw_damage_integer_error_max':0,
  'two_new_scientific_arm_targets_unchanged':{'D0':100000,'D1':100000},'no_scientific_training_precedes_this_admission':True}
 validate_report(result)
 path=root/('research/autonomy/activations/NT1-TR17B-tactical-20261109/NT1_BOTH_ARM_BASELINE_ACCEPTANCE.json' if baseline_only else 'research/autonomy/activations/NT1-TR17B-tactical-20261109/NT1_BOTH_ARM_ACCEPTANCE.json');atomic_json(path,result)
 ref={'path':path.relative_to(root).as_posix(),'sha256':sha256(path)}
 phase.update(both_arm_acceptance_complete=not baseline_only,scientific_training_admitted=not baseline_only,both_arm_acceptance=ref,
  accepted_runtime_manifest=runtime,next_action='Run fixed D0 then D1 scientific forks, then frozen24150BO3 evaluation; no strength peek or extra science.')
 if baseline_only:
  phase.update(engineering_baseline_acceptance=ref,engineering_baseline_acceptance_complete=True,
   next_action='Hold science; accept registered public lingering-effect CPU/GPU difference before fixed original-zero-state D0/D1 training.')
 state.update(updated_at=utcnow(),current_phase='NT1_ENGINEERING_BASELINE_SEALED_RULE_DIFFERENCE_HELD' if baseline_only else 'NT1_BOTH_ARMS_ACCEPTED_D0_SCIENCE_READY',next_action=phase['next_action'])
 atomic_json(root/'research/autonomy/state.json',state)
 return ref

if __name__=='__main__':
 if len(sys.argv)!=3:raise SystemExit('Usage: admit_NT1_after_engineering.py engineering-run-map.json archive-run-id')
 print(admit(root,read_json(sys.argv[1]),sys.argv[2]))
