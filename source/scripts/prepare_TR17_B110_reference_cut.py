"""Register a real differentiable reference-core/latest-B GPU acceptance."""
import ast,copy,subprocess,sys
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root));sys.path.insert(0,str(root/'scripts'))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from tr17_control_support import register,reference,source,archive_sources,freeze_runtime_candidate
from tr17_budget_support import extend
from tr17_science_pipeline import support

def main():
 with support('B110_reference_core_CPU_equivalence_autograd_and_real_GPU_cut_preparation'):
  base=root/'research/autonomy/activations/TR17-full-scheme-AB-20261104';dest=base/'science-b002-recovery-20261105'
  state=read_json(root/'research/autonomy/state.json');phase=state['forward_phases']['TR17'];entry=phase['arms']['B']
  if state.get('active_job') or state.get('active_run_id') or phase['scientific_training_admitted']:raise ValueError('Idle scientific hold required')
  rid=entry['latest_scientific_source'];run=root/'runs'/rid
  if rid!='20261105T085825Z_tr17-b-science-002_c35819' or entry['actual_new_unique']!=25163:raise ValueError('Original latest v110 science required')
  case_path=base/'case-execution/tr17-b-v110-source-trace-001.json';case=read_json(case_path)
  diagnosis_path=root/'runs'/case['run_id']/'remote-results/TR17-numerical-parity-diagnosis.json';diag=read_json(diagnosis_path)
  if case['exit_code'] or not case['complete'] or not diag['source_model_Adam_all_RNG_exact_and_unchanged']:
   raise ValueError('Actual source-localizing diagnosis must complete')
  rows={x['case']:x for x in diag['cases']}
  if not rows['original_CPU']['metrics']['complete'] or rows['current_FP32_GPU']['metrics']['complete']:
   raise ValueError('CPU exact baseline and genuine GPU reproduction required')
  log_path=dest/f'CPU-reference-core-regression-{len(list(dest.glob("CPU-reference-core-regression*.log")))+1:03d}.log'
  with log_path.open('xb') as log:
   tested=subprocess.run([sys.executable,'-X','utf8','-m','unittest','tests.test_tr17_reference_core',
    'tests.test_tr17_gpu_numeric_path','tests.test_tr17_optimizer_snapshot',
    'tests.test_tr17_runtime.NativeEnvelope.test_parity_gate_uses_exact_frozen_metrics_and_keeps_rare_logp_diagnostic',
    '-v'],cwd=root,stdout=log,stderr=subprocess.STDOUT,timeout=180)
  if tested.returncode:raise ValueError('CPU reference bitwise/gradient/cache/precision and original gate regressions failed')
  def body(path):
   tree=ast.parse(path.read_text(encoding='utf-8-sig'));cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='ZoneMemoryPolicy')
   fn=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='_forward_step')
   return ast.dump(ast.Module(body=fn.body,type_ignores=[]),include_attributes=False)
  if body(dest/'before/ptcg_lab/tr17_policy_extensions.py')!=body(root/'ptcg_lab/tr17_policy_extensions.py'):
   raise ValueError('Scientific B forward equation changed')
  for name in ['tr17_rl_core.py','tr17_train.py','tr17_gpu_checks.py']:
   if sha256(root/'ptcg_lab'/name)!=sha256(dest/'before/ptcg_lab'/name):raise ValueError('PPO/driver/frozen metrics changed')
  runtime=freeze_runtime_candidate(root);old=read_json(root/phase['accepted_runtime_manifest']['path'])['runtime_sources'];new=read_json(root/runtime['path'])['runtime_sources']
  changed=sorted(k for k in set(old)|set(new) if old.get(k)!=new.get(k))
  expected=['ptcg_lab/tr17_numerical_trace.py','ptcg_lab/tr17_policy_extensions.py','ptcg_lab/tr17_reference_core.py','ptcg_lab/tr17_server_worker.py']
  if changed!=expected:raise ValueError('Unaccepted source difference: '+repr(changed))
  proof=dest/'REFERENCE_CORE_CANDIDATE_REGISTERED.json'
  forecast=(2620.125+3*rows['CPU_inherited_core_GPU_extensions']['seconds'])*1.3
  if forecast>5400:raise ValueError('Measured+30% forecast exceeds new bounded ticket')
  atomic_json(proof,{'at':utcnow(),'actual_source_trace':reference(root,diagnosis_path),'latest_full_source':entry['latest_full_state_proof'],
   'new_runtime':runtime,'changed_sources':changed,'candidate':'Inherited base._core original equations on CPU with original default CPU SDPA; GPU zone/GRU/residual/value head and Adam remain CUDA.',
   'causal_basis':'CPU baseline selected5.3e-15; currentGPU1.6723e-4; static-only8.9068e-5/norm-only1.2724e-4/CPU-core-under-outer-MATH9.4521e-5 leave inadequate margin. Layer trace shows inherited block FFN amplification. Restore the actual CPU reference backend inside the trunk.',
   'prior_core_counterfactual_inherited_outer_GPU_MATH_not_CPU_canonical_default':True,
   'CPU_sampling_and_A_unchanged':True,'same_parameters_schema_forward_equations_PPO_and_precision':True,
   'all_learned_CPU_parameter_copies_differentiable_not_detached_or_cached':True,
   'only_readonly_buffer_cache_version_and_pointer_invalidated':True,'CPU_unit_forward_and_gradients_bitwise_reference_under_outer_MATH':True,
   'CPU_tests':reference(root,log_path),'FP32':True,'AMP':False,'new_scientific_credit':0,
   'actual_full8335_parity_before_first_optimizer_required':True,'actual_cross_device_PPO_fullBPTT_and_coldnextstep_required':True,
   'prior_real_full_cut_GPU_seconds':2620.125,'conservative_extra_CPU_work_seconds':3*rows['CPU_inherited_core_GPU_extensions']['seconds'],
   'measured_forecast_margin':1.3,'forecast_seconds':forecast,'GPU_ticket_seconds':5400})
  extend(root,remaining_GPU_hours=None,remaining_CPU_hours=None,raw_additions={'engineering_run_ids':1},
   reason='One actual latest-v110 reference-core parity/positive differentiable PPO/fullBPTT/cold-next-step delta after causal full8335 source localization; no scientific retry.',
   evidence=[reference(root,proof)],remaining_science={'A':0,'B':74837})
  cfg=copy.deepcopy(read_json(run/'config.json'));cfg.pop('TR17_frozen_start',None);cfg.pop('TR17_acceptance_bundle',None)
  idx=run/'remote-results/recovery-v2.json'
  cfg.update(engineering_only=True,TR17_engineering_case='cut',source_run_id=rid,existing_restore_source=source(root,rid),
   source_v2={'index_sha256':sha256(idx),'point':read_json(idx)['points'][-1]},local_archive_sources=archive_sources(root,rid),
   framework_v3_manifest=runtime,inline_archive_postflight=False,reserved_future_bytes=2*2**30,training_wall_seconds=5400,gpu_index=6,gpu_uuid=None)
  path=base/'configs/tr17-b-v110-reference-cut-001.json';register(root,cfg,path,'Actual v110 full8335 reference CPU trunk/differentiable GPU PPO/cold next-step acceptance; no science credit')
  print({'config':path.relative_to(root).as_posix(),'runtime':runtime,'forecast_seconds':forecast,'GPU_seconds_max':5400})

if __name__=='__main__':main()
