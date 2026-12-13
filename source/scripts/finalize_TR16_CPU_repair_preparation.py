"""Preserve the failed case and prepare a reviewable, unlaunched bounded repair."""
from pathlib import Path
from datetime import datetime
import sys,time,json
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
D=R/'research/autonomy/activations/TR16-volume-600000-20261102/confirmed-revision-20261103'
def ref(p):return {'path':p.relative_to(R).as_posix(),'sha256':sha256(p)}
def main():
 s=read_json(R/'research/autonomy/state.json');validate_no_unreconciled_remote(R,s);p=s['forward_phases']['TR16']
 assert not s.get('active_job') and not s.get('active_run_id') and len(p['engineering_run_ids'])==4
 assert p['raw_limits']['engineering_run_ids']==4 and p['actual_unique']==520633
 rid='20261103T042930Z_tr16-net-cpu_c80246';attempt=read_json(R/'runs'/rid/'attempts.json')[0]
 assert attempt['status']=='failed' and attempt['attempt']==1
 original=read_json(D/'INITIAL_PREPARATION_CPU_POSTED.json');since=datetime.fromisoformat(original['at']).timestamp()
 coordinator=read_json(D/'CPU_ACCEPTANCE_COORDINATOR_ACCOUNTING.json')['CPU_seconds']
 seconds=max(0,time.time()-since-attempt['seconds']-coordinator)
 cost=D/'SUPPLEMENTAL_PREPARATION_CPU_POSTED.json';assert not cost.exists()
 atomic_json(cost,{'at':utcnow(),'CPU_seconds':seconds,'method':'preparation since initial posting minus already charged CPU attempt and coordinator intervals',
  'since_unix':since,'excluded_attempt_seconds':attempt['seconds'],'excluded_coordinator_seconds':coordinator})
 s['budget_used']['cpu_job_wall_hours']+=seconds/3600;p['confirmed_revision_supplemental_CPU']=ref(cost)
 review=read_json(D/'CPU_REPAIR_REVIEW.json');review['sources'].update({'ptcg_lab/tr16_scope.py':sha256(R/'ptcg_lab/tr16_scope.py')})
 review['prepared_science_controller_sources']={n:sha256(R/n) for n in ['scripts/TR16_confirmed_executor.py','scripts/TR16_confirmed_preflight.py','scripts/launch_TR16_confirmed.py','scripts/activate_TR16_confirmed_runtime.py']}
 review['remaining_stage_CPU_hours']=p['CPU_hours_max']-(s['budget_used']['cpu_job_wall_hours']-p['baseline_budget_used']['cpu_job_wall_hours'])
 review['updated_at']=utcnow();atomic_json(D/'CPU_REPAIR_REVIEW.json',review)
 p.update(CPU_repair_review=ref(D/'CPU_REPAIR_REVIEW.json'),transport_difference_pending=True,next_segment_admission='awaiting_one_additional_CPU_engineering_raw_authority')
 s.update(updated_at=utcnow(),status='awaiting_CPU_acceptance_raw_confirmation',current_phase='TR16_CPU_TRANSPORT_REPAIR_READY_AWAITING_SINGLE_RAW_AUTHORITY',
  next_action='Capacity240/200 and confirmed project139GPU/TR1670GPU/train9 caps are active. Initial CPU transport raw4 failed on missing reattachment admit dependency; exact terminal journal and fee retained. Fix plus17 local regressions ready. One additional CPU engineering raw4->5 (<=1800s inside unchanged13CPUh) needs confirmation; no science until full difference acceptance. Latest v68/520633/6430pending retained; controller prepared, not launched.')
 atomic_json(R/'research/autonomy/state.json',s)
 c=read_json(R/'research/autonomy/latest-continuation.json');c.update(at=utcnow(),current_phase=s['current_phase'],next_action=s['next_action'],TR16=p,budget_snapshot=s['budget_used'],remote_job=s['remote_job'],active_run_id=None,active_job_identity=None)
 atomic_json(R/'research/autonomy/latest-continuation.json',c)
 with (R/'research/autonomy/CURRENT_GOAL.md').open('a',encoding='utf-8') as f:
  f.write('\n\nTR16 confirmed revision CPU case: engineering raw004/one immutable attempt failed on a missing self.admit dependency in attach_live after three real same-kernel chunk/ACK/attachment-response-loss reconnects. Owned CPU fixture was stopped, exact positive manager started/stopped proof reconciled; zero scientific updates and no GPU. Dependency fixed and17 local regression checks pass, including actual base Agent.status integration. Original engineering4/4 and one-attempt contract are exhausted; no new case/attempt is started pending explicit raw4->5 CPU-only approval, <=1800s within unchanged13CPUh. Science v68/520633/pending6430 and confirmed quota/storage unchanged; finite remaining-segment controller is prepared but unlaunched. Review: activations/TR16-volume-600000-20261102/confirmed-revision-20261103/CPU_REPAIR_REVIEW.json.\n')
 print(json.dumps({'repair_ready':True,'local_tests':17,'GPU_budget_max':139,'TR16_GPU_max':70,'engineering_used_max':[4,4],
  'stage_CPU_hours_remaining':review['remaining_stage_CPU_hours'],'science_active':False,'science_latest':520633,'pending':6430,'extra_raw_unactivated':True}))
if __name__=='__main__':main()
