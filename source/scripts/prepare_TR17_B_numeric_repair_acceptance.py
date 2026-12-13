"""Register the actual latest-B disposable PPO/cold difference, after parity proof."""
import copy, subprocess, sys
from pathlib import Path

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root));sys.path.insert(0,str(root/'scripts'))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from tr17_control_support import reference,register,freeze_runtime_candidate,source,archive_sources
from tr17_budget_support import extend
from tr17_science_pipeline import support

BASE=root/'research/autonomy/activations/TR17-full-scheme-AB-20261104'
DEST=BASE/'science-b001-recovery-20261105'
SOURCE='20261105T035922Z_tr17-b-science-001_fe278e'

def main():
 with support('B_latest_FP32_numeric_path_actual_PPO_cold_acceptance_preparation'):
  state_path=root/'research/autonomy/state.json';state=read_json(state_path);phase=state['forward_phases']['TR17']
  if state.get('active_job') or state.get('active_run_id') or phase['scientific_training_admitted']:
   raise ValueError('Closed diagnosis and continuing scientific hold required')
  if phase['arms']['B']['latest_scientific_source']!=SOURCE or phase['arms']['B']['actual_new_unique']!=8362:
   raise ValueError('Only the latest accepted B scientific state may be cloned')
  binding_path=DEST/'NUMERICAL_PATH_CANDIDATE_BOUND.json';binding=read_json(binding_path)
  diagnostic=read_json(root/binding['full_input_diagnosis']['path'])
  if sha256(root/binding['full_input_diagnosis']['path'])!=binding['full_input_diagnosis']['sha256']:
   raise ValueError('Actual full-input diagnosis changed')
  chosen=next(row for row in diagnostic['cases'] if row['case']==binding['selected_case'])
  if not chosen['metrics']['complete'] or diagnostic['optimizer_steps_executed'] or diagnostic['new_sampled_decisions']:
   raise ValueError('Actual zero-update full-input pass required')
  for name,digest in binding['candidate_source_hashes'].items():
   if sha256(root/name)!=digest:raise ValueError('Reviewed numerical implementation changed: '+name)
  with (DEST/'CPU-numeric-path-and-ticket-regression.log').open('xb') as log:
   result=subprocess.run([sys.executable,'-X','utf8','-m','unittest',
    'tests.test_tr17_fp32_norm','tests.test_tr17_gpu_numeric_path','tests.test_tr17_engineering_limit',
    'tests.test_tr17_runtime','tests.test_tr17_optimizer_snapshot','tests.test_tr17_transaction',
    'tests.test_tr17_case_receipt','-v'],cwd=root,stdout=log,stderr=subprocess.STDOUT,timeout=180)
  if result.returncode:raise ValueError('Numerical path or unchanged safety/transaction boundaries failed')
  run=root/'runs'/SOURCE;index_path=run/'remote-results/recovery-v2.json';index=read_json(index_path)
  if sha256(index_path)!='ac0b22cb99b844740711c89207061a849d4fc5050a9890f6af438ec1da74575a':
   raise ValueError('Exact latest B recovery graph changed')
  if index['points'][-1]['generation']!=13:raise ValueError('Latest B generation differs')
  runtime=freeze_runtime_candidate(root)
  amendment_path=DEST/'PROSPECTIVE_NUMERIC_ACCEPTANCE_TICKET.json'
  if amendment_path.exists():raise ValueError('Existing prospective ticket needs inspection, never overwrite')
  # Diagnosis includes the measured full source preparation and parity replay.
  # Prior genuine B cut/cold checks cost1134.703s. Add both actual measured costs
  # (a deliberately conservative double count of some preparation), then30%.
  diagnosis_case=read_json(BASE/'case-execution/tr17-b-numerical-diagnosis-004.json')
  measured_basis=diagnosis_case['charged_seconds']+1134.703
  if measured_basis*1.3>5400:raise ValueError('Measured+30% forecast exceeds this finite proposed ticket')
  before=DEST/'before-numeric-acceptance-ticket';before.mkdir()
  (before/'state.json').write_bytes(state_path.read_bytes())
  (before/'policy.json').write_bytes((root/'research/autonomy/policy.json').read_bytes())
  atomic_json(amendment_path,{'at':utcnow(),'authority':phase['authority'],'new_tickets_only':True,
   'original_GPU_engineering_seconds':phase.get('GPU_engineering_job_seconds_max',3600),
   'new_GPU_engineering_seconds':5400,'measured_full_latest_source_diagnosis':reference(root,BASE/'case-execution/tr17-b-numerical-diagnosis-004.json'),
   'prior_actual_B_cut_and_cold_GPU_seconds':1134.703,'conservative_sum_seconds':measured_basis,
   'forecast_margin':1.3,'forecast_seconds':measured_basis*1.3,
   'original_closed_tickets_attempts_costs_and_final_reserves_unchanged':True,
   'stage_GPU72_CPU24_and_scientific_quantity_unchanged':True,
   'purpose':'One actual latest B full8402 PPO positive cut/full BPTT/two-point cold/next-step acceptance, no science credit'})
  phase['GPU_engineering_job_seconds_max']=5400
  phase.setdefault('job_limit_amendments',[]).append(reference(root,amendment_path))
  atomic_json(state_path,state)
  extend(root,remaining_GPU_hours=None,remaining_CPU_hours=None,raw_additions={'engineering_run_ids':1},
   reason='One necessary real latest-B GPU numerical/PPO/cold delta after an actual frozen full8402-input FP32 pass.',
   evidence=[reference(root,binding_path),reference(root,amendment_path)],remaining_science={'A':0,'B':91638})
  cfg=copy.deepcopy(read_json(run/'config.json'))
  for key in ('TR17_frozen_start','TR17_acceptance_bundle','TR17_fork_input'):
   cfg.pop(key,None)
  cfg.update(engineering_only=True,TR17_engineering_case='cut',training_wall_seconds=5400,
   source_run_id=SOURCE,existing_restore_source=source(root,SOURCE),
   source_v2={'index_sha256':sha256(index_path),'point':index['points'][-1]},
   local_archive_sources=archive_sources(root,SOURCE),framework_v3_manifest=runtime,
   inline_archive_postflight=False,reserved_future_bytes=2*2**30,gpu_index=6,gpu_uuid=None)
  config_path=BASE/'configs/tr17-b-latest-numeric-cut-001.json'
  register(root,cfg,config_path,'Disposable clone of scientific Bv108/full8402 pending; real FP32 GPU positive PPO and cold next-step, zero scientific credit')
  atomic_json(DEST/'ACTUAL_NUMERIC_ACCEPTANCE_REGISTERED.json',{'at':utcnow(),'runtime_manifest':runtime,
   'config':reference(root,config_path),'source_run_id':SOURCE,'source_generation':13,'source_unique':847482,
   'pending_decisions':8402,'cursor':88,'chosen_full_input_pass':binding['selected_case'],
   'source_scientific_checkpoint_never_overwritten':True,'scientific_training_still_held':True,
   'CPU_tests':reference(root,DEST/'CPU-numeric-path-and-ticket-regression.log')})
  print({'config':config_path.relative_to(root).as_posix(),'GPU_seconds_max':5400,'runtime':runtime})

if __name__=='__main__':main()
