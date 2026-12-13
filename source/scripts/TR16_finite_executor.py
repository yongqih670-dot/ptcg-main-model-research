"""One finite sole-controller sequence: latest-only acceptance, <=6 raw, eval."""
from pathlib import Path
import copy,json,os,sys,time
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R));sys.path.insert(0,str(R/'scripts'))
import execute_TR16 as e
from TR16_preflight import check
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
import psutil
D=e.DEST

def update_continuation(s):
 c=read_json(R/'research/autonomy/latest-continuation.json')
 c.update(at=utcnow(),TR16=s['forward_phases']['TR16'],current_phase=s['current_phase'],
          active_run_id=s.get('active_run_id'),budget_snapshot=s['budget_used'],next_action=s.get('next_action'))
 atomic_json(R/'research/autonomy/latest-continuation.json',c)

def main():
 s=e.idle_state();phase=s['forward_phases']['TR16'];assert not phase['training_run_ids']
 assert len(phase['engineering_run_ids']) in (0,1)
 repaired=bool(phase['engineering_run_ids'])
 if repaired:
  assert read_json(D/'storage-binding-repair/FAILED_READONLY_INIT.json')['service_never_created']
  assert read_json(D/'storage-binding-repair/READONLY_HANDSHAKE_PASSED.json')['complete']
 e.EXECUTOR_MANIFEST_SHA=sha256(D/'executor-source-manifest.json');e.verify_sources()
 lock=D/'executor.lock'
 with lock.open('x',encoding='utf-8') as f:json.dump({'pid':os.getpid(),'created':psutil.Process().create_time(),'at':utcnow()},f)
 began=time.monotonic();segments=[]
 try:
  check('before-latest-parent',segments)
  parent_proof=read_json(R/phase['latest_full_state_audit']['path'])
  cfg=e.make_training(0,parent_proof)
  cfg.update(engineering_only=True,parent_acceptance_only=True,TR16_latest_acceptance=True,
   no_training_updates=True,training_wall_seconds=3600,reserved_future_bytes=2*2**30,inline_archive_postflight=False,
   primary_change='Latest complete v54 exact CUDA/model/optimizer/all-RNG restore; zero decisions or optimizer updates.',
   success_criteria='Latest-only complete recovery, two retained points, unchanged self snapshot and full archive ACK; zero science.')
  rid,metrics=e.run_job(cfg,'tr16-v54-latest-GPU-acceptance-repair001' if repaired else 'tr16-v54-latest-GPU-acceptance',False,3600)
  if not metrics.get('parent_acceptance_passed') or metrics.get('optimizer_steps_executed')!=0:
   raise ValueError('Latest-parent zero-update gate failed')
  audit={'job_kind':'compact_audit','audit_variant':'tr16_full_archive','hypothesis_id':'TR16_ARCHIVE_ACCEPTANCE',
   'budget_hypothesis_id':'TR16','engineering_only':True,'training_wall_seconds':1800,
   'source_run_id':rid,'baseline_update_digest':phase['baseline_update_digest'],'acceptance_reuse':phase['acceptance_reuse']}
  aid,proof=e.run_job(audit,'tr16-v54-latest-archive-acceptance',False,1800)
  if not proof.get('complete') or not proof.get('local_and_server_full_recovery_verified') or proof['new_unique']!=0:
   raise ValueError('Latest-parent full archive/cold recovery not accepted')
  s=e.idle_state();p=s['forward_phases']['TR16']
  p.update(latest_parent_acceptance=e.reference(R/'runs'/aid/'metrics.json'),latest_parent_acceptance_pending=False,
   latest_parent_GPU_run=rid,latest_parent_archive_run=aid)
  s['current_phase']='TR16_scientific_training';s['updated_at']=utcnow();atomic_json(R/'research/autonomy/state.json',s);update_continuation(s)
  e.publish('latest_parent_accepted_science_pending',run_id=rid,archive_run_id=aid,actual_unique=407152)
  # Scientific parenting stays on original complete TR15 state; disposable
  # zero-update engineering snapshots never become scientific parents.
  proof=parent_proof
  for segment in range(1,7):
   gate=check(f'before-segment-{segment:03d}',segments)
   config=e.make_training(segment,proof)
   config.update(reserved_future_bytes=16*2**30,engineering_only=False,parent_acceptance_only=False,
    no_training_updates=False,inline_archive_postflight=True,storage_prelaunch_receipt=e.reference(D/'SERVER_STORAGE_ACTIVATED.json'))
   config.pop('TR16_latest_acceptance',None)
   rid,_=e.run_job(config,f'tr16-volume-segment-{segment:03d}',True,28800)
   _,proof=e.audit_source(rid,f'tr16-volume-segment-{segment:03d}-archive');e.publish_volume(proof)
   attempts=read_json(R/'runs'/rid/'attempts.json');assert len(attempts)==1
   timing=attempts[0]
   row={'run_id':rid,'actual_unique':proof['actual_unique'],'counted_execution_seconds':timing['counted_execution_seconds'],
    'wall_seconds':timing['seconds'],'verified_shared_wait_seconds':timing.get('verified_shared_wait_seconds',0),
    'waiting_identity_verified':True,'terminal_verified':True,'complete_archive_ACK':True,
    'two_recovery_points_verified':proof['two_recovery_points_retained']}
   segments.append(row);atomic_json(D/'SEGMENTS.json',segments)
   s=e.idle_state();p=s['forward_phases']['TR16'];p['scientific_training_started']=True;p['last_segment_receipt']=row
   atomic_json(R/'research/autonomy/state.json',s);update_continuation(s)
   e.publish('scientific_segment_complete',segment=segment,actual_unique=proof['actual_unique'],new_unique=proof['new_unique'],timing=row)
   if proof['actual_unique']>=e.TARGET:break
  if proof['actual_unique']<e.TARGET:raise RuntimeError('Six scientific raw exhausted below fixed endpoint; no automatic seventh raw')
  s=e.idle_state();p=s['forward_phases']['TR16'];p.update(training_finished=True,training_target_reached=proof['actual_unique'],
   actual_target_overshoot=proof['actual_unique']-e.TARGET,no_further_training=True)
  s['current_phase']='TR16_fixed_endpoint_evaluation';atomic_json(R/'research/autonomy/state.json',s);update_continuation(s)
  spec=e.materialize_agent(proof);evaluations=e.evaluate_endpoint(spec)
  from ptcg_lab.tr16_analysis import finish
  finish(R,proof,evaluations);e.publish('complete',actual_additional_unique=proof['new_unique'],endpoint_evaluations=evaluations)
 except BaseException as error:
  e.publish('needs_controller_attention',error=type(error).__name__+': '+str(error),no_blind_restart=True);raise
 finally:
  s=read_json(R/'research/autonomy/state.json');overhead=max(0,time.monotonic()-began-e.ATTEMPT_GROSS_SECONDS)
  record={'at':utcnow(),'CPU_job_seconds':overhead,'method':'finite coordinator gross minus all controlled gross intervals',
   'controller_pid':os.getpid(),'charged':not bool(s.get('active_job') or s.get('active_run_id'))}
  cost_path=D/f'executor-CPU-accounting-{os.getpid()}.json'
  atomic_json(cost_path,record)
  if record['charged']:
   s['budget_used']['cpu_job_wall_hours']+=overhead/3600;s['forward_phases']['TR16']['executor_CPU_accounting']=e.reference(cost_path)
   atomic_json(R/'research/autonomy/state.json',s);update_continuation(s)
  if lock.exists() and read_json(lock).get('pid')==os.getpid():lock.unlink()

if __name__=='__main__':main()
