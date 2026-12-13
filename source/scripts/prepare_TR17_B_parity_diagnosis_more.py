"""Register additional IEEE FP32 kernel diagnosis; retain the first real result/failure."""
import copy,sys,subprocess
from pathlib import Path
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root));sys.path.insert(0,str(root/'scripts'))
from ptcg_lab.io import read_json,atomic_json,utcnow
from tr17_control_support import reference,register,freeze_runtime_candidate
from tr17_budget_support import extend
from tr17_science_pipeline import support
from run_TR17_registered_case import post_wrapper_CPU_overhead

def main():
 with support('B_IEEE_FP32_deterministic_kernel_diagnosis_preparation'):
  base=root/'research/autonomy/activations/TR17-full-scheme-AB-20261104';dest=base/'science-b001-recovery-20261105'
  prior='20261105T054857Z_tr17-b-numerical-diagnosis-001_07e831';run=root/'runs'/prior
  report_path=run/'remote-results/TR17-numerical-parity-diagnosis.json';report=read_json(report_path)
  if not report['complete'] or not report['source_model_Adam_all_RNG_exact_and_unchanged'] or report['optimizer_steps_executed']:
   raise ValueError('Real completed zero-update diagnosis required')
  terminal=read_json(run/'remote-terminal.json')
  if terminal['service_properties'].get('ControlGroup') or terminal['service_properties']['ExecMainStatus']!='0':raise ValueError('Exact diagnostic service must have exited cleanly')
  if [r['case'] for r in report['cases']]!=['original_CPU','original_GPU','math_GPU','math_no_MHA_fastpath_GPU']:
   raise ValueError('First complete actual diagnostic matrix differs')
  if not report['cases'][0]['metrics']['complete'] or any(r['metrics']['complete'] for r in report['cases'][1:]):
   raise ValueError('First diagnostic numerical conclusion differs')
  post_wrapper_CPU_overhead(root,base/'case-execution/tr17-b-numerical-diagnosis-001.json')
  state=read_json(root/'research/autonomy/state.json');phase=state['forward_phases']['TR17']
  test=dest/'WRAPPER_ACCOUNTING_CPU_TEST.json'
  if any(r.get('path')==test.relative_to(root).as_posix() for r in phase.get('terminal_support_CPU_receipts',[])):
   raise ValueError('Do not duplicate CPU regression cost')
  test_result=read_json(test)
  if test_result['exit_code']:raise ValueError('CPU accounting regression failed')
  state['budget_used']['cpu_job_wall_hours']+=test_result['measured_CPU_seconds']/3600
  phase.setdefault('terminal_support_CPU_receipts',[]).append(reference(root,test))
  atomic_json(root/'research/autonomy/state.json',state)
  sealed=dest/'DIAGNOSIS_001_SEALED.json'
  atomic_json(sealed,{'at':utcnow(),'actual_complete_report':reference(root,report_path),'exact_terminal':reference(root,run/'remote-terminal.json'),
   'original_failed_attempt':reference(root,run/'attempts.json'),'original_GPU_seconds_retained':1948.265000000014,
   'controller_collection_error':'I omitted the inherited training-updates.json required by the common collector; authentic saved history is now emitted for this zero-update role.',
   'real_computation_complete_but_all_GPU_candidates_fail_unchanged_gate':True,'old_failure_not_rewritten':True,
   'new_scientific_samples_and_optimizer_steps':0})
  with (dest/'CPU-IEEE-gates.log').open('xb') as log:
   result=subprocess.run([sys.executable,'-X','utf8','-m','unittest','tests.test_tr17_runtime',
    'tests.test_tr17_optimizer_snapshot','tests.test_tr17_transaction','tests.test_tr17_case_receipt','-v'],
    cwd=root,stdout=log,stderr=subprocess.STDOUT,timeout=180)
  if result.returncode:raise ValueError('Frozen gate/transaction/accounting regression failed')
  runtime=freeze_runtime_candidate(root)
  old=read_json(root/phase['accepted_runtime_manifest']['path'])['runtime_sources'];new=read_json(root/runtime['path'])['runtime_sources']
  changed=sorted(k for k in set(old)|set(new) if old.get(k)!=new.get(k))
  if changed!=['ptcg_lab/tr17_parity_diagnosis.py','ptcg_lab/tr17_server.py','ptcg_lab/tr17_server_worker.py']:
   raise ValueError('Production actor/PPO/sampling/native/model format changes forbidden before diagnosis')
  registration=dest/'NUMERICAL_DIAGNOSIS_002_REGISTERED.json'
  atomic_json(registration,{'at':utcnow(),'first_actual_diagnosis':reference(root,sealed),
   'latest_full_scientific_state':phase['arms']['B']['latest_full_state_proof'],'new_runtime':runtime,'changed_sources':changed,
   'same_complete_real_pending_decisions':8402,'CPU_original_replay_evidence_reused':True,
   'additional_cases':'IEEE FP32/highest precision/deterministic/cuBLAS workspace with default/efficient/cuDNN/math/cuBLASLt; unsupported kernels recorded, not accepted.',
   'model_parameters_FP32':True,'AMP':False,'frozen_gate':1e-4,'zero_scientific_decisions_and_optimizer_updates':True,
   'maximum_GPU_job_seconds':3600,'CPU_regression_log':reference(root,dest/'CPU-IEEE-gates.log')})
  extend(root,remaining_GPU_hours=None,remaining_CPU_hours=None,raw_additions={'engineering_run_ids':1},
   reason='One further isolated zero-update IEEE FP32/deterministic kernel diagnosis after all previous GPU paths failed the unchanged1e-4 gate.',
   evidence=[reference(root,registration),reference(root,sealed)],remaining_science={'A':0,'B':91638})
  cfg=copy.deepcopy(read_json(base/'configs/tr17-b-numerical-diagnosis-001.json'));cfg['framework_v3_manifest']=runtime
  path=base/'configs/tr17-b-numerical-diagnosis-002.json'
  register(root,cfg,path,'New bounded immutable zero-update FP32 numerical implementation diagnosis from exact latest scientific v108, not a retry of the prior raw')
  print({'config':path.relative_to(root).as_posix(),'runtime':runtime,'original_science_state_unchanged':True})

if __name__=='__main__':main()
