"""Bound the next zero-update counterfactual to equivalent FP32 normalization."""
import copy,sys,subprocess
from pathlib import Path
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root));sys.path.insert(0,str(root/'scripts'))
from ptcg_lab.io import read_json,atomic_json,utcnow
from tr17_control_support import reference,register,freeze_runtime_candidate
from tr17_budget_support import extend
from tr17_science_pipeline import support

def main():
 with support('B_equivalent_FP32_normalization_diagnosis_preparation'):
  base=root/'research/autonomy/activations/TR17-full-scheme-AB-20261104';dest=base/'science-b001-recovery-20261105'
  prior='20261105T065019Z_tr17-b-numerical-diagnosis-003_b55a63';run=root/'runs'/prior
  receipt=read_json(base/'case-execution/tr17-b-numerical-diagnosis-003.json')
  report_path=run/'remote-results/TR17-numerical-parity-diagnosis.json';report=read_json(report_path)
  if receipt['exit_code'] or not receipt['complete'] or not report['source_model_Adam_all_RNG_exact_and_unchanged']:
   raise ValueError('Prior actual IEEE diagnosis must be fully reconciled and state-exact')
  if any(r['metrics']['complete'] for r in report['cases']):raise ValueError('A passing simpler candidate must be reviewed first')
  if report['optimizer_steps_executed'] or report['new_sampled_decisions']:raise ValueError('Only zero-update evidence reusable')
  with (dest/'CPU-equivalent-FP32-normalization.log').open('xb') as log:
   result=subprocess.run([sys.executable,'-X','utf8','-m','unittest','tests.test_tr17_fp32_norm','tests.test_tr17_runtime',
    'tests.test_tr17_optimizer_snapshot','tests.test_tr17_transaction','tests.test_tr17_case_receipt','-v'],
    cwd=root,stdout=log,stderr=subprocess.STDOUT,timeout=180)
  if result.returncode:raise ValueError('FP32 formula/gradient/original gates regression failed')
  state=read_json(root/'research/autonomy/state.json');phase=state['forward_phases']['TR17'];runtime=freeze_runtime_candidate(root)
  old=read_json(root/phase['accepted_runtime_manifest']['path'])['runtime_sources'];new=read_json(root/runtime['path'])['runtime_sources']
  changed=sorted(k for k in set(old)|set(new) if old.get(k)!=new.get(k))
  if changed!=['ptcg_lab/tr17_fp32_norm.py','ptcg_lab/tr17_parity_diagnosis.py','ptcg_lab/tr17_server.py','ptcg_lab/tr17_server_worker.py']:
   raise ValueError('Production actor/PPO/optimizer/native/environment change not admitted')
  proof=dest/'NUMERICAL_NORMALIZATION_DIAGNOSIS_REGISTERED.json'
  atomic_json(proof,{'at':utcnow(),'prior_complete_IEEE_matrix':reference(root,report_path),
   'prior_case_receipt':reference(root,base/'case-execution/tr17-b-numerical-diagnosis-003.json'),
   'same_latest_scientific_source':'20261105T035922Z_tr17-b-science-001_fe278e','actual_unique':847482,'pending_decisions':8402,'cursor':88,
   'purpose':'Distinguish remaining FP32 normalization reduction error using the unchanged LayerNorm equation and exact full input.',
   'cases':['cuDNN_FP32_without_deterministic_requirement','two_pass_default','two_pass_math','shifted_two_pass_default',
    'shifted_two_pass_math','shifted_pairwise_default','shifted_pairwise_math'],
   'new_runtime':runtime,'changed_sources':changed,'FP32_throughout_proposed_GPU_normalization':True,'AMP':False,
   'no_new_parameters_or_checkpoint_schema_or_PPO_settings':True,'original_CPU_sampling_actor_and_scientific_driver_unmodified':True,
   'isolated_forward_hooks_only_not_production_activation':True,'frozen_gate':1e-4,
   'scientific_decisions_and_optimizer_updates':0,'GPU_seconds_max':3600,
   'CPU_equation_gradient_dtype_RNG_hook_reversal_and_original_gates':reference(root,dest/'CPU-equivalent-FP32-normalization.log')})
  extend(root,remaining_GPU_hours=None,remaining_CPU_hours=None,raw_additions={'engineering_run_ids':1},
   reason='One bounded zero-update full-input FP32-equivalent normalization/CUDA counterfactual after standard IEEE backend switches all failed unchanged parity.',
   evidence=[reference(root,proof)],remaining_science={'A':0,'B':91638})
  cfg=copy.deepcopy(read_json(base/'configs/tr17-b-numerical-diagnosis-003.json'));cfg['framework_v3_manifest']=runtime
  path=base/'configs/tr17-b-numerical-diagnosis-004.json'
  register(root,cfg,path,'Isolated FP32-equivalent normalization full8402 replay; unchanged math formula/dtype/gates,zero science/steps, no production activation')
  print({'config':path.relative_to(root).as_posix(),'runtime':runtime,'real_prior_IEEE_candidates_all_failed':True})

if __name__=='__main__':main()
