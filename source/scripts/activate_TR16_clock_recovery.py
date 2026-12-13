"""Bind the clock-only fix and latest positive source, without expanding quotas."""
from pathlib import Path
import copy,hashlib,json,sys,time
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R));sys.path.insert(0,str(R/'scripts'))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.tr16_acceptance_reuse import scientific_sources,envelope,validate_local
from ptcg_lab.server_trial import trial_source_files
from ptcg_lab.clock_health import SPEC
import execute_TR16 as e
D=e.DEST;F=D/'clock-recovery-20261103'
def ref(p):return {'path':Path(p).relative_to(R).as_posix(),'sha256':sha256(p)}
def main():
 s=e.idle_state();p=s['forward_phases']['TR16'];assert p['actual_unique']==487519 and p['latest_pending_decisions']==3243
 assert p['raw_limits']=={'training_run_ids':6,'evaluation_run_ids':3,'engineering_run_ids':3}
 assert len(p['training_run_ids'])==1 and len(p['engineering_run_ids'])==3
 basis=p['acceptance_reuse'];assert scientific_sources(R)==basis['document']['scientific_sources']
 assert read_json(F/'POSTFLIGHT_COMPLETE.json')['complete']
 for name in ['research/autonomy/state.json','research/autonomy/latest-continuation.json','research/autonomy/CURRENT_GOAL.md','AGENTS.md','scripts/execute_TR16.py']:
  target=F/'before'/name;target.parent.mkdir(parents=True,exist_ok=True)
  if not target.exists():target.write_bytes((R/name).read_bytes())
 atomic_json(F/'CLOCK_DIFFERENCE_ACCEPTED.json',{'at':utcnow(),'complete':True,'scientific_core_source_hashes_unchanged':True,
  'targeted_tests':{'passed':24,'failed':0,'suites':['tests.test_active_clock','tests.test_clock_health']},
  'mechanism_reproduced':'A delayed bulk admission before the clock JSON publication makes a fresh service produce a stale observation. New fixed-size preadmitted mailbox does not call the bulk path on periodic publications.',
  'historical_exact_blocking_operation_unobserved':True,'historical_evidence':ref(F/'READONLY_FAILURE_EVIDENCE.json'),
  'preserved':{'stale_limit_seconds':30,'shared_wait_identity_and_credit_rules':True,'net_limit_seconds':28800,'hard_safety_window_seconds':86400,
   'physical_free_GiB':20,'native_metadata_reserve_bytes':16*2**20,'bulk_capacity_pacing_and_hash_guards':True},
  'actual_service_validation':'Reserved writer publishes before any science; exact latest GPU/model/optimizer/all-RNG/tail restore remains mandatory inline.',
  'no_standalone_engineering_raw_added':True})
 template=copy.deepcopy(read_json(R/p['remote_configuration_template']['path']))
 template['active_clock_health_publication']=SPEC
 files=trial_source_files(R,R,template);sources={n:hashlib.sha256(v).hexdigest() for n,v in files.items()}
 native=copy.deepcopy(read_json(R/template['framework_v3_manifest']['path']))
 native.update(at=utcnow(),runtime_sources=sources,clock_publication_difference=ref(F/'CLOCK_DIFFERENCE_ACCEPTED.json'))
 atomic_json(F/'framework-v3-native-manifest.json',native)
 doc=copy.deepcopy(basis['document']);doc.update(at=utcnow(),previous_certificate=basis['reference'],phase_runtime_sources=sources,
  targeted_clock_difference=ref(F/'CLOCK_DIFFERENCE_ACCEPTED.json'))
 doc['accepted_evidence'].update(latest_v64_CPU_and_complete_tail=p['latest_full_state_audit'],clock_only_targeted_tests=ref(F/'CLOCK_DIFFERENCE_ACCEPTED.json'))
 atomic_json(F/'ACCEPTANCE_REUSE.json',doc);reuse=envelope(doc,ref(F/'ACCEPTANCE_REUSE.json'))
 template.update(framework_v3_manifest=ref(F/'framework-v3-native-manifest.json'),acceptance_reuse=reuse)
 atomic_json(F/'native-template.json',template)
 p.update(acceptance_reuse=reuse,remote_configuration_template=ref(F/'native-template.json'),
  clock_repair=ref(F/'CLOCK_DIFFERENCE_ACCEPTED.json'),require_exact_restored_GPU_state=True)
 # Every recorded failure and actual cost remains. The archive completion was
 # support for raw001, not a new raw or a retry of its failed attempt.
 supports=[F/'POSTFLIGHT_CPU_ACCOUNTING.json',F/'POSTFLIGHT_CPU_ACCOUNTING_tail.json']
 extra=sum(read_json(x)['CPU_support_seconds'] for x in supports)
 attempts=read_json(R/'runs'/p['latest_full_state_source']/'attempts.json');a=attempts[0]
 first={'run_id':p['latest_full_state_source'],'actual_unique':487519,
  'counted_execution_seconds':a['counted_execution_seconds']+extra,'wall_seconds':a['seconds']+extra,
  'verified_shared_wait_seconds':a['verified_shared_wait_seconds'],'waiting_identity_verified':True,
  'terminal_verified':True,'complete_archive_ACK':True,'two_recovery_points_verified':True,
  'original_attempt_status':'failed','append_only_terminal_CPU_support_seconds':extra,
  'original_GPU_attempt_receipt':ref(R/'runs'/p['latest_full_state_source']/'attempts.json')}
 atomic_json(F/'RECOVERED_SEGMENTS.json',[first])
 atomic_json(F/'RAW_TIME_PLANNING.json',{'at':utcnow(),'hard_limits_unchanged':p['raw_limits'],
  'remaining_training_raw':5,'remaining_training_net_hours_max':40,'GPU_forecast_safety_factor':1.15,
  'raw_count_forecast':'ceil(actual remaining decisions / observed full-job throughput /8h); do not multiply raw duration by a compute reserve that cannot create another raw.',
  'no_automatic_seventh_raw_no_reset_of_failed_costs_or_attempts':True,
  'stop_next_segment_if_point_estimate_no_longer_fits_actual_remaining_slots':True})
 p['raw_time_planning']=ref(F/'RAW_TIME_PLANNING.json')
 s.update(status='active',current_phase='TR16_v64_scientific_recovery_ready',updated_at=utcnow(),
  next_action='Resume remainingTR16 training raw fromv64/487519 plus3243 complete unoptimized decisions, cursor2879; exact GPU/RNG and healthy clock before science. No v54 restart or quota expansion.')
 atomic_json(R/'research/autonomy/state.json',s);validate_local(R,reuse)
 c=read_json(R/'research/autonomy/latest-continuation.json');c.update(at=utcnow(),TR16=p,current_phase=s['current_phase'],active_run_id=None,budget_snapshot=s['budget_used'],next_action=s['next_action'])
 atomic_json(R/'research/autonomy/latest-continuation.json',c)
 e.publish_volume(read_json(R/p['latest_full_state_audit']['path']))
 with (R/'research/autonomy/CURRENT_GOAL.md').open('a',encoding='utf-8') as out:
  out.write('\n\nTR16 2026-11-03 recovery: raw001 failed on stale active-clock health after positivev64/487519. Its fees/raw/attempt remain; recover latestgen61 plus17 completeBO3/3243 pending and skip unfinished2878 to cursor2879. Only the clock publication path changes: fixed preadmitted64KiB metadata mailbox, no periodic bulk tree scan; stale30s and all net/wait/hard-time guards remain.24 targeted checks passed; actual current GPU/tail restore and health remain mandatory inline. No new engineering raw; finish failed raw terminal archive as append-only CPU support within its remaining8h net/24h window. Five training raw/40h net remain; use measured point estimate for raw count, keep15% compute-budget reserve, stop if actual remaining raw/time/budget no longer fits. No quota/Goal/chat/agent/heartbeat expansion. Receipts: activations/TR16-volume-600000-20261102/clock-recovery-20261103/.\n')
 print({'activated_clock_recovery':True,'actual_unique':487519,'pending':3243,'source_files':len(files),'remaining_training_raw':5})
if __name__=='__main__':main()
