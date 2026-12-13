"""Seal observed v117 recovery and actual new sampling; never edit a live ledger."""
import json, sys
from pathlib import Path
import psutil

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from ptcg_lab.io import atomic_json, read_json, sha256, utcnow

base = root / 'research/autonomy/activations/TR17-full-scheme-AB-20261104'
dest = base / 'science-a002-recovery-20261105'
rid = '20261105T021855Z_tr17-a-science-003_8d222c'
source = '20261104T180235Z_tr17-a-science-002_fe33c2'
diagnostics = root / 'runs' / rid / 'diagnostics'
path = sorted(diagnostics.glob('read-*.json'))[-1]
row = read_json(path)
obs = row['observation']
gpu = obs.get('latest-exact-GPU-restore.json', {})
full = obs.get('complete-inherited-state-restore.json', {})
progress = obs.get('progress.json', {})
if not all(gpu.get(k) == v for k, v in {
    'complete': True, 'source_run_id': source, 'version': 117,
    'actual_unique': 921942, 'model_optimizer_all_RNG_exact': True,
    'optimizer_steps_executed': 0}.items()):
    raise ValueError('Actual latest CUDA/Adam/all-RNG restoration not verified')
if not all(full.get(k) == v for k, v in {
    'complete': True, 'source_run_id': source, 'actual_unique': 921942,
    'version': 117, 'pending_decisions': 0, 'next_series_id': 464,
    'all_rng_and_CPU_sampler_exact': True, 'optimizer_steps_executed': 0,
    'no_parent_state_restart': True}.items()):
    raise ValueError('Actual latest CPU sampler/full state/interrupted cursor not verified')
if (progress.get('stage') not in ('collecting', 'series_committed', 'optimizing')
    or progress.get('unique_PPO_trained_decisions', -1) < 921942
    or progress.get('next_series_id', -1) < 464):
    raise ValueError('New scientific sampling/optimization not yet observed')
if 'ActiveState=active' not in obs['owned_service_properties']:
    raise ValueError('Exact server service is not active')
state = read_json(root / 'research/autonomy/state.json')
if state.get('active_run_id') != rid:
    raise ValueError('This is no longer the registered active run')
executor = read_json(base / 'FINITE_EXECUTION_STATUS.json')
process = psutil.Process(executor['pid'])
if not any('tr17_science_pipeline.py' in value for value in process.cmdline()):
    raise ValueError('Finite executor PID identity differs')
actual = {'pid': process.pid, 'created': process.create_time()}
reference = lambda p: {'path': p.relative_to(root).as_posix(), 'sha256': sha256(p)}
clock_path = sorted(diagnostics.glob('live-clock-*.json'))[-1]
clock = read_json(clock_path)
if clock['run_id'] != rid or not 0 <= clock['observation']['live_age_seconds'] <= 30:
    raise ValueError('Observed production live-clock freshness not verified')
repair = dest / 'TR17_FORWARD_LIVE_CLOCK_REPAIR_ACCEPTED.json'
proof = {
    'at': utcnow(), 'complete_latest_recovery_verified': True,
    'current_run_id': rid, 'actual_executor': actual,
    'original_failed_run_id': source, 'source_generation': 76,
    'source_actual_unique': 921942, 'source_stage_unique': 82822,
    'source_pending': 0, 'source_checkpoint_cursor': 463,
    'unfinished_BO3_excluded': 463, 'resumed_series_cursor': 464,
    'actual_GPU_restore': gpu, 'actual_full_inherited_restore': full,
    'observed_training_progress': progress, 'evidence': reference(path),
    'actual_production_live_clock': reference(clock_path),
    'forward_repair_acceptance': reference(repair),
    'all1677_existing_full_hash_ACKs_reused': True, 'new_archive_bytes': 0,
    'failed_attempt_raw_and_24323_407_GPU_seconds_retained': True,
    'new_scientific_seed_or_parent_restart': False,
    'same_GPU_CPU_budget_72_24_and_final_reserves': True,
    'stale_clock_gate_30_and_reliable_checkpoint_limit_800_unchanged': True,
}
target = dest / 'LIVE_RECOVERY_AND_TRAINING_CONFIRMED.json'
if target.exists():
    raise ValueError('Live recovery confirmation already sealed')
atomic_json(target, proof)
launched = read_json(base / 'FINITE_EXECUTION_LAUNCHED.json')
atomic_json(base / 'OBSERVED_FINITE_EXECUTION.json', {
    'at': utcnow(), 'actual_executor': actual, 'active_run_id': rid,
    'status': 'running', 'source_manifest_sha256': launched['source_manifest_sha256'],
    'scientific_training_started_in_current_attempt': True,
    'latest_exact_GPU_restore_confirmed': True,
    'live_recovery_evidence': reference(target), 'actual_progress': progress,
    'one_controller_no_Goal_chat_agent_heartbeat': True,
    'all_full_data_local_and_server_only': True,
})
print(json.dumps({'confirmed': True, 'proof': reference(target),
    'actual_stage': progress['stage'], 'executor': actual}, ensure_ascii=False))
