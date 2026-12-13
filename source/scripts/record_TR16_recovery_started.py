"""Seal observed TR16 recovery/sampling evidence without editing live state."""
from pathlib import Path
import hashlib
import json
import sys

import psutil

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ptcg_lab.io import atomic_json, read_json, sha256, utcnow

BASE = ROOT / 'research/autonomy/activations/TR16-volume-600000-20261102'
DIRECTORY = BASE / 'confirmed-revision-20261103/dependency-repair'
RUN_ID = '20261103T060326Z_tr16-s005_36d454'

def ref(path):
    return {'path': path.relative_to(ROOT).as_posix(), 'sha256': sha256(path)}

evidence_path = sorted(DIRECTORY.glob('LIVE_EVIDENCE_*.json'))[-1]
evidence = read_json(evidence_path)
assert evidence['run_id'] == RUN_ID
files = evidence['files']
gpu = files['latest-exact-GPU-restore.json']['value']
inherited = files['complete-inherited-state-restore.json']['value']
progress = files['progress.json']['value']
inflight = files['inflight.json']['value']
assert gpu['model_optimizer_all_RNG_exact'] and inherited['all_rng_and_CPU_sampler_exact']
assert inherited['no_parent_state_restart'] and inherited['pending_decisions'] == 6430
assert (gpu['version'], gpu['actual_unique'], inherited['next_series_id']) == (68, 520633, 3087)
assert gpu['source_run_id'] == inherited['source_run_id'] == '20261102T234335Z_tr16-s002_45497b'
assert progress['stage'] == 'collecting' and progress['next_series_id'] > 3087
assert inflight['series_id'] >= 3087 and inflight['assignment']['selfplay']
assert inflight['assignment']['opponent_policy_version'] == 68
assert len(files['recovery-v2.json']['value']['points']) >= 2
assert all(files.get(f'series/{i:06d}.json') for i in (3087, 3088))
assert evidence['service']['ActiveState'] == 'active' and evidence['service']['SubState'] == 'running'
assert files['failure.json'] is None

launch = read_json(DIRECTORY / 'FINITE_EXECUTOR_LAUNCHED.json')
controller = psutil.Process(launch['process']['pid'])
assert controller.is_running() and abs(controller.create_time()-launch['process']['created']) < 1
assert 'TR16_after_dependency_entry.py' in ' '.join(controller.cmdline())
manifest = read_json(BASE / 'executor-source-manifest.json')
assert all(sha256(ROOT / name) == digest for name, digest in manifest['files'].items())
state = read_json(ROOT / 'research/autonomy/state.json')
assert state['active_run_id'] == RUN_ID and state['active_job']['run_id'] == RUN_ID
phase = state['forward_phases']['TR16']
policy = read_json(ROOT / 'research/autonomy/policy.json')
assert phase['raw_limits'] == {'training_run_ids': 11, 'evaluation_run_ids': 3, 'engineering_run_ids': 5}
assert tuple(policy['budget'][key] for key in ('gpu_job_wall_hours_max', 'cpu_job_wall_hours_max',
 'executed_research_experiments_max')) == (139, 60, 75)
lease = read_json(ROOT / 'runs' / RUN_ID / 'remote-job.json')
assert lease['identity'] == evidence['identity']
receipt_path = DIRECTORY / 'GPU_RECOVERY_AND_SAMPLING_STARTED.json'
assert not receipt_path.exists()
atomic_json(receipt_path, {
 'at': utcnow(), 'complete': True, 'run_id': RUN_ID, 'GPU_index': 7,
 'identity': evidence['identity'], 'original_metadata_full_hash_evidence': ref(evidence_path),
 'controller': launch['process'], 'controller_identity_and_frozen_sources_verified': True,
 'direct_user_reply_verbatim': '允许补这1个训练raw并继续',
 'direct_user_reply_source': 'Primary chat call_76ed13368cde432ab887d6e960f3711c/0',
 'approved_training_raw_max': 11, 'approved_project_research_raw_max': 75,
 'project_GPU_CPU_budget_unchanged': [139, 60], 'stage_GPU_CPU_budget_unchanged': [70, 13],
 'CPU_full_prepare_and_22_regressions': ref(DIRECTORY / 'DIFFERENCES_ACCEPTED.json'),
 'latest_GPU_model_optimizer_all_RNG_exact': True,
 'pending_cursor_all_RNG_CPU_sampler_exact': True, 'inherited_pending': 6430,
 'new_sampling_observed': True, 'first_new_series': 3087,
 'latest_observed_series': inflight['series_id'], 'latest_progress': progress,
 'actual_unique_at_recovery': 520633, 'actual_unique_is_not_pending_sample_count': True,
 'fixed_endpoint': 1007152, 'then_frozen_endpoint_evaluation': True,
 'two_current_recovery_points': [x['generation'] for x in files['recovery-v2.json']['value']['points']],
 'net_execution_seconds_max_per_training_raw': 28800,
 'safety_window_seconds': 86400, 'verified_shared_wait_only_exempt': True,
 'all_failures_and_fees_preserved': True, 'no_new_Goal_chat_agent_heartbeat': True,
 'no_root_state_write_while_runner_active': True,
})
continuation_path = ROOT / 'research/autonomy/latest-continuation.json'
continuation = read_json(continuation_path)
continuation.update(at=utcnow(), current_phase='TR16_segment005_scientific_sampling_resumed',
 active_run_id=RUN_ID, active_job_identity=state['active_job'], remote_job=lease, TR16=phase,
 active_cost_not_finalized=True, TR16_live_recovery=ref(receipt_path),
 latest_live_training_progress=progress, observed_active_stage=progress['stage'],
 next_action='Finite sole controller continues complete-state segments005..011 within unchanged compute/storage/sharing limits; stop at fixed1007152 and execute frozen endpoint evaluation. No further raw supplement or restart is authorized.')
atomic_json(continuation_path, continuation)
print(json.dumps({'receipt': ref(receipt_path), 'continuation_updated': True,
 'actual_unique': progress['unique_PPO_trained_decisions'], 'pending': progress['pending_decisions'],
 'next_series_id': progress['next_series_id'], 'root_state_untouched': True}, ensure_ascii=False))
