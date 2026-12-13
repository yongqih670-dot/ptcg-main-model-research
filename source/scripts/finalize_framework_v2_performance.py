"""Close the frozen four-case CPU engineering comparison after actual collection."""
from pathlib import Path
import copy,statistics,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
OUT=ROOT/'research/autonomy/engineering/framework-v2-server-20261029'
def ref(p):return dict(path=p.relative_to(ROOT).as_posix(),sha256=sha256(p))
state=read_json(ROOT/'research/autonomy/state.json')
registry=state['engineering_scopes']['framework_efficiency_v2']
assert state['active_job'] is None and state['active_run_id'] is None and state['status']=='stopped_by_user'
assert state['forward_phases']['TR12']['no_further_training']
stop_authority=state['forward_phases']['TR12']['training_stop_authority']
assert sha256(ROOT/stop_authority['path'])==stop_authority['sha256']
protocol=read_json(OUT/'PERFORMANCE_PROTOCOL.json');order=[f'{c}-{r}' for c,r in protocol['rotation']]
assert registry['completed_performance_cases']==order
before=read_json(OUT/'before-activation/research/autonomy/state.json')
for key in ('actual_project_unique_PPO_trained_decisions','actual_project_PPO_updates','champion','best_agent','best_model','best_version'):
    if key in before:assert state[key]==before[key],key
assert state['budget_used']['gpu_job_wall_hours']==before['budget_used']['gpu_job_wall_hours']
assert state['budget_used']['executed_research_experiments']==before['budget_used']['executed_research_experiments']
for key in ('TR12_result','TR12_final_summary'):
    assert state[key]==before[key] and sha256(ROOT/state[key]['path'])==state[key]['sha256']
rows=[read_json(OUT/'accepted-cases'/(case+'.json')) for case in order]
assert all(r['scientific_decision_credit']==0 and r['actual_exit_code']==0 and r['two_cold_points_exact'] for r in rows)
assert len({r['final_model_optimizer_digest'] for r in rows})==len({r['final_RNG_digest'] for r in rows})==1
cpu_archive=read_json(OUT/'CPU-full-archive-accepted.json');assert cpu_archive['complete']
candidate_manifest=read_json(OUT/'PERFORMANCE_CANDIDATE_MANIFEST.json')
for name,digest in {**candidate_manifest['integration_targets'],**candidate_manifest['source_files']}.items():
    assert sha256(ROOT/name)==digest, name
fixture=read_json(OUT/'performance-fixture.json')
fixed_parent=next(r for r in fixture['references'] if r['key']=='parent')
def timing(prefix,key):
    values=[r[key] for r in rows if r['case'].startswith(prefix)]
    assert len(values)==2 and all(v>0 for v in values)
    return dict(values_seconds=values,median_seconds=statistics.median(values),range_seconds=[min(values),max(values)])
old=timing('baseline4','same_input_ready_worker_plus_cold_seconds')
new=timing('candidate4','same_input_ready_worker_plus_cold_seconds')
old_job=timing('baseline4','actual_CPU_job_seconds');new_job=timing('candidate4','actual_CPU_job_seconds')
common_phases=set.intersection(*(set(r['phases_seconds']) for r in rows))
phase_medians={name:{kind:statistics.median(r['phases_seconds'][name] for r in rows if r['case'].startswith(kind))
    for kind in ('baseline4','candidate4')} for name in sorted(common_phases)}
old_gap=max(r['maximum_reliable_commit_gap_seconds'] for r in rows if r['case'].startswith('baseline4'))
new_gap=max(r['maximum_reliable_commit_gap_seconds'] for r in rows if r['case'].startswith('candidate4'))
attempts=[]
for run_id in registry['run_ids']:
    run=ROOT/'runs'/run_id
    for a in read_json(run/'attempts.json'):
        assert a['status'] in ('completed','failed')
        attempts.append(dict(run_id=run_id,attempt=a['attempt'],status=a['status'],exit_code=a['exit_code'],
            CPU_job_seconds=a['seconds'],evidence=ref(run/'attempts.json')))
failed=[a for a in attempts if a['status']=='failed']
report=dict(at=utcnow(),status='completed_CPU_fixed_replay_engineering_not_scientific_training',
    overall_acceptance='Restoration parity and frozen performance measurement complete; 600-second cadence is not certified and formal training remains disabled.',
    integration_and_bound_source_hashes_unchanged_at_close=True,candidate_manifest=ref(OUT/'PERFORMANCE_CANDIDATE_MANIFEST.json'),
    protocol=ref(OUT/'PERFORMANCE_PROTOCOL.json'),case_rotation=order,
    complete_BO3_per_case=48,unique_first_epoch_replayed_decisions_per_case=8203,
    fixed_replay_parent_model_version=11,fixed_replay_parent_reference=copy.deepcopy(fixed_parent),
    current_scientific_TR12_endpoint_version15_unchanged=True,
    TR12_stop_authority_verified_unchanged=copy.deepcopy(stop_authority),
    all_scientific_decision_credit=0,CPU_cores=3,memory_GiB=32,read_write_MiB_per_second=4,
    input_source_job='20261029T151718Z_framework-v2-network-baseline4-0-repair1_e7d29e',
    all_four_cases_reuse_same_previously_verified_input_capsule=True,
    unchanged_archive_policy='Same frozen complete original archive pool before every service start; receiver verifies full original and compressed hashes and creates each lease ACK. Updated model outputs are never prepopulated.',
    primary_metric='Same-input-ready actual server worker plus independent two-point cold restore, including preparation, PPO, checkpoint, full hash, capacity and network archive/ACK.',
    baseline=old,candidate=new,speed_ratio=old['median_seconds']/new['median_seconds'],
    time_reduction_fraction=1-new['median_seconds']/old['median_seconds'],
    controller_inclusive_baseline=old_job,controller_inclusive_candidate=new_job,
    controller_inclusive_speed_ratio=old_job['median_seconds']/new_job['median_seconds'],
    phase_wall_medians_seconds=phase_medians,
    phase_and_background_transport_totals_cannot_be_added=True,
    newly_received_output_raw_bytes={kind:[r['newly_downloaded_original_raw_bytes'] for r in rows if r['case'].startswith(kind)] for kind in ('baseline4','candidate4')},
    observed_controlled_stream_read_bytes={kind:[r['immutable_object_and_capacity_counters']['controlled_read_bytes'] for r in rows if r['case'].startswith(kind)] for kind in ('baseline4','candidate4')},
    two_repeats_are_descriptive_not_a_statistical_speed_confidence_interval=True,
    all_final_model_optimizer_and_all_RNG_digests_identical=True,
    max_logp_abs=max(r['logp_max_abs'] for r in rows),max_value_abs=max(r['value_max_abs'] for r in rows),
    maximum_observed_reliable_commit_gap_seconds=max(r['maximum_reliable_commit_gap_seconds'] for r in rows),
    all_measured_commit_gaps_at_most600=all(r['measured_gap_at_most600'] for r in rows),
    baseline_all_measured_commit_gaps_at_most600=all(r['measured_gap_at_most600'] for r in rows if r['case'].startswith('baseline4')),
    candidate_all_measured_commit_gaps_at_most600=all(r['measured_gap_at_most600'] for r in rows if r['case'].startswith('candidate4')),
    maximum_baseline_reliable_commit_gap_seconds=old_gap,maximum_candidate_reliable_commit_gap_seconds=new_gap,
    CPU_full_zero_update_gate=ref(OUT/'CPU-acceptance.json'),CPU_full_archive_acceptance=ref(OUT/'CPU-full-archive-accepted.json'),
    CPU_full_gate_pending_decisions=104,CPU_full_gate_league_snapshots=12,CPU_full_gate_original_references=16,
    two_complete_fresh_process_points_per_case=True,originals_deleted=0,
    cases=[dict(case=r['case'],record=ref(OUT/'accepted-cases'/(r['case']+'.json')),
        same_input_ready_worker_plus_cold_seconds=r['same_input_ready_worker_plus_cold_seconds'],
        actual_CPU_job_seconds=r['actual_CPU_job_seconds'],phases_seconds=r['phases_seconds'],
        overlapping_component_times_cannot_be_summed=True,
        durable_unique_case_archive_ACKs=r['durable_unique_case_archive_ACKs'],
        reused_unchanged_case_archive_ACKs=r['reused_unchanged_case_archive_ACKs'],
        newly_downloaded_unique_output_ACKs=r['newly_downloaded_unique_output_ACKs'],
        newly_downloaded_original_raw_bytes=r['newly_downloaded_original_raw_bytes']) for r in rows],
    attempts=attempts,total_recorded_engineering_CPU_job_seconds=sum(a['CPU_job_seconds'] for a in attempts),
    failed_attempts=len(failed),failed_CPU_job_seconds=sum(a['CPU_job_seconds'] for a in failed),
    failed_preparation_and_shared_prior_archive_costs_retained_separately=True,
    one_time_425378326_raw_input_bytes_materialization_and_22_CPU_archive_objects_remain_in_failed_preparation_attempt=True,
    budget_before=copy.deepcopy(before['budget_used']),budget_after=copy.deepcopy(state['budget_used']),
    old_tickets_deadlines_failures_or_costs_rewritten=False,
    TR12_resume=False,LM02_resume=False,new_scientific_training=False,formal_training_route_enabled=False,
    GPU_AMP_native_environment_stepping_accepted=False,
    limitations=['CPU fixed complete-series replay only; no native environment stepping or GPU/AMP speed claim.',
        'Shared server and two repeats per arm: descriptive timings and ranges, not a general speed confidence interval or production forecast.',
        'Module-scoped object/fsync/capacity counters differ by code path: baseline zeros in the unused v2 Objects instance do not mean that the legacy writer performed no I/O or fsync.',
        'Controlled read counts are observed paced streams, not complete kernel/host I/O. Raw byte coverage and stored gzip sizes are not ZLIB/SSH wire bytes.',
        'PPO phase wall includes cooperative archive pump overhead; identical mathematics does not imply a faster compute kernel.',
        'Checkpoint-gap observations apply to this fixture; formal training cadence and end-to-end driver remain unaccepted.',
        'Original recovery sources and all new engineering work copies are retained; no data deletion or GitHub full-data upload.',
        'New archive cold restoration was not redundantly repeated locally; exact received bytes reuse the server independent cold-process evidence.',
        'No model promotion, scientific strength conclusion, Kaggle submission, new Goal, chat, agent or automation.'])
target=OUT/'FINAL_ENGINEERING_REPORT.json';assert not target.exists()
atomic_json(target,report)
note=f'''\n\nFramework v2 服务器CPU工程对照已按冻结顺序完成四例，两个重复的 worker+独立冷恢复中位数：旧框架 {old['median_seconds']:.3f} 秒，新框架 {new['median_seconds']:.3f} 秒，描述性速度比 {report['speed_ratio']:.3f}。模型、优化器及全部RNG摘要一致，完整原字节接收与ACK、每例两个冷恢复点均已通过。最长可靠提交间隔：旧框架 {old_gap:.3f} 秒，新框架 {new_gap:.3f} 秒；600秒门槛尚未获得认证。全部失败和一次性准备费用保留；具体时长、归档复用和适用限制见 `engineering/framework-v2-server-20261029/FINAL_ENGINEERING_REPORT.json`。独立工程登记已关闭；正式训练驱动、GPU/AMP/native链路仍未验收。TR12和LM02不续训，科学结果不变，完整数据仍仅保留本地与服务器。\n'''
goal=ROOT/'research/autonomy/CURRENT_GOAL.md';goal.write_bytes(goal.read_bytes()+note.encode('utf-8'))
agents=ROOT/'AGENTS.md';old_heading='# 当前执行入口（2026-10-29 Framework v2 独立工程验收）'
text=agents.read_text(encoding='utf-8');assert text.count(old_heading)==1
text=text.replace(old_heading,'# 当前执行入口（2026-10-30 Framework v2 CPU 工程测量结束）',1)
text+='\n\n本轮已冻结的四例CPU工程测量已经结束，结果见 `research/autonomy/engineering/framework-v2-server-20261029/FINAL_ENGINEERING_REPORT.json`。正式训练驱动、GPU/AMP/native链路仍未验收，工程活动登记已关闭。TR12与LM02不续训，完整数据保留本地与服务器。当前真实状态以state/latest-continuation和完成收据为准；不因读取本文件自动启动任何任务。\n'
agents.write_bytes(text.encode('utf-8'))
completion=OUT/'completion-receipt.json'
atomic_json(completion,dict(at=utcnow(),status='independent_CPU_engineering_complete',report=ref(target),
    goal=ref(goal),AGENTS=ref(agents),previous_active_receipt=dict(path=registry['receipt_path'],sha256=registry['receipt_sha256']),
    TR12_resume=False,LM02_resume=False,formal_training_route_enabled=False,platform_Goal_still_paused_incomplete=True))
registry.update(active=False,completed=True,new_object_archive_pending=False,completion=ref(completion),final_report=ref(target),
    CPU_full_archive_acceptance=ref(OUT/'CPU-full-archive-accepted.json'))
state.update(updated_at=utcnow(),current_goal_document=ref(goal),current_goal_revision_receipt=ref(completion),
    next_action='No active research or engineering job; preserve final public TR12 results and all local/server recovery data. No continuation without a new human instruction.')
atomic_json(ROOT/'research/autonomy/state.json',state)
latest=read_json(ROOT/'research/autonomy/latest-continuation.json')
latest.update(at=utcnow(),active_run_id=None,budget_snapshot=copy.deepcopy(state['budget_used']),next_action=state['next_action'])
latest['independent_framework_v2_engineering'].update(status='completed',final_report=ref(target),completion=ref(completion),
    formal_training_route_enabled=False,TR12_resume=False,LM02_resume=False,new_object_archive_pending=False,
    CPU_full_archive_acceptance=ref(OUT/'CPU-full-archive-accepted.json'))
atomic_json(ROOT/'research/autonomy/latest-continuation.json',latest)
atomic_json(ROOT/'research/autonomy/current-goal-revision.json',dict(at=utcnow(),revision='framework-v2-CPU-engineering-completed-20261030',
    current_goal=ref(goal),receipt=ref(completion),goal_id=state['goal_id'],observed_platform_status='paused',
    platform_status_mutated=False,new_goal_or_controller_created=False,to_thread_id=state['controller_thread_id'],
    policy_current_sha256=sha256(ROOT/'research/autonomy/policy.json')))
print({k:report[k] for k in ('status','speed_ratio','time_reduction_fraction','all_measured_commit_gaps_at_most600','failed_attempts','failed_CPU_job_seconds','total_recorded_engineering_CPU_job_seconds')})
