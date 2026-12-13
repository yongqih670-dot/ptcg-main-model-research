"""Bind the real forward rules delta to the sealed original two-arm baseline."""
from pathlib import Path
import copy,json,sys
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R));sys.path.insert(0,str(R/'scripts'))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.nt1_scope import AUTH
from ptcg_lab.nt1_framework import validate_report,validate_manifest_local
from admit_NT1_after_engineering import validate_native_damage
B=R/'research/autonomy/activations/NT1-TR17B-tactical-20261109'
F=B/'public-prize-difference-20261109'

def reference(path):return {'path':Path(path).relative_to(R).as_posix(),'sha256':sha256(path)}
def checked(ref):
 path=R/ref['path']
 if sha256(path)!=ref['sha256']:raise ValueError('Forward evidence changed: '+str(path))
 return read_json(path)

def admit(cpu_run,gpu_run,archive_run):
 state=read_json(R/'research/autonomy/state.json');phase=state['forward_phases']['NT1']
 if state.get('active_job') or state.get('active_run_id'):raise ValueError('Forward admission only after all jobs close')
 if any(phase['arms'][a]['actual_new_unique'] for a in ('D0','D1')) or phase.get('scientific_training_started'):
  raise ValueError('Cannot backdate the pre-science forward rule acceptance')
 baseline_ref=phase['engineering_baseline_acceptance'];baseline=checked(baseline_ref)
 if not baseline['engineering_baseline_only'] or baseline['scientific_training_admission_permitted']:
  raise ValueError('Original evidence must have been sealed as engineering-only while science was held')
 installation=read_json(F/'INSTALLATION.json')
 allowed={'ptcg_lab/nt1_tactics.py','ptcg_lab/nt1_public_effect_checks.py','ptcg_lab/nt1_gpu_checks.py',
  'ptcg_lab/nt1_cadence_acceptance.py','ptcg_lab/nt1_server.py','ptcg_lab/nt1_prepare.py','ptcg_lab/nt1_damage_audit.py'}
 if set(installation['files'])!=allowed:raise ValueError('Unexpected source delta outside public-rule mask/acceptance/delivery scope')
 old_runtime=checked(baseline['runtime_manifest'])
 for name,digest in old_runtime['runtime_sources'].items():
  if name in installation['files']:
   path=F/'before-installation'/name
   if installation['files'][name]['before_sha256']!=digest or sha256(path)!=digest:raise ValueError('Original runtime source backup differs')
  elif sha256(R/name)!=digest:raise ValueError('An unamended original runtime source changed: '+name)
 for name,row in installation['files'].items():
  if sha256(R/name)!=row['after_sha256']:raise ValueError('Installed delta changed after acceptance')
 cpu_path=R/'runs'/cpu_run/'metrics.json';cpu=read_json(cpu_path)
 if not cpu['complete'] or not cpu['actual_isolated_delivery_import_and_role_observer_passed'] or not cpu['exact_source_codec_roundtrip']:
  raise ValueError('Actual corrected CPU delivery acceptance required')
 rule=cpu['public_rule_CPU_difference']
 if not rule or not rule['complete'] or not rule['D0_zero_and_unaffected_original_inputs_bit_exact']:
  raise ValueError('Actual public counterexamples and exact D0/unchanged-input delta proof required')
 run=R/'runs'/gpu_run;cfg=read_json(run/'config.json');metrics=read_json(run/'metrics.json')
 if cfg['NT1_arm']!='D1' or not cfg['engineering_only'] or not cfg['NT1_public_rule_GPU_mask_replay']:
  raise ValueError('Actual new-source disposable D1 rule delta required')
 runtime=cfg['framework_v3_manifest'];validate_manifest_local(R,cfg)
 if cpu['runtime_manifest']!=runtime:raise ValueError('CPU and real GPU delta deliveries differ')
 def load(name):return read_json(run/'remote-results'/name)
 parity=load('NT1-real-input-parity.json');bptt=load('NT1-real-full-BPTT.json')
 cold=load('framework-v2-cold-recovery.json');nextstep=load('NT1-cold-next-step-comparison.json')
 mask=load('NT1-public-rule-GPU-mask-replay.json');restore=load('latest-exact-GPU-restore.json')
 if not restore['complete'] or (restore['version'],restore['actual_unique'],restore['model_revision'])!=(120,939244,657):
  raise ValueError('Disposable delta did not restore the untouched original zero-update fork')
 if not parity['complete'] or max(parity[k] for k in ('selected_logp_max_abs','all_action_probability_max_abs','value_max_abs'))>1e-4:
  raise ValueError('Actual full native-input probability/logp/value delta failed')
 if not bptt['complete'] or not bptt['loss_on_second_decision_reaches_first_hidden'] or bptt['hidden_detached_or_TBPTT']:
  raise ValueError('Actual complete-game BPTT delta failed')
 if not cold['complete'] or len(cold['two_points'])!=2 or not all(p['full_CPU_and_GPU_values_RNG_exact'] for p in cold['two_points']):
  raise ValueError('Actual two-point CUDA/CPU/Adam/RNG delta failed')
 if not nextstep['complete'] or max(nextstep['cold_next_step_max_abs'],nextstep['uninterrupted_repeatability_max_abs'])>5e-6:
  raise ValueError('Actual cold next-step delta exceeds frozen5e-6')
 if not mask['complete'] or not mask['real_GPU_execution'] or not mask['after_actual_positive_engineering_step'] or len(mask['cases'])!=4:
  raise ValueError('Actual post-positive-step GPU unknown-mask tensor stress proof missing')
 for case in mask['cases']:
  if max(case[k] for k in ('probability_max_abs','selected_logp_max_abs','value_max_abs'))>1e-4 or case['hidden_max_abs']>1e-6:
   raise ValueError('Actual unknown-mask GPU/CPU gate failed')
 if not metrics['complete'] or metrics['model_revision']<=657 or metrics['scientific_decision_credit']!=0:
  raise ValueError('A genuine disposable positive optimizer step and zero science credit are required')
 if metrics['minimum_free_bytes']<20*2**30 or metrics['gpu_index'] not in (4,5,6,7):raise ValueError('Actual resource guard failed')
 terminal=read_json(run/'remote-terminal.json')
 if terminal['identity']!=metrics['final_service_identity'] or terminal['service_properties'].get('ControlGroup'):
  raise ValueError('Exact owned delta service is not terminal with empty cgroup')
 damage=load('NT1-native-public-damage-audit.json');validate_native_damage(damage)
 archive=read_json(R/'runs'/archive_run/'metrics.json')
 if not archive['complete'] or not archive['all_complete_original_bytes_hashes_semantic_state_and_ACKs_verified']:
  raise ValueError('Actual original-byte delta archive audit required')
 proof_ref=archive['source_reports'][gpu_run];proof=checked(proof_ref)
 if not all(proof[k] for k in ('all_full_original_hashes_verified','local_and_server_full_recovery_verified','within_800_seconds')):
  raise ValueError('Actual full-byte/semantic/two-point/cadence delta proof incomplete')
 if not proof['frozen_start']['no_engineering_samples_or_updates_in_origin']:raise ValueError('Disposable zero origin not verified')
 result=copy.deepcopy(baseline)
 result.update(at=utcnow(),engineering_baseline_only=False,scientific_training_admission_permitted=True,
  runtime_manifest=runtime,framework_v3_manifest_sha256=runtime['sha256'],reused_engineering_baseline=baseline_ref,
  actual_public_rule_delta={'CPU_run':cpu_run,'GPU_run':gpu_run,'archive_run':archive_run,
   'installation':reference(F/'INSTALLATION.json'),'CPU_acceptance':reference(cpu_path),
   'full_archive_proof':proof_ref,'GPU_mask_replay':reference(run/'remote-results/NT1-public-rule-GPU-mask-replay.json'),
   'cold_next_step':reference(run/'remote-results/NT1-cold-next-step-comparison.json'),
   'D0_evidence_reuse':'New D0 tactical values and masks are identically zero for all cases; inherited rows, parameters, math and Adam are unchanged.',
   'D1_evidence_reuse':'Original full-update/opponent-refresh/native-interruption proof is retained; corrected native/GPU/BPTT/positive-step/two-cold/next-step acceptance is new.',
   'synthetic_tensor_probe_is_not_native_truth_or_scientific_samples':True,
   'unsupported_public_effects_are_unknown_not_zero_error_claims':True},
  original_scientific_zero_origins_preserved=True,scientific_decision_credit=0)
 result['evidence']['public_rule_forward_installation']=reference(F/'INSTALLATION.json')
 validate_report(result)
 path=B/'NT1_BOTH_ARM_ACCEPTANCE.json'
 if path.exists():raise ValueError('Scientific admission receipt already exists; never overwrite')
 atomic_json(path,result);ref=reference(path)
 hold=F/'SCIENTIFIC_ADMISSION_HOLD.json';original_hold=F/'ORIGINAL_SCIENTIFIC_ADMISSION_HOLD.json'
 if original_hold.exists() and original_hold.read_bytes()!=hold.read_bytes():raise ValueError('Original hold backup differs')
 if not original_hold.exists():original_hold.write_bytes(hold.read_bytes())
 resolution={'at':utcnow(),'complete':True,'original_hold':reference(original_hold),'acceptance':ref,'science_was_zero_before_acceptance':True}
 atomic_json(F/'HOLD_RESOLVED.json',resolution)
 atomic_json(hold,{'at':utcnow(),'active':False,'original_hold':reference(original_hold),'resolution':reference(F/'HOLD_RESOLVED.json')})
 phase.update(both_arm_acceptance_complete=True,scientific_training_admitted=True,both_arm_acceptance=ref,
  accepted_runtime_manifest=runtime,public_rule_difference_acceptance=ref,public_rule_hold_resolved=True,
  next_action='Fixed D0 then D1 +100000 from ORIGINAL verified zero-update forks, then frozen24150BO3/report/stop.')
 for arm in ('D0','D1'):phase['arms'][arm]['status']='accepted_original_zero_scientific_start_pending'
 state.update(current_phase='NT1_RULE_DIFFERENCE_ACCEPTED_D0_SCIENCE_READY',updated_at=utcnow(),next_action=phase['next_action'])
 atomic_json(R/'research/autonomy/state.json',state);return ref
