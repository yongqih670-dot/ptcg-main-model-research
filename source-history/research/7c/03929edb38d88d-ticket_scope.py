"""Actual explicit new A-reuse/B4 authority; no old scope or spare measurement."""
import hashlib,json
from pathlib import Path
AUTHORITY_FILE='FORWARD_BENCHMARK_AUTHORITY.json'
def validate_authority(value, parent_sha256):
    required = {'schema': 2, 'status': 'AUTHORIZED_BY_DIRECT_USER', 'scope': 'framework-v13-reuse-A4-new-complete-B4-after-process-exit-repair', 'revision': 'v12_20261108_reviewed_B4_after_exit_repair', 'project_id': '00000000-0000-0000-0000-4000ec5b6d9f', 'qualified_cases': {'A': 'framework-v4-20261107T030632Z-f225d94804', 'B': 'framework-v4-20261107T035132Z-7c9182e2fc'}, 'original_whole_job_seconds': 7200, 'new_whole_job_seconds': 10200, 'runtime_seconds': 9960, 'startup_terminal_reserve_seconds': 240, 'allowed_indices': [0, 1, 2, 3], 'allowed_arm': 'B', 'exact_new_order': ['baseline', 'candidate', 'candidate', 'baseline'], 'scientific_credit': 0, 'local_hard_GiB': 240, 'server_hard_GiB': 256, 'warning_GiB': 200, 'physical_free_GiB': 20, 'RAM_admission_GiB': 11, 'RAM_runtime_reserve_GiB': 8, 'project_GPU_hours_max': 184, 'scoped_project_CPU_hours_max': 78, 'original_project_CPU_hours_max': 77, 'new_round_GPU_seconds_max': 40800, 'new_round_CPU_seconds_max': 11700, 'CPU_job_seconds_max': 1800, 'final_GPU_hours': 8, 'final_CPU_hours': 12, 'final_research_raw': 6, 'CPU_repair_acceptance_sha256': '5aa635403927c44fd53e60fe0000679d7c455db44604457a76421c8dd743c52c', 'old_failed_V8_protocol_sha256': 'a2145386391f31d4b6c05005558e4229d798c881311086a7c7bfee7b6ce8e1ae', 'no_replacement': True, 'all_old_results_and_fees_retained': True, 'no_scientific_training': True, 'original_V10_V11_V12_cumulative_CPU_seconds_max': 16200, 'old_failed_V10_protocol_sha256': 'ba5c15bb877f4b083cb94d94847745d55bc5cd64c999d37d4a31b346fbec4547', 'CPU_process_exit_acceptance_sha256': '5e75ec183e3a092bd8caa8f083a174bb3d1b82357aba9aa798dbada53ef4b018', 'approved_draft_sha256': '6cd84843589f190406dbf18f06f187244fa52290a4f68229baeeed524557babe'}
    if not isinstance(value, dict) or any((type(value.get(k)) is not type(v) or value.get(k) != v for k, v in required.items())):
        raise ValueError('Exact new B4 direct-user authority required')
    if not isinstance(value.get('direct_user_reply'), str) or not value['direct_user_reply'].strip():
        raise ValueError('Actual fresh-complete-round direct-user reply required')
    if value.get('parent_authority_sha256') != parent_sha256 or len(parent_sha256) != 64:
        raise ValueError('Original completion authority differs')
    if any((type(i) is not int for i in value['allowed_indices'])):
        raise ValueError('Integer indices required')
    return 10200
def bounds(policy_whole_seconds,root):
 root=Path(root)
 from shared_gpu_policy import require_authorization
 require_authorization(root)
 if int(policy_whole_seconds)!=7200 or root.name!='v12_20261108_reviewed_B4_after_exit_repair' or root.parent.name!='revisions':raise ValueError('New B4 exception cannot be transferred')
 data=(root/AUTHORITY_FILE).read_bytes();whole=validate_authority(json.loads(data),hashlib.sha256((root/'AUTHORITY.json').read_bytes()).hexdigest())
 return {'whole_seconds':whole,'runtime_seconds':9960,'authority':{'path':AUTHORITY_FILE,'sha256':hashlib.sha256(data).hexdigest(),'whole_seconds':whole,'runtime_seconds':9960,'allowed_indices':list(range(4))}}
