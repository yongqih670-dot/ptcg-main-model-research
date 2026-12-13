"""Register only the new latest engineering checkpoint/ACK archive difference."""
import sys
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root));sys.path.insert(0,str(root/'scripts'))
from ptcg_lab.io import read_json
from ptcg_lab.tr17_scope import AUTH
from tr17_control_support import register,reference,baseline_digest
from tr17_budget_support import extend
from tr17_science_pipeline import support

def main():
 with support('B_numeric_actual_GPU_terminal_to_latest_archive_delta_registration'):
  base=root/'research/autonomy/activations/TR17-full-scheme-AB-20261104'
  state=read_json(root/'research/autonomy/state.json');phase=state['forward_phases']['TR17']
  if state.get('active_job') or state.get('active_run_id') or phase['scientific_training_admitted']:
   raise ValueError('Closed GPU case and scientific hold required')
  case_path=base/'case-execution/tr17-b-latest-numeric-cut-001.json';case=read_json(case_path)
  if case['exit_code'] or not case['complete']:raise ValueError('Actual real GPU delta must first pass')
  run=root/'runs'/case['run_id'];cold=read_json(run/'remote-results/TR17-cold-next-step-comparison.json')
  if not cold['complete'] or cold['cold_next_step_max_abs']>5e-6:raise ValueError('Actual fresh GPU next-step proof required')
  extend(root,remaining_GPU_hours=None,remaining_CPU_hours=None,raw_additions={'engineering_run_ids':1},
   reason='One bounded CPU latest-checkpoint/original-byte ACK archive delta after real B full8402 GPU PPO and cold next-step acceptance; original suites reused.',
   evidence=[reference(root,case_path),reference(root,run/'remote-results/TR17-cold-next-step-comparison.json')],
   remaining_science={'A':0,'B':91638})
  cfg={'project_path':str(root),'forward_phase':'TR17','hypothesis_id':'TR17','budget_hypothesis_id':'TR17',
   'job_kind':'compact_audit','audit_variant':'tr17_runtime_cpu','workers':1,'maximum_attempts':1,'engineering_only':True,
   'TR17_authorization':AUTH,'TR17_protocol':phase['protocol'],'training_wall_seconds':1800,
   'source_run_id':run.name,'baseline_update_digest':baseline_digest(root),'latest_only':True}
  path=base/'configs/tr17-b-numeric-latest-archive-001.json'
  register(root,cfg,path,'CPU-only latest new B numerical engineering checkpoint and full ACK delta; no original native/history/privacy suites rerun')
  print({'config':path.relative_to(root).as_posix(),'CPU_seconds_max':1800,'source':run.name,'scientific_credit':0})

if __name__=='__main__':main()
