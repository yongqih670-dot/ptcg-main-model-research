"""Register one source-localizing latest-v110 zero-update GPU engineering case."""
import copy,subprocess,sys
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root));sys.path.insert(0,str(root/'scripts'))
from ptcg_lab.io import read_json,atomic_json,utcnow
from tr17_control_support import reference,source,archive_sources,register,freeze_runtime_candidate
from tr17_budget_support import extend
from tr17_science_pipeline import support

def main():
 with support('B110_numerical_source_trace_registration_and_targeted_CPU_regression'):
  base=root/'research/autonomy/activations/TR17-full-scheme-AB-20261104';dest=base/'science-b002-recovery-20261105'
  state=read_json(root/'research/autonomy/state.json');phase=state['forward_phases']['TR17'];entry=phase['arms']['B']
  rid='20261105T085825Z_tr17-b-science-002_c35819';run=root/'runs'/rid
  if entry['latest_scientific_source']!=rid or entry['actual_new_unique']!=25163 or phase['scientific_training_admitted']:
   raise ValueError('Latest complete v110 proof and scientific hold required')
  log_path=dest/f'CPU-source-trace-regression-{len(list(dest.glob("CPU-source-trace-regression*.log")))+1:03d}.log'
  with log_path.open('xb') as log:
   result=subprocess.run([sys.executable,'-X','utf8','-m','unittest','tests.test_tr17_numerical_trace',
    'tests.test_tr17_runtime.NativeEnvelope.test_parity_gate_uses_exact_frozen_metrics_and_keeps_rare_logp_diagnostic','-v'],
    cwd=root,stdout=log,stderr=subprocess.STDOUT,timeout=180)
  if result.returncode:raise ValueError('Trace state/RNG/reversal/frozen-gate regression failed')
  runtime=freeze_runtime_candidate(root);old=read_json(root/phase['accepted_runtime_manifest']['path'])['runtime_sources'];new=read_json(root/runtime['path'])['runtime_sources']
  changed=sorted(k for k in set(old)|set(new) if old.get(k)!=new.get(k))
  if changed!=['ptcg_lab/tr17_numerical_trace.py','ptcg_lab/tr17_server_worker.py']:
   raise ValueError('Only isolated engineering diagnostic changes admitted before source localization')
  proof=dest/'SOURCE_TRACE_REGISTERED.json'
  atomic_json(proof,{'at':utcnow(),'latest_full_state':entry['latest_full_state_proof'],
   'actual_failure':reference(root,run/'remote-results/TR17-real-input-parity-failed.json'),'new_runtime':runtime,'changed_sources':changed,
   'cases':['original_CPU','current_FP32_GPU_with_worst_joint_selection_trace','CPU_static_tables_GPU_remainder',
    'CPU_normalization_GPU_remainder','CPU_inherited_core_GPU_extensions'],
   'worst_complete_game_replayed_from_start_with_per_layer_input_output_errors':True,
   'all8335_original_pending_and9170_conditionals_preserved':True,'parameters_Adam_all_RNG_unchanged':True,
   'counterfactuals_only_no_production_or_PPO_admission':True,'frozen_gate':1e-4,'FP32':True,'AMP':False,
   'optimizer_steps_and_new_samples':0,'maximum_GPU_seconds':5400,'CPU_regression':reference(root,log_path)})
  extend(root,remaining_GPU_hours=None,remaining_CPU_hours=None,raw_additions={'engineering_run_ids':1},
   reason='One bounded zero-update all8335-input numerical source trace and actual component counterfactuals after v110 parity failure; not a scientific retry or another blind backend grid.',
   evidence=[reference(root,proof),reference(root,dest/'POSTFLIGHT_COMPLETE.json')],remaining_science={'A':0,'B':74837})
  cfg=copy.deepcopy(read_json(run/'config.json'));cfg.pop('TR17_frozen_start',None);cfg.pop('TR17_acceptance_bundle',None)
  idx=run/'remote-results/recovery-v2.json'
  cfg.update(engineering_only=True,TR17_engineering_case='parity_diagnosis',source_run_id=rid,existing_restore_source=source(root,rid),
   source_v2={'index_sha256':reference(root,idx)['sha256'],'point':read_json(idx)['points'][-1]},
   framework_v3_manifest=runtime,local_archive_sources=archive_sources(root,rid),inline_archive_postflight=False,
   training_wall_seconds=5400,reserved_future_bytes=2*2**30,gpu_index=6,gpu_uuid=None)
  path=base/'configs/tr17-b-v110-source-trace-001.json'
  register(root,cfg,path,'LatestBv110 full8335-input source-localizing CPU/GPU/component trace, exact state/no steps/no new samples; scientific hold remains')
  print({'config':path.relative_to(root).as_posix(),'runtime':runtime,'GPU_seconds':5400,'science_admitted':False})

if __name__=='__main__':main()
