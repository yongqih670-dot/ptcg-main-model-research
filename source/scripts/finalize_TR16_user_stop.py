"""Seal factual failure analysis and the user's accepted early endpoint."""
from pathlib import Path
import base64,copy,datetime,json,shutil,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
BASE=ROOT/'research/autonomy/activations/TR16-volume-600000-20261102'
DEST=BASE/'cadence-recovery-20261104'
def ref(path):return {'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path)}
s=read_json(ROOT/'research/autonomy/state.json');p=s['forward_phases']['TR16']
assert s['status']=='stopped_by_user' and not s.get('active_run_id') and not s.get('active_job')
assert p['no_further_experiments'] and p['endpoint_evaluation_cancelled_by_user']
before_budget=copy.deepcopy(s['budget_used']);before_caps=read_json(ROOT/'research/autonomy/policy.json')['budget']
original=read_json(DEST/'ORIGINAL_FAILURE_EVIDENCE.json')
timeline=read_json(DEST/'ORIGINAL_TIMELINE_EVIDENCE.json')
terminal=read_json(DEST/'FINAL_SERVER_PRESENCE_AND_TERMINAL.json')
assert terminal['failed_new_science_absent']=={'progress_missing':True,'inflight_missing':True,'new_series_summaries':0}
events=[json.loads(x) for x in base64.b64decode(original['files']['framework-v2-cadence.jsonl']['base64']).decode().splitlines()]
assert len(events)==2 and events[1]['within_maximum_gap'] is False
gap=events[1]['reliable_commit_gap_seconds'];assert 907<gap<908
parent=p['latest_full_state_source'];audit=read_json(ROOT/p['latest_full_state_audit']['path'])
assert audit['actual_unique']==839120 and audit['new_unique']==431968 and audit['new_PPO_updates']==53
assert sha256(ROOT/p['latest_full_state_audit']['path'])==p['latest_full_state_audit']['sha256']
phase=base64.b64decode(timeline['files']['phase-timing-train.json']['base64'])
cost_path=DEST/'INVESTIGATION_AND_CLOSURE_CPU_ACCOUNTING.json';assert not cost_path.exists()
# Conservative envelope: includes five minutes before the first new helper;
# no idle/shared-wait credit is claimed, and original run charges stay intact.
began=Path(ROOT/'scripts/inspect_TR16_cadence_failure.py').stat().st_birthtime-300
ended=time.time()+2;seconds=ended-began;assert 0<seconds<=1800
cost={'at':utcnow(),'CPU_job_seconds_conservative':seconds,'posted_once':True,
 'method':'Full wall envelope from first investigation helper creation minus300 seconds to finalization plus2 seconds; conservative upper bound, not measured CPU utilization',
 'begin_UTC':datetime.datetime.fromtimestamp(began,datetime.timezone.utc).isoformat(),
 'end_UTC':datetime.datetime.fromtimestamp(ended,datetime.timezone.utc).isoformat(),
 'includes':'Read-only original failure/timeline/server probes, local analysis, user-stop bookkeeping and final evidence sealing',
 'new_engineering_raw':False,'new_training_or_evaluation':False,'shared_wait_credit_seconds':0,
 'original_failed_attempt_and_GPU_charge_unchanged':True}
atomic_json(cost_path,cost)
s['budget_used']['cpu_job_wall_hours']+=seconds/3600
assert s['budget_used']['cpu_job_wall_hours']<before_caps['cpu_job_wall_hours_max']-before_caps['cpu_job_wall_hours_reserved_final']
assert s['budget_used']['cpu_job_wall_hours']-p['baseline_budget_used']['cpu_job_wall_hours']<p['CPU_hours_max']
p['user_stop_investigation_CPU_accounting']=ref(cost_path)
volume_path=ROOT/'research/autonomy/CURRENT_VOLUME.json'
backup=DEST/'CURRENT_VOLUME.before-final-closure.json';assert not backup.exists();shutil.copyfile(volume_path,backup)
volume=read_json(volume_path);counts_before=(volume['actual_unique_training_decisions'],volume['total_committed_PPO_updates'])
volume.update(at=utcnow(),TR16_user_final_endpoint={'authority':p['training_stop_authority'],
 'lineage_actual_unique':839120,'TR16_new_unique':431968,'TR16_new_PPO_updates':53,'pending_unoptimized':4174,
 'original_target_incomplete':True,'no_further_training_or_evaluation':True})
atomic_json(volume_path,volume)
assert counts_before==(volume['actual_unique_training_decisions'],volume['total_committed_PPO_updates'])
report_path=ROOT/'research/autonomy/TR16-final-summary.json';assert not report_path.exists()
report={'at':utcnow(),'status':'stopped_by_direct_user_instruction','closure_complete':True,
 'stop_authority':p['training_stop_authority'],'final_source_run_id':parent,
 'final_version':107,'lineage_effective_unique':839120,'TR16_additional_effective_unique':431968,
 'TR16_new_complete_PPO_updates':53,'original_additional_target':600000,
 'original_absolute_target':1007152,'original_volume_target_complete':False,
 'original_target_remaining_unique':168032,'completed_fraction_of_original_TR16_increment':431968/600000,
 'pending_unoptimized_retained':4174,'next_series_id_if_future_separately_authorized':4898,
 'failed_raw008_new_BO3':0,'failed_raw008_new_scientific_updates':0,
 'further_training_engineering_experiments_and_endpoint_evaluation_cancelled':True,
 'new_endpoint_strength_evaluation':'not performed; cancelled by user; no improvement/promotion claim',
 'endpoint_selection':'Last fully accepted raw007 complete state; no win-rate selection and no adoption of failed raw008 points',
 'accepted_complete_recovery':p['latest_full_state_audit'],'accepted_complete_archive_catalog':p['latest_archive_catalog'],
 'parent_latest_model':audit['latest_point']['model'],'parent_latest_tail':audit['latest_point']['tail'],
 'parent_index_sha256':audit['source_v2_index_sha256'],'two_retained_generations':terminal['parent_generations'],
 'current_parent_reference_presence_checks':terminal['parent_reference_presence_checks'],
 'full_unchanged_original_hash_evidence_reused':True,'all_original_data_remain_local_and_server':True,
 'failed_raw008':{'run_id':original['run_id'],'identity':original['identity'],
  'attempt':ref(ROOT/'runs'/original['run_id']/'attempts.json'),
  'GPU_seconds_original_preserved':read_json(ROOT/'runs'/original['run_id']/'attempts.json')[0]['counted_execution_seconds'],
  'terminal':ref(ROOT/'runs'/original['run_id']/'remote-terminal.json')},
 'failure_analysis':{
  'classification':'Startup archive-queue work was not bounded by the reliable-checkpoint scheduler',
  'cause_Chinese':'首次可靠提交之后，同步归档入队对恢复对象逐文件完整哈希并写入元数据，整批工作没有中间checkpoint安全点。下一次进入safe_point时已超过800秒，补做的提交被可靠间隔校验拒绝。',
  'first_reliable_commit_UTC':events[0]['at'],'second_reliable_commit_UTC':events[1]['at'],
  'measured_commit_to_commit_seconds':gap,'unchanged_authorized_maximum_seconds':800,
  'first_core_commit_seconds':events[0]['commit_seconds'],'second_core_commit_seconds':events[1]['commit_seconds'],
  'archive_queue_rows_observed':len(timeline['outbox']),
  'archive_queue_bytes_observed':sum(x['bytes'] for x in timeline['outbox']),
  'last_queue_metadata_UTC':datetime.datetime.fromtimestamp(timeline['outbox'][-1]['mtime_ns']/1e9,datetime.timezone.utc).isoformat(),
  'source_chain':['tr16_train.save: backend.save completes reliable commit, then outbox.queue_recovery',
   'archive_outbox.queue_recovery: synchronous loop over full recovery object list',
   'archive_outbox.queue: complete SHA256 before new immutable outbox row; no cadence safe point in loop',
   'tr16_train.safe_point after initialization: next save detects already-exceeded reliable gap'],
  'CPU_share_observation':'Dynamic 4/2/1-core allocation and host load are preserved context; independent contribution to the delay was not isolated',
  'clock_health_max_publication_seconds':1.0490760360844433,
  'net_execution_remaining_seconds_at_failure':24518.825295314775,
  'not_the_trigger':['GPU/model/optimizer/RNG recovery mismatch','30-second clock-health expiry','8-hour net budget exhaustion','SSH response truncation'],
  'phase_timing_preserved':json.loads(phase),'production_patch_or_new_experiment_after_user_stop':False,
  'historical_800_second_violation_retained':True},
 'original_failure_evidence':ref(DEST/'ORIGINAL_FAILURE_EVIDENCE.json'),
 'original_timeline_evidence':ref(DEST/'ORIGINAL_TIMELINE_EVIDENCE.json'),
 'final_read_only_server_verification':ref(DEST/'FINAL_SERVER_PRESENCE_AND_TERMINAL.json'),
 'investigation_CPU_accounting':ref(cost_path),
 'budget_after_closure':s['budget_used'],
 'TR16_charged_GPU_hours':s['budget_used']['gpu_job_wall_hours']-p['baseline_budget_used']['gpu_job_wall_hours'],
 'TR16_charged_CPU_hours':s['budget_used']['cpu_job_wall_hours']-p['baseline_budget_used']['cpu_job_wall_hours'],
 'raw_counts_retained':{k:len(p[k]) for k in ('training_run_ids','evaluation_run_ids','engineering_run_ids')},
 'all_old_caps_final_reserves_and_champion_unchanged':True,
 'original_Goal_not_resumed_or_completed':True,'no_Goal_chat_agent_heartbeat_created':True}
atomic_json(report_path,report)
p.update(closure_complete=True,closed_at=utcnow(),final_summary=ref(report_path),
 failure_diagnosis_complete=True,next_segment_admission='cancelled_by_user_no_pending_experiment')
s.update(updated_at=utcnow(),current_phase='TR16_USER_STOP_DIAGNOSIS_COMPLETE',
 next_action='TR16 closed by user at fully accepted v107/839120. No pending training, engineering experiment or evaluation; preserve all local/server data and original fees.')
atomic_json(ROOT/'research/autonomy/state.json',s)
cpath=ROOT/'research/autonomy/latest-continuation.json';c=read_json(cpath)
c.update(at=utcnow(),current_phase=s['current_phase'],active_run_id=None,active_job_identity=None,
 active_exec_session_id=None,active_cost_not_finalized=False,TR16=p,TR16_final_summary=ref(report_path),
 budget_snapshot=s['budget_used'],scale_ledger=ref(volume_path),observed_active_stage='stopped_by_user',next_action=s['next_action'])
atomic_json(cpath,c)
atomic_json(BASE/'executor-progress.json',{'at':utcnow(),'stage':'stopped_by_user','controller_running':False,
 'active_run_id':None,'stop_authority':p['training_stop_authority'],'final_summary':ref(report_path),
 'final_source_run_id':parent,'actual_unique':839120,'no_pending_experiment':True})
atomic_json(DEST/'FINALIZATION_RECEIPT.json',{'at':utcnow(),'complete':True,'final_summary':ref(report_path),
 'original_budget_before_read_only_support':before_budget,'CPU_accounting':ref(cost_path),
 'original_GPU_and_research_raw_charges_unchanged':all(s['budget_used'][k]==before_budget[k] for k in ('gpu_job_wall_hours','executed_research_experiments')),
 'volume_ledger_counts_unchanged':counts_before,'all_numeric_policy_caps_unchanged':read_json(ROOT/'research/autonomy/policy.json')['budget']==before_caps})
print(json.dumps({'complete':True,'report':ref(report_path),'endpoint':839120,'TR16_new_unique':431968,
 'failed_gap_seconds':gap,'CPU_seconds_conservative_charged':seconds,'no_pending_experiment':True},ensure_ascii=False))
