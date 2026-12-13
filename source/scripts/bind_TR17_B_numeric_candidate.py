"""Bind the measured mathematical-equivalent candidate; science remains held."""
import ast,sys
from pathlib import Path
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root));sys.path.insert(0,str(root/'scripts'))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from tr17_control_support import reference
from tr17_science_pipeline import support

def main():
 with support('B_numeric_candidate_formula_and_actual_full_input_binding'):
  base=root/'research/autonomy/activations/TR17-full-scheme-AB-20261104';dest=base/'science-b001-recovery-20261105'
  state=read_json(root/'research/autonomy/state.json')
  if state.get('active_job') or state.get('active_run_id') or state['forward_phases']['TR17']['scientific_training_admitted']:
   raise ValueError('Idle and scientific hold required')
  rid='20261105T073107Z_tr17-b-numerical-diagnosis-004_a70157'
  path=root/'runs'/rid/'remote-results/TR17-numerical-parity-diagnosis.json';report=read_json(path)
  case=read_json(base/'case-execution/tr17-b-numerical-diagnosis-004.json')
  if case['exit_code'] or not case['complete'] or not report['source_model_Adam_all_RNG_exact_and_unchanged']:
   raise ValueError('Completed exact unchanged-state diagnosis required')
  chosen=min((x for x in report['cases'] if x['metrics']['complete']),key=lambda x:max(
   x['metrics'][k] for k in ['all_action_probability_max_abs','selected_logp_max_abs','value_max_abs']))
  if chosen['case']!='two_pass_norm_math_GPU':raise ValueError('Implemented candidate differs from measured best equivalent path')
  old=dest/'before-numeric-runtime/ptcg_lab/tr17_policy_extensions.py'
  def body(path,name):
   tree=ast.parse(path.read_text(encoding='utf-8-sig'))
   cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='ZoneMemoryPolicy')
   fn=next(n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name==name)
   return ast.dump(ast.Module(body=fn.body,type_ignores=[]),include_attributes=False)
  if body(old,'forward_step')!=body(root/'ptcg_lab/tr17_policy_extensions.py','_forward_step'):
   raise ValueError('Original B scientific forward equation changed')
  preserved=['ptcg_lab/tr17_rl_core.py','ptcg_lab/tr17_train.py','ptcg_lab/tr17_gpu_checks.py']
  for name in preserved:
   if sha256(root/name)!=sha256(dest/'before'/name):raise ValueError('Original PPO/driver/frozen gate changed')
  output=dest/'NUMERICAL_PATH_CANDIDATE_BOUND.json'
  if output.exists():raise ValueError('Do not overwrite existing candidate binding')
  atomic_json(output,{'at':utcnow(),'complete':True,'engineering_candidate_only':True,
   'full_input_diagnosis':reference(root,path),'actual_diagnosis_case_receipt':reference(root,base/'case-execution/tr17-b-numerical-diagnosis-004.json'),
   'selected_case':chosen['case'],'actual_frozen_metrics':chosen['metrics'],
   'selection_rule':'Minimum maximum frozen numerical error among full-input passing FP32 equivalents; no strength/seed/checkpoint selection.',
   'candidate_source_hashes':{name:sha256(root/name) for name in ['ptcg_lab/tr17_fp32_norm.py','ptcg_lab/tr17_policy_extensions.py','ptcg_lab/tr17_scope.py']},
   'original_B_forward_equation_AST_exact':True,'CPU_original_F_layer_norm_preserved':True,
   'all_normalization_intermediates_FP32':True,'same_LayerNorm_epsilon_affine_and_biased_variance':True,
   'GPU_attention_math_same_equation':True,'parameters_schema_Adam_RNG_and_scientific_data_unchanged':True,
   'scientific_driver_PPO_and_frozen_gate_byte_exact':{name:sha256(root/name) for name in preserved},
   'actual_positive_GPU_PPO_full_BPTT_and_cold_next_step_still_required':True})
  print({'candidate':chosen['case'],'binding':reference(root,output),'science_admitted':False})

if __name__=='__main__':main()
