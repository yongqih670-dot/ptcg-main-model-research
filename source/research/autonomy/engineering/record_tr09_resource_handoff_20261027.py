"""Refresh documentation only; never mutate the live runner's state or contract."""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from ptcg_lab.io import atomic_json

def read(path):
    return json.loads(path.read_text(encoding='utf-8'))

def ref(path):
    return {'path': path.relative_to(ROOT).as_posix(), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}

rid = '20261027T043431Z_tr09-hdd2-original-second_dd63bc'
state = read(ROOT/'research/autonomy/state.json')
assert state['active_run_id'] == rid
run = ROOT/'runs'/rid
observation = read(run/'remote-progress-observation.json')
assert observation['run_id'] == rid
assert observation['files']['progress.json']['data']['stage'] == 'paused_for_resource'
inheritance = observation['files']['derived-inheritance.json']['data']
assert inheritance['source_run_id'] == '20261026T131453Z_tr09-epochs4-CPU32_382e9e'
assert inheritance['original_training_attempt_index'] == 2
assert inheritance['derived_point']['cursor']['trained_decisions'] == 16679
stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
archive = ROOT/'research/autonomy/goal-revisions'/('live-handoff-'+stamp)
archive.mkdir(exist_ok=False)
targets = ['research/autonomy/latest-continuation.json', 'AGENTS.md',
           'research/proposals/transformer_rl_v3/HDD2_THROUGHPUT_PLAN.md']
before = {}
for i, name in enumerate(targets):
    p = ROOT/name
    snapshot = archive/f'{i}-{p.name}'
    snapshot.write_bytes(p.read_bytes())
    before[name] = ref(snapshot)

for name, old, new in [
    ('AGENTS.md', 'TR09首次已终止，原第二次尚未启动', 'TR09首次已终止，原第二次已于2026-10-27启动（dd63bc）；实时状态见latest-continuation和原作业证据'),
    ('research/proposals/transformer_rl_v3/HDD2_THROUGHPUT_PLAN.md',
     'TR09仅剩原第二次未启动，使用完整原状态',
     'TR09原第二次已启动（20261027T043431Z_tr09-hdd2-original-second_dd63bc），使用完整原状态；先跟踪同一作业，禁止另起恢复')]:
    p = ROOT/name
    text = p.read_text(encoding='utf-8')
    assert text.count(old) == 1
    p.write_text(text.replace(old, new), encoding='utf-8')

immutable_observation = archive/'remote-observation.json'
immutable_observation.write_bytes((run/'remote-progress-observation.json').read_bytes())
live = read(ROOT/'research/autonomy/engineering/TR09-hdd2-original-second-live-20261027.json')
row = {
    'at': datetime.now(timezone.utc).isoformat(),
    'current_phase': 'TR09_ORIGINAL_SECOND_COOPERATIVE_GPU_WAIT',
    'active_run_id': rid, 'exec_session_id': 60464,
    'local_controller': state['active_job'], 'remote_lease': live['remote_lease'],
    'actual_remote_observation': ref(immutable_observation),
    'original_scientific_attempt_number': 2, 'raw_runner_attempt_number': 1,
    'original_second_started_no_unstarted_attempt_remains': True,
    'inheritance_record_at': inheritance['at'],
    'inherited_trained_decisions': 16679, 'inherited_pending_decisions': 4112,
    'inherited_PPO_updates': 2, 'new_PPO_updates_observed': 0,
    'GPU_bootstrap_and_fresh_process_parity_not_yet_observed': True,
    'resource_pause': observation['files']['progress.json']['data'],
    'own_GPU_memory_mib': observation['own_memory_mib'],
    'kernel_frozen': observation['kernel_frozen'],
    'budget_snapshot': state['budget_used'],
    'storage': {'writable_root': '/srv/storage2/project_user/ptcg-hybrid-v3',
                'old_HDD1_read_only': True, 'combined_remote_limit_GiB': 50,
                'local_limit_GiB': 60, 'minimum_free_GiB': 20},
    'goal_status_observed': 'active', 'same_goal_no_new_controller': True,
    'next_action': 'Poll same exec60464 and exact remote identity. Resource control may resume only this same job on its original GPU when admissible; never change GPU, stop foreign processes, extend deadline or create a third attempt. Await actual GPU bootstrap/parity then original training. Preserve original costs and final reserve. Complete original independent evaluation only after completed training.',
    'historical_mixed_continuation_preserved': before[targets[0]],
    'live_runner_state_not_modified': True,
}
atomic_json(archive/'continuation.json', row)
atomic_json(ROOT/'research/autonomy/latest-continuation.json', row)
atomic_json(archive/'receipt.json', {'at': row['at'], 'before': before,
    'after': {name: ref(ROOT/name) for name in targets},
    'current_goal_body_unchanged': ref(ROOT/'research/autonomy/CURRENT_GOAL.md'),
    'no_policy_ledger_attempt_or_runtime_changes': True})
print(json.dumps({'archive': str(archive), 'phase': row['current_phase'],
                  'new_PPO_updates_observed': 0}, ensure_ascii=False))
