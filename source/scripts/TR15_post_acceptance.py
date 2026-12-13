"""Last authorized storage repair, remaining science raw, fixed endpoint eval."""
from pathlib import Path
import json,os,sys,time
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R));sys.path.insert(0,str(R/'scripts'))
import execute_TR15 as e
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.tr15_framework import validate_report
import psutil
D=e.DEST;F=D/'recovery-20261102'

def main():
 s=e.idle_state();phase=s['forward_phases']['TR15']
 from ptcg_lab.tr15_acceptance_reuse import validate_local
 validate_local(R,phase['acceptance_reuse']);validate_report(read_json(R/phase['native_GPU_acceptance']['path']))
 if len(phase['training_run_ids'])!=1 or len(phase['engineering_run_ids'])!=7 or phase['actual_additional_unique']!=0:
  raise ValueError('Continuation does not match the one failed zero-service science startup')
 if not read_json(F/'SCIENCE_INIT_RECONCILED.json')['service_never_created']:raise ValueError('Failed initialization is not reconciled')
 e.EXECUTOR_MANIFEST_SHA=sha256(D/'executor-source-manifest.json');e.verify_sources()
 lock=D/'executor.lock'
 with lock.open('x',encoding='utf-8') as stream:json.dump({'pid':os.getpid(),'created':psutil.Process().create_time(),'at':utcnow()},stream)
 began=time.monotonic()
 try:
  cfg=read_json(F/'storage-gap-configuration.json')
  aid,archive=e.run_job(cfg,'tr15-storage-reserve-gap',False,1800)
  if not archive.get('complete') or not archive['models_optimizer_checkpoints_league_and_experiment_records_unchanged']:
   raise ValueError('Last lossless archival did not complete')
  # Include exact existing256MiB admission guard plus128MiB initialization
  # headroom, without changing the80GiB server hard limit.
  if archive['logical_after_bytes']+16*2**30+384*2**20>80*2**30:
   raise ValueError('Measured storage still cannot admit the unchanged scientific reservation')
  s=e.idle_state();phase=s['forward_phases']['TR15'];phase['final_storage_preparation']=e.reference(R/'runs'/aid/'metrics.json')
  phase['scientific_training_started']=False
  atomic_json(R/'research/autonomy/state.json',s)
  proof=read_json(R/phase['latest_full_state_audit']['path'])
  config=e.make_training(2,proof)
  config.update(reserved_future_bytes=16*2**30,engineering_only=False,TR15_native_acceptance=False,
                storage_prelaunch_receipt=e.reference(R/'runs'/aid/'metrics.json'))
  rid,_=e.run_job(config,'tr15-selfplay-segment-002',True,28800)
  _,proof=e.audit_source(rid,'tr15-selfplay-segment-002-archive');e.publish_volume(proof)
  if proof['actual_unique']<e.TARGET:raise RuntimeError('The final authorized scientific raw ended below the fixed target; complete latest positive state retained, no third raw authorized')
  s=e.idle_state();phase=s['forward_phases']['TR15']
  phase.update(training_finished=True,scientific_training_started=True,training_target_reached=proof['actual_unique'],
               actual_target_overshoot=proof['actual_unique']-e.TARGET,no_further_training=True)
  s['current_phase']='TR15_fixed_endpoint_evaluation';atomic_json(R/'research/autonomy/state.json',s)
  spec=e.materialize_agent(proof);evaluations=e.evaluate_endpoint(spec)
  from ptcg_lab.tr15_analysis import finish
  finish(R,proof,evaluations);e.publish('complete',actual_additional_unique=proof['new_unique'],endpoint_evaluations=evaluations)
 except BaseException as error:
  e.publish('needs_controller_attention',error=type(error).__name__+': '+str(error),no_blind_restart=True);raise
 finally:
  s=read_json(R/'research/autonomy/state.json');overhead=max(0,time.monotonic()-began-e.ATTEMPT_GROSS_SECONDS)
  record={'at':utcnow(),'CPU_job_seconds':overhead,'method':'finite coordinator gross minus all completed or failed controlled gross intervals',
          'controller_pid':os.getpid(),'charged':not bool(s.get('active_job') or s.get('active_run_id'))}
  if record['charged']:
   s['budget_used']['cpu_job_wall_hours']+=overhead/3600
   atomic_json(F/'post-acceptance-CPU-accounting.json',record)
   s['forward_phases']['TR15']['post_acceptance_CPU_accounting']=e.reference(F/'post-acceptance-CPU-accounting.json')
   atomic_json(R/'research/autonomy/state.json',s)
   c=read_json(R/'research/autonomy/latest-continuation.json')
   c.update(at=utcnow(),TR15=s['forward_phases']['TR15'],active_run_id=s.get('active_run_id'),budget_snapshot=s['budget_used'],current_phase=s['current_phase'])
   atomic_json(R/'research/autonomy/latest-continuation.json',c)
  else:atomic_json(F/'post-acceptance-CPU-accounting-pending.json',record)
  if lock.exists() and read_json(lock).get('pid')==os.getpid():lock.unlink()

if __name__=='__main__':main()
