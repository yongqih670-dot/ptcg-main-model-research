"""One finite continuation to the fixed TR16 endpoint and frozen evaluation."""
from pathlib import Path
import json,os,sys,time
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R));sys.path.insert(0,str(R/'scripts'))
import psutil
import execute_TR16 as e
from TR16_confirmed_preflight import check
from TR16_finite_executor import update_continuation
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
D=e.DEST/'confirmed-revision-20261103'
def main():
 s=e.idle_state();p=s['forward_phases']['TR16'];assert p['actual_unique']==520633
 start=len(p['training_run_ids'])+1;maximum=p['raw_limits']['training_run_ids']
 if start==5:assert p.get('dependency_repair_authority') and maximum==11
 elif start==4:assert p.get('zero_start_repair_authority') and maximum==10
 else:assert start==3 and maximum==9
 assert read_json(D/'CPU_TRANSPORT_ACCEPTED.json')['complete'] and not p.get('transport_difference_pending')
 assert p['quota_proposal_activated']
 e.EXECUTOR_MANIFEST_SHA=sha256(e.DEST/'executor-source-manifest.json');e.verify_sources()
 lock=e.DEST/'executor.lock'
 with lock.open('x',encoding='utf-8') as f:json.dump({'pid':os.getpid(),'created':psutil.Process().create_time(),'at':utcnow()},f)
 began=time.monotonic();segments=read_json(e.DEST/'transport-recovery-20261103/RECOVERED_SEGMENTS.json')
 try:
  proof=read_json(R/p['latest_full_state_audit']['path']);e.publish('confirmed_v68_ready',actual_unique=520633,pending=6430)
  for number in range(start,maximum+1):
   check(f'before-segment-{number:03d}',segments)
   cfg=e.make_training(number,proof)
   cfg.update(reserved_future_bytes=16*2**30,engineering_only=False,parent_acceptance_only=False,
    no_training_updates=False,inline_archive_postflight=True,storage_prelaunch_receipt=e.reference(D/'SERVER_STORAGE_ACTIVATED.json'))
   cfg.pop('TR16_latest_acceptance',None)
   rid,_=e.run_job(cfg,f'tr16-s{number:03d}',True,28800)
   _,proof=e.audit_source(rid,f'tr16-s{number:03d}-archive');e.publish_volume(proof)
   a=read_json(R/'runs'/rid/'attempts.json');assert len(a)==1;a=a[0]
   row={'run_id':rid,'actual_unique':proof['actual_unique'],'counted_execution_seconds':a['counted_execution_seconds'],
    'wall_seconds':a['seconds'],'verified_shared_wait_seconds':a.get('verified_shared_wait_seconds',0),
    'waiting_identity_verified':True,'terminal_verified':True,'complete_archive_ACK':True,'two_recovery_points_verified':proof['two_recovery_points_retained']}
   segments.append(row);atomic_json(D/'SEGMENTS.json',segments)
   s=e.idle_state();p=s['forward_phases']['TR16'];p.update(scientific_training_started=True,last_segment_receipt=row)
   s.update(updated_at=utcnow(),current_phase='TR16_confirmed_scientific_continuation',next_action='Continue only the accepted latest full state within measured quota; stop at fixed1007152 then frozen evaluation.')
   atomic_json(R/'research/autonomy/state.json',s);update_continuation(s)
   e.publish('scientific_segment_complete',segment=number,actual_unique=proof['actual_unique'],new_unique=proof['new_unique'],timing=row)
   if proof['actual_unique']>=e.TARGET:break
  if proof['actual_unique']<e.TARGET:raise RuntimeError('Authorized training raw exhausted below fixed target; no automatic extra raw')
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
  cost=D/f'executor-CPU-accounting-{os.getpid()}.json';record={'at':utcnow(),'CPU_job_seconds':overhead,
   'method':'finite coordinator gross minus all controlled gross intervals','controller_pid':os.getpid(),'charged':not bool(s.get('active_job') or s.get('active_run_id'))}
  atomic_json(cost,record)
  if record['charged']:
   s['budget_used']['cpu_job_wall_hours']+=overhead/3600;p=s['forward_phases']['TR16'];p.setdefault('previous_executor_CPU_accounting',[]).append(p.get('executor_CPU_accounting'))
   p['executor_CPU_accounting']=e.reference(cost);atomic_json(R/'research/autonomy/state.json',s);update_continuation(s)
  if lock.exists() and read_json(lock).get('pid')==os.getpid():lock.unlink()
if __name__=='__main__':main()
