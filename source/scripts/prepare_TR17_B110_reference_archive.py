"""Register only latest reference-cut checkpoint/full-ACK CPU verification."""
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
 with support('B110_reference_cut_terminal_to_latest_CPU_archive_registration'):
  base=root/'research/autonomy/activations/TR17-full-scheme-AB-20261104'
  state=read_json(root/'research/autonomy/state.json');phase=state['forward_phases']['TR17']
  if state.get('active_job') or state.get('active_run_id') or phase['scientific_training_admitted']:raise ValueError('Idle held science required')
  case_path=base/'case-execution/tr17-b-v110-reference-cut-001.json';case=read_json(case_path)
  if case['exit_code'] or not case['complete']:raise ValueError('Actual GPU reference cut must pass first')
  run=root/'runs'/case['run_id'];nextstep=read_json(run/'remote-results/TR17-cold-next-step-comparison.json')
  if not nextstep['complete'] or nextstep['cold_next_step_max_abs']>5e-6:raise ValueError('Actual cold next-step difference failed')
  extend(root,remaining_GPU_hours=None,remaining_CPU_hours=None,raw_additions={'engineering_run_ids':1},
   reason='One latest-only CPU full-hash/ACK reference-core checkpoint delta after actual B110 GPU positive PPO/fullBPTT/cold recovery; original suites reused.',
   evidence=[reference(root,case_path),reference(root,run/'remote-results/TR17-cold-next-step-comparison.json')],remaining_science={'A':0,'B':74837})
  cfg={'project_path':str(root),'forward_phase':'TR17','hypothesis_id':'TR17','budget_hypothesis_id':'TR17',
   'job_kind':'compact_audit','audit_variant':'tr17_runtime_cpu','workers':1,'maximum_attempts':1,'engineering_only':True,
   'TR17_authorization':AUTH,'TR17_protocol':phase['protocol'],'training_wall_seconds':1800,
   'source_run_id':run.name,'baseline_update_digest':baseline_digest(root),'latest_only':True}
  path=base/'configs/tr17-b-v110-reference-archive-001.json'
  register(root,cfg,path,'Latest new reference-core B110 checkpoint/ACK/partial cursor CPU delta only, zero science')
  print({'config':path.relative_to(root).as_posix(),'source':run.name,'CPU_seconds_max':1800})

if __name__=='__main__':main()
