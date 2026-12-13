"""Seal a local proposal, without changing policy, runtime, or running jobs."""
import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PROJECT = ROOT.parents[4]
PARENT = ROOT.parent / 'v20_20261109_serial_authenticated_archive'
LATEST = ROOT.parents[1] / 'LATEST_FRAMEWORK_CONTINUATION.json'


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, value):
    with path.open('x', encoding='utf-8', newline='\n') as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2)
        handle.write('\n')


scope = read(ROOT / 'SCOPE.json')
for relative, digest in scope['bindings'].items():
    assert sha(PROJECT / relative) == digest, relative

budget = read(ROOT / 'reports/RECOMPUTED_B4_BUDGET.json')
protocol = read(ROOT / 'B4_PROTOCOL_DRAFT.json')
option = read(ROOT / 'REVIEWABLE_NEXT_ACTION.json')
evidence = read(ROOT / 'reports/EVIDENCE_REUSE_CHAIN.json')
verified = []


def check_refs(value):
    if isinstance(value, dict):
        if 'path' in value and 'sha256' in value:
            path = Path(value['path'])
            assert sha(path) == value['sha256'], str(path)
            verified.append(str(path))
        for item in value.values():
            check_refs(item)
    elif isinstance(value, list):
        for item in value:
            check_refs(item)


check_refs(evidence)
check_refs(protocol)
assert math.isclose(sum(row['seconds'] for row in budget['components_raw_seconds']), budget['raw_total_seconds'])
assert math.ceil(budget['raw_total_seconds'] * 1.3 / 60) * 60 == budget['new_round_CPU_seconds_rounded_up'] == 9480
assert protocol['CPU_round_seconds'] == 9480
assert protocol['GPU_all_four_seconds'] == 40800
assert protocol['order'] == ['baseline', 'candidate', 'candidate', 'baseline']
assert protocol['gates']['B_reduction_min'] == .15
assert protocol['failure_stop_no_automatic_fifth_case_or_new_round']
assert budget['ordinary_CPU_after_full_proposed_round_seconds'] >= 0
assert math.isclose(budget['project_CPU_proposed_hours'], 79 + 14 / 60)
for key, relative in {
    'budget_report_sha256': 'reports/RECOMPUTED_B4_BUDGET.json',
    'protocol_draft_sha256': 'B4_PROTOCOL_DRAFT.json',
    'integration_review_sha256': 'reports/INTEGRATION_DIFFERENCE_REVIEW.json',
    'evidence_chain_sha256': 'reports/EVIDENCE_REUSE_CHAIN.json',
}.items():
    assert option[key] == sha(ROOT / relative)

audit = {
    'status': 'LOCAL_PROPOSAL_INTEGRITY_PASS_NOT_RUNTIME_ACCEPTANCE',
    'small_source_and_receipt_hash_references_verified': len(verified),
    'budget_arithmetic_order_gates_and_option_bindings_verified': True,
    'old_policy_and_science_state_original_bytes_unchanged': True,
    'no_archive_model_or_GPU_revalidation': True,
    'controlled_CPU_jobs_definition': 'At most8 archive authenticated sessions, each is one CPU job<=1800s; logical requests inside those sessions are not new jobs. Case archive cumulative<=2100s and roundCPU<=9480s. Legacy40-operation ceiling does not authorize additional sessions or jobs.',
    'reviewed_plan_is_conditional_on_unperformed_integration_difference_checks': True,
}
save(ROOT / 'reports/PROPOSAL_INTEGRITY.json', audit)
parent_cost_path = PARENT / 'reports/FINAL_COST_LEDGER.json'
parent_cost = read(parent_cost_path)
own_path = ROOT / 'reports/CPU-local-review.json'
own = read(own_path)
assert own['seconds'] == 60
cost = {
    'status': 'SEALED_LOCAL_REVIEW_ONLY_NO_NEW_CONTROLLED_ACCEPTANCE',
    'parent_cost_sha256': sha(parent_cost_path),
    'this_revision_seconds': {'CPU': own['seconds'], 'GPU': 0},
    'components': [{'receipt': str(own_path), 'seconds': own['seconds'], 'sha256': sha(own_path)}],
    'cumulative_pending_hours': {'CPU': parent_cost['cumulative_pending_hours']['CPU'] + own['seconds'] / 3600, 'GPU': parent_cost['cumulative_pending_hours']['GPU']},
    'ordinary_remaining_seconds': {'CPU': parent_cost['ordinary_remaining_seconds']['CPU'] - own['seconds'], 'GPU': parent_cost['ordinary_remaining_seconds']['GPU']},
    'all_old_results_failures_attempts_and_fees_retained': True,
    'no_proposed_budget_increase_applied': True,
    'no_new_GPU_SSH_or_acceptance_job': True,
}
save(ROOT / 'reports/FINAL_COST_LEDGER.json', cost)
continuation = {
    'status': 'PLAN_COMPLETE_AWAITING_COMBINED_CONFIRMATION',
    'completed_UTC': datetime.now(timezone.utc).isoformat(),
    'revision': str(ROOT),
    'no_active_job_created_by_this_revision': True,
    'previous_completed_acceptance': str(PARENT / 'FINAL_ACCEPTANCE.json'),
    'previous_acceptance_sha256': sha(PARENT / 'FINAL_ACCEPTANCE.json'),
    'completed_acceptances_reused_unchanged': ['V13 fullB lifecycle', 'V15 full original archive', 'V18 actualGPU monitoring/native0', 'V20 full original archive and898-frame independent verification'],
    'proposed_action': str(ROOT / 'REVIEWABLE_NEXT_ACTION.json'),
    'proposed_action_sha256': sha(ROOT / 'REVIEWABLE_NEXT_ACTION.json'),
    'cost_file': str(ROOT / 'reports/FINAL_COST_LEDGER.json'),
    'cost_ledger_sha256': sha(ROOT / 'reports/FINAL_COST_LEDGER.json'),
    'cumulative_pending_hours': cost['cumulative_pending_hours'],
    'ordinary_remaining_seconds': cost['ordinary_remaining_seconds'],
    'B4_15pct_gate': 'UNMEASURED',
    'formal_enablement': False,
    'policy_science_state_and_paused_Goal_unchanged': True,
    'next': 'One combined exact confirmation required for proposed CPU79h14, new-roundCPU158min and unique fixedGPU4 B4 ABBA/scopedserver256GiB. Necessary CPU integration checks<=300s included and source freeze before GPU. No automatic acceptance/B4/replacement/science/activation.',
}
save(ROOT / 'reports/CURRENT_EXECUTION_CONTINUATION.json', continuation)
save(ROOT / 'FINAL_PLAN.json', continuation)
with (ROOT / 'reports/PREVIOUS_LATEST.json').open('xb') as handle:
    handle.write(LATEST.read_bytes())
LATEST.write_text(json.dumps(continuation, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'status': continuation['status'], 'references_verified': len(verified), 'ordinary_CPU_seconds': cost['ordinary_remaining_seconds']['CPU'], 'new_round_CPU_minutes': 158, 'proposed_global_CPU': '79h14m'}, ensure_ascii=False))
