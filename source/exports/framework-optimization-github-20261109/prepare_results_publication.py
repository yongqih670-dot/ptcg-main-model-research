"""Results-only public export. No internal implementation source is uploaded."""
from pathlib import Path
import json
import hashlib
import re

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = HERE / 'results-repository'
BASE = HERE / 'base'
PRIVATE = ROOT / 'research/framework_optimization/tr17_candidate_20261106'
PREFIX = 'research/framework_optimization/tr17_candidate_20261106'
V24 = 'v24_20261109_final_bounded_CPU_delivery'
records = []
origins = []

def sha(b):
    return hashlib.sha256(b).hexdigest()

def raw_json(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))

def get(rev, name):
    p = PRIVATE / 'revisions' / rev / name
    origins.append({'original_path': p.relative_to(ROOT).as_posix(),
                    'original_bytes': p.stat().st_size, 'original_sha256': sha(p.read_bytes())})
    return raw_json(p)

def write(rel, data):
    if not isinstance(data, str):
        data = json.dumps(data, ensure_ascii=False, indent=2) + '\n'
    b = data.encode('utf-8')
    p = OUT / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b)
    records.append({'path': rel, 'bytes': len(b), 'sha256': sha(b)})

latest = get(V24, 'RESULT.json')
terminal = get(V24, 'COST_AND_TERMINAL.json')
cost = get(V24, 'reports/FINAL_COST_LEDGER.json')
assert latest['formal_enablement'] is False
assert latest['B4_15pct_gate'] == 'UNMEASURED'
assert latest['formal_outcome'] == 'FAIL_NO_SECOND_ATTEMPT'
assert not (PRIVATE / 'revisions' / V24 / 'SOURCE_FREEZE.json').exists()

result = {k: latest[k] for k in [
    'status', 'conclusion', 'completed_UTC', 'formal_outcome', 'cause',
    'development_outcomes', 'actual_delivered_code', 'remaining_defects',
    'no_more_repairs_or_acceptance_this_task', 'new_GPU_SSH_science_B4',
    'old_failures_originals_and_fees_unchanged', 'formal_enablement',
    'B4_15pct_gate', 'no_active_job', 'no_automatic_successor_or_new_approval_request']}
result['requirements'] = [{k: r[k] for k in ['requirement', 'status']} for r in latest['requirements']]
result['publication_kind'] = 'results_only_projection_of_retained_original_receipts'
result['publication_is_execution_authorization'] = False
write(f'{PREFIX}/RESULT.json', result)

ledger_history = []
acceptance_history = []
revs = ['v13_20261108_full_B_lifecycle', 'v15_20261108_remaining_cpu_archive',
        'v18_20261109_log_archive_acceptance', 'v20_20261109_serial_authenticated_archive',
        'v22_20261109_authorized_B4', 'v23_20261109_local_repair_continuation']
keys = {
 'v13': ['status', 'completed_at', 'normal_full_GPU_lifecycle_pass', 'actual_GPU_seconds',
         'this_revision_hours', 'cumulative_pending_hours', 'old_A_four_and_all_old_results_fees_retained',
         'all_originals_retained_both_sides', 'performance_15pct_measured', 'formal_enablement', 'science_credit'],
 'v15': ['status', 'at', 'actual_max_archive_job_seconds', 'repair_CPU_hours_including_failed_scope',
         'no_active_job', 'B4_started', 'new_scientific_training', 'formal_enablement', 'all_old_results_and_fees_retained'],
 'v18': ['status', 'completed_UTC', 'GPU_native_exit', 'owned_GPU_cgroup_empty', 'GPU_attempts',
         'automatic_GPU_retries', 'automatic_archive_retries', 'overall_acceptance', 'formal_enablement',
         'B4_15pct_gate', 'this_revision_seconds', 'all_prior_results_and_fees_retained'],
 'v20': ['status', 'completed_UTC', 'SSH_authentication_attempts_used', 'authenticated_connections_used',
         'serial_business_requests', 'SSH_native_exit', 'foreground_helper_closed_normally',
         'complete_original_files', 'complete_original_raw_bytes', 'missing_files',
         'all_full_original_SHA_and_exact_initial_final_census_verified', 'independent_GPU_queries',
         'independent_coverage', 'stricter_coverage', 'maximum_original_sample_gap_seconds',
         'original_GPU_or_sampling_not_repeated', 'new_GPU_seconds', 'this_revision_seconds',
         'old_failures_results_attempts_and_all_fees_unchanged', 'formal_enablement', 'B4_15pct_gate'],
 'v22': ['status', 'completed_UTC', 'no_active_job', 'B4_15pct_gate', 'formal_enablement'],
 'v23': ['status', 'completed_UTC', 'original_two_V22_harness_defects_fixed', 'final_CPU_integration_checks',
         'final_CPU_integration_status', 'controlled_GPU_cases_started', 'accepted_B_cases',
         'remaining_three_not_started', 'historical_A_four_preserved', 'all_actual_failed_case_original_files',
         'all_actual_failed_case_original_bytes', 'all_full_SHA_exact_retained_bytes_and_initial_final_census_verified',
         'all_original_data_retained_local_and_server', 'archive_authenticated_sessions',
         'archive_logical_requests_including_close', 'CPU_original_archive_seconds', 'new_revision_seconds',
         'prior_V22_CPU_seconds_retained', 'same_approved_round_CPU_consumed_seconds',
         'same_approved_round_CPU_max_seconds', 'cumulative_pending_hours',
         'originals_seal_only_does_not_make_benchmark_valid', 'scientific_training_or_credit',
         'no_active_owned_job', 'all_V22_and_older_failures_attempts_and_fees_retained',
         'formal_enablement', 'B4_15pct_gate'],
}
for rev in revs:
    a = get(rev, 'FINAL_ACCEPTANCE.json')
    keep = keys[rev.split('_')[0]]
    acceptance_history.append({'revision': rev, 'retained_receipt_projection': {k: a[k] for k in keep if k in a}})
    c = get(rev, 'reports/FINAL_COST_LEDGER.json')
    keep_cost = ['status', 'parent_cost_sha256', 'parent_unchanged_hours', 'parent_cumulative_hours_unchanged',
                 'this_revision_seconds', 'this_revision_hours', 'cumulative_pending_hours',
                 'cumulative_unaggregated_prior_and_v13_hours', 'cumulative_unaggregated_prior_and_v15_hours',
                 'all_historical_failures_and_fees_retained_once', 'all_previous_results_failures_fees_retained_once',
                 'all_previous_results_failures_and_fees_retained_once', 'all_historical_fees_retained_once',
                 'old_GPU909_563seconds_not_recharged', 'old180second_and_all_prior_failed_fees_not_refunded',
                 'no_old_counter_attempt_or_budget_reset', 'no_old_result_fee_attempt_or_clock_reset']
    ledger_history.append({'revision': rev, 'retained_ledger_projection': {k: c[k] for k in keep_cost if k in c}})
ledger_history.append({'revision': V24, 'retained_ledger_projection': {
    k: cost[k] for k in ['status', 'parent_cost_sha256', 'this_revision_seconds', 'cumulative_pending_hours',
                        'same_approved9480_CPU_consumed_seconds', 'same_approved9480_CPU_remaining_seconds',
                        'old_counters_fees_attempts_not_reset', 'policy_cap_and_final_reserves_unchanged']}})

write(f'{PREFIX}/ACCEPTANCE_HISTORY.json', {
    'publication_kind': 'selected_results_only_projections',
    'latest_status': latest['status'], 'formal_enablement': False, 'B4_15pct_gate': 'UNMEASURED',
    'historical_pass_does_not_override_latest_failure': True, 'history': acceptance_history})
write(f'{PREFIX}/COST_HISTORY.json', {
    'unit': 'charged job time, not monetary fees',
    'selected_history_is_not_an_exhaustive_additive_ledger': True,
    'all_original_ledgers_failures_and_fees_retained_privately': True,
    'history': ledger_history})
summary = raw_json(HERE / 'repository' / PREFIX / 'COST_SUMMARY.json')
write(f'{PREFIX}/COST_SUMMARY.json', summary)
write(f'{PREFIX}/TERMINAL_SUMMARY.json', {k: terminal[k] for k in [
    'status', 'CPU_charged_seconds', 'formal_attempts', 'formal_seconds', 'development_batches',
    'delivery_start_UTC', 'delivery_end_UTC', 'delivery_elapsed_seconds', 'new_GPU_jobs',
    'new_SSH_connections', 'new_scientific_updates', 'new_B_or_replacement_cases',
    'owned_processes_remaining', 'job_lock_absent', 'old_v23_cost_sha256_unchanged',
    'old_9480_not_reset', 'policy_and_science_state_unchanged', 'no_successor_task']})
write(f'{PREFIX}/PROVENANCE.json', {
    'purpose': 'Original SHA-256 provenance for public numerical/result projections, not runnable source pins',
    'full_originals_remain_private_and_unchanged': True,
    'public_reports_are_projections_not_byte_identical_receipts': True,
    'originals': origins})

report = (HERE / 'repository' / PREFIX / 'README.md').read_text(encoding='utf-8')
report = report.replace('本目录只发布源码及工程结果', '本目录只发布优化结果及费用摘要')
report = report.replace('完整差异索引见 [SOURCE_DELTA.json](SOURCE_DELTA.json)，逐文件原始/公开副本哈希见 [SOURCE_MANIFEST.json](SOURCE_MANIFEST.json)。',
                        '完整源码与基线/候选差异继续保留在项目本地，未随这次结果同步公开。')
start = report.index('## 公开材料与复核')
report = report[:start] + '''## 公开材料与范围

- [最新正式结论及逐项状态](RESULT.json)、[历次验收结果选录](ACCEPTANCE_HISTORY.json)、[终态摘要](TERMINAL_SUMMARY.json)。
- [费用摘要](COST_SUMMARY.json)、[历史账本数值选录](COST_HISTORY.json)；均保留原始失败和计费口径。
- [原件来源哈希](PROVENANCE.json)、[本次公开文件哈希与范围](../../../manifests/framework-candidate-20261109-publication.json)。

这些公开 JSON 是保留原件的结果投影，移除了私有路径、账户、连接配置和运行身份；`PROVENANCE.json` 中的 SHA 指向本地留存原件，公开副本的 SHA 另列于发布清单。二者不应混用。

完整内部源码、训练数据、权重、optimizer/RNG、checkpoint、真实输入材料、原始日志和归档对象未上传 GitHub，继续保留原位置。历史原件已有本地与服务器副本；V24 是本地 CPU 交付，本次没有另行上传到服务器。本次仅同步结果，不改变科学控制器、生产入口、预算、已有结果或费用，也不启动任何后续作业。
'''
write(f'{PREFIX}/README.md', report)

notice = '''> **2026-11-09 新框架状态：尚未正式启用。** 最新隔离候选 v24 为 `NOT_READY`：开发检查已有通过项，唯一正式 CPU 验收失败；B 四案的 **15% 性能门槛尚未测得**。[优化结果、验收边界与时间费用](research/framework_optimization/tr17_candidate_20261106/README.md)。历史 v3 的 29.09% 不代表本候选已达标。本次仅公开结果摘要。

'''
root = (BASE / 'README.md').read_text(encoding='utf-8').replace('最新科学结果为TR16', '最新已公开科学结果为TR16').replace('训练已停止，不再续训。', 'TR16 训练已停止，不再续训。')
first, rest = root.split('\n', 1)
write('README.md', first + '\n\n' + notice + rest.lstrip('\n'))
write('research/framework_optimization/README.md',
      notice.replace('research/framework_optimization/tr17_candidate_20261106/README.md', 'tr17_candidate_20261106/README.md')
      + (BASE / 'research/framework_optimization/README.md').read_text(encoding='utf-8'))
scope = raw_json(BASE / 'manifests/publication-scope.json')
scope.update(updated_at='2026-11-09', latest_framework_report=f'{PREFIX}/README.md',
             framework_candidate_status=latest['status'], framework_candidate_formally_enabled=False,
             framework_candidate_B4_15pct_gate='UNMEASURED', framework_candidate_new_source_published=False,
             framework_candidate_publication_kind='results_only',
             framework_candidate_publication_manifest='manifests/framework-candidate-20261109-publication.json',
             framework_candidate_publication_is_execution_authorization=False)
write('manifests/publication-scope.json', scope)
write('manifests/framework-candidate-20261109-publication.json', {
    'schema': 1, 'publication_date': '2026-11-09', 'kind': 'results_only',
    'candidate_root': PREFIX, 'latest_revision': V24, 'status': latest['status'],
    'formal_enablement': False, 'B4_15pct_gate': 'UNMEASURED',
    'publication_is_execution_authorization': False,
    'new_internal_source_published': False, 'models_raw_logs_and_full_archives_published': False,
    'public_results_are_projections': True, 'original_results_and_costs_unchanged': True,
    'files': list(records)})
curated = {r['path']: r for r in raw_json(BASE / 'manifests/curated-files.json')}
for row in records:
    curated[row['path']] = row
write('manifests/curated-files.json', [curated[k] for k in sorted(curated)])

for rec in records:
    p = OUT / rec['path']
    assert p.suffix in ['.json', '.md']
    b = p.read_bytes()
    assert sha(b) == rec['sha256']
    text = b.decode('utf-8')
    for forbidden in ['192.0.2.1', 'project_user', 'project_user', 'D:/project', '/mnt/HDD',
                      '-----BEGIN \x50RIVATE KEY-----', 'github_pat_']:
        assert forbidden not in text, (rec['path'], 'private detail')
    if p.suffix == '.json':
        json.loads(text)
for origin in origins:
    assert sha((ROOT / origin['original_path']).read_bytes()) == origin['original_sha256']
assert abs(sum(summary[k]['CPU'] for k in ['v22_seconds', 'v23_seconds', 'v24_seconds'])
           - summary['same_approved_9480_CPU_seconds_consumed']) < 1e-6
assert abs(summary['same_approved_9480_CPU_seconds_consumed']
           + summary['same_approved_9480_CPU_seconds_remaining'] - 9480) < 1e-6
assert len({r['path'] for r in records}) == len(records)
plan = []
for row in records:
    b = (OUT / row['path']).read_bytes()
    plan.append({'path': row['path'], 'mode': '100644', 'type': 'blob', 'bytes': len(b),
                 'sha': hashlib.sha1(b'blob ' + str(len(b)).encode() + b'\0' + b).hexdigest()})
(HERE / 'RESULTS_UPLOAD_PLAN.json').write_text(json.dumps(plan), encoding='utf-8')
(HERE / 'RESULTS_CHECKS.json').write_text(json.dumps({
    'status': 'PASS', 'files': len(records), 'new_internal_source_files': 0,
    'originals_rechecked': len(origins), 'cost_arithmetic': 'PASS',
    'private_endpoint_and_credentials_check': 'PASS', 'no_experiments_run': True,
    'formal_enablement': False, 'B4_15pct_gate': 'UNMEASURED'}, indent=2), encoding='utf-8')
print((HERE / 'RESULTS_CHECKS.json').read_text(encoding='utf-8'))
