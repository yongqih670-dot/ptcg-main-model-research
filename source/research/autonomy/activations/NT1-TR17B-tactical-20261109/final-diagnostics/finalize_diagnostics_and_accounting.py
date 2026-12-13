"""Bounded report-only final support after the fixed finite executor exits."""
from pathlib import Path
import importlib.util,json,math,subprocess,sys,time

R=Path(__file__).resolve().parents[5];sys.path.insert(0,str(R));sys.path.insert(0,str(R/'scripts'))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from nt1_science_pipeline import support

def run():
 folder=Path(__file__).resolve().parent;base=folder.parent
 frozen=read_json(folder/'AGGREGATOR_PRE_EVALUATION_RECEIPT_003.json')
 for name,digest in frozen['files'].items():
  if sha256(folder/name)!=digest:raise ValueError('Pre-evaluation report implementation changed')
 state=read_json(R/'research/autonomy/state.json');phase=state['forward_phases']['NT1'];policy=read_json(R/'research/autonomy/policy.json')
 if state.get('active_job') or state.get('active_run_id'):raise ValueError('Original jobs must be fully reconciled first')
 finite=read_json(base/'FINITE_EXECUTION_STATUS.json')
 if finite['status']!='complete':raise ValueError('Original finite executor must exit successfully before final support')
 if phase['status']!='complete' or not phase.get('no_further_training'):raise ValueError('Scientific stage must be fully closed')
 if (R/'research/autonomy/STOP').exists() or phase.get('user_stop') or state.get('current_user_pause'):
  raise ValueError('Current user stop applies; do not start a new support process')
 # A bounded report reads existing outputs only; no new engineering/science raw.
 budget=state['budget_used'];baseline=phase['baseline_budget_used'];maximum_seconds=1800
 stage_remaining=phase['CPU_hours_max']-(budget['cpu_job_wall_hours']-baseline['cpu_job_wall_hours'])
 project_remaining=policy['budget']['cpu_job_wall_hours_max']-policy['budget']['cpu_job_wall_hours_reserved_final']-budget['cpu_job_wall_hours']
 if min(stage_remaining,project_remaining)<1.3*maximum_seconds/3600:
  raise ValueError('Report requires a prospective measured CPU-budget amendment; never spend protected final reserves')
 if (policy['budget']['gpu_job_wall_hours_reserved_final'],policy['budget']['cpu_job_wall_hours_reserved_final'])!=(8,12):
  raise ValueError('Original protected compute reserves changed')
 if (policy['budget']['gpu_job_wall_hours_max']-budget['gpu_job_wall_hours']<8
  or policy['budget']['executed_research_experiments_max']-budget['executed_research_experiments']<6):
  raise ValueError('Protected final compute/raw balances must remain available')
 result=R/'research/autonomy/NT1_RESULTS.json';decision=R/'research/autonomy/NT1_STAGE_DECISION.json'
 initial_refs=[{'path':p.relative_to(R).as_posix(),'sha256':sha256(p)} for p in (result,decision)]
 final=R/'research/autonomy/NT1_FINAL_DELIVERY.json'
 if final.exists():raise ValueError('Immutable final delivery already exists')
 with support('fixed_replay_public_diagnostics_and_actual_failure_review'):
  child=subprocess.run([sys.executable,'-B','-X','utf8',str(folder/'assemble_diagnostics.py')],cwd=R,timeout=maximum_seconds,
   capture_output=True,text=True,encoding='utf-8')
  if child.returncode:raise RuntimeError(child.stderr[-5000:] or child.stdout[-5000:])
  print(child.stdout,flush=True)
 # The support timer is posted before final accounting is sealed.
 state=read_json(R/'research/autonomy/state.json');phase=state['forward_phases']['NT1'];budget=state['budget_used']
 for reference in initial_refs:
  if sha256(R/reference['path'])!=reference['sha256']:raise ValueError('Original scientific result/decision must remain immutable')
 supplement=R/'research/autonomy/NT1_DIAGNOSTICS_SUPPLEMENT.json';data=read_json(supplement)
 if not data['complete'] or data['new_native_episodes'] or data['new_optimizer_steps']:raise ValueError('Report scope differs')
 payload={'at':utcnow(),'complete':True,'original_results_and_decision':initial_refs,
  'diagnostic_supplement':{'path':supplement.relative_to(R).as_posix(),'sha256':sha256(supplement)},
  'classification':read_json(result)['classification'],'scientific_training_stopped':True,
  'new_strength_samples_beyond_frozen24150':0,'new_native_episodes_during_reporting':0,
  'full_stage_accounting_including_report_postflight':{'GPU_job_hours':budget['gpu_job_wall_hours']-baseline['gpu_job_wall_hours'],
   'CPU_job_hours':budget['cpu_job_wall_hours']-baseline['cpu_job_wall_hours'],
   'project_budget_used_snapshot':budget,'stage_baseline':baseline,
   'support_receipts':phase.get('finite_support_CPU_receipts',[])},
  'final_reserves_preserved':{'GPU_hours':8,'CPU_hours':12,'research_raw':6},
  'champion_changed':False,'submission_made':False,'original_Goal_still_paused':True,
  'large_original_data_locations':'Full original local/server archives retained; no external full archive upload.'}
 atomic_json(final,payload)
 phase['final_delivery']={'path':final.relative_to(R).as_posix(),'sha256':sha256(final)}
 phase['diagnostics_complete']=True
 state.update(updated_at=utcnow(),next_action='NT1 fixed scientific stage, required diagnostics and accounting complete; retain full local/server data. No further work authorized.')
 atomic_json(R/'research/autonomy/state.json',state)
 subprocess.run([sys.executable,'-B','-X','utf8',str(R/'scripts/refresh_NT1_continuation.py')],cwd=R,check=True)
 return {'complete':True,'final_delivery':phase['final_delivery'],'classification':payload['classification']}

if __name__=='__main__':print(json.dumps(run(),ensure_ascii=False))
