"""Claim the user-created PB1 chat; preserve NT1 and all historical bytes."""
from pathlib import Path
import json
import sys
import shutil
import psutil

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ptcg_lab.io import atomic_json, read_json, sha256, utcnow

THREAD = '00000000-0000-0000-0000-30dcab3ff823'
handoff = ROOT / 'research/autonomy/handoffs/PB1-controller-transfer-20261109'
pause = ROOT / 'research/autonomy/activations/NT1-TR17B-tactical-20261109/user-pause-20261109/PAUSED_FINAL_RECEIPT.json'
assert sha256(pause) == '08ed1ecdda23ae0cf02693b2dd65f0554ff2a29809e0638c9162e288a755918c'
assert not (handoff / 'CLAIM.json').exists()
assert read_json(handoff / 'SERVER_TERMINAL_PROBE.json')['observation']['terminal']
assert read_json(handoff / 'SERVER_TERMINAL_PROBE.json')['observation']['identity_matches']
assert read_json(handoff / 'OLD_SERVICE_PROCESS_PROBE.json')['no_live_project_task']
assert not (ROOT / 'research/autonomy/job.lock').exists()
ancestors = {p.pid for p in psutil.Process().parents()} | {psutil.Process().pid}
conflicts = []
for p in psutil.process_iter(['pid', 'name', 'cmdline', 'create_time']):
    try:
        d = p.info
        cmd = ' '.join(d['cmdline'] or []).lower()
        if d['pid'] not in ancestors and 'python' in (d['name'] or '').lower() and any(x in cmd for x in ['nt1_finite', 'nt1-d0', 'run_experiment.py', 'nt1_finite_executor', 'nt1_executor']):
            conflicts.append(d)
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        pass
assert not conflicts, conflicts
capacity = read_json(handoff / 'LOCAL_CAPACITY_PROBE.json')
assert capacity['long_path_aware'] and capacity['GiB'] + 16 < 240 and capacity['free_GiB'] - 16 > 20
files = ['AGENTS.md', 'research/autonomy/CURRENT_GOAL.md', 'research/autonomy/policy.json', 'research/autonomy/state.json', 'research/autonomy/latest-continuation.json', 'research/autonomy/STOP']
backup = handoff / 'before-claim'
backup.mkdir()
saved = {}
for i, name in enumerate(files):
    target = backup / (str(i) + '-' + Path(name).name + '.bin')
    shutil.copyfile(ROOT / name, target)
    saved[name] = {'path': target.relative_to(ROOT).as_posix(), 'sha256': sha256(target)}
state = read_json(ROOT / 'research/autonomy/state.json')
policy = read_json(ROOT / 'research/autonomy/policy.json')
continuation = read_json(ROOT / 'research/autonomy/latest-continuation.json')
assert state['controller_thread_id'] == '00000000-0000-0000-0000-fcbc2c63864c'
assert state['current_user_pause'] and state['active_run_id'] is None
used = state['budget_used']
available = {k: policy['budget'][k + '_job_wall_hours_max'] - used[k + '_job_wall_hours'] - policy['budget'][k + '_job_wall_hours_reserved_final'] for k in ['gpu', 'cpu']}
assert available['gpu'] >= 36 and available['cpu'] >= 16
assert policy['budget']['executed_research_experiments_max'] - used['executed_research_experiments'] - 6 >= 22
authority_path = ROOT / 'research/autonomy/authorizations/PB1-public-replay-route-20261109.json'
assert not authority_path.exists()
atomic_json(authority_path, {'at': utcnow(), 'direct_dispatch_to_user_created_chat': True, 'source_thread_id': '00000000-0000-0000-0000-556fad747570', 'source_readback': 'read_thread returned: ephemeral threads do not support thread/turns/list; authority is the explicit incoming create_thread delegation, not a fabricated readback', 'verbatim_human_instruction_as_delivered': 'NT1已经安全暂停，请在项目新开对话（模型选择6.1sol极高），根据分析设计执行任务，让新对话推进', 'task': 'Public expert replay deck selection, supervised warm start, fixed own deck versus multiple opponent decks PPO, independent evaluation', 'controller_thread_id': THREAD, 'NT1_remains_paused': True, 'no_new_goal_chat_agent_heartbeat_submission': True, 'global_numeric_caps_unchanged': True, 'no_automatic_NT1_budget_extension_reused': True})
auth = {'path': authority_path.relative_to(ROOT).as_posix(), 'sha256': sha256(authority_path)}
protocol = {'path': 'research/autonomy/PB1_EXECUTION_PROTOCOL.md', 'sha256': sha256(ROOT / 'research/autonomy/PB1_EXECUTION_PROTOCOL.md')}
claim = {'at': utcnow(), 'status': 'claimed_by_new_controller_under_direct_user_transfer', 'sole_controller_thread_id': THREAD, 'prior_controller_thread_id': state['controller_thread_id'], 'authority': auth, 'protocol': protocol, 'old_controller_RELEASE_not_forged': True, 'old_chat_observed': {'status': 'idle', 'latest_turn': 'completed', 'final_text': '已安全暂停，训练进程和本地执行器均已停止，完整状态已保存。 D0已完成15191/100000有效决策，未完成更新已保留；D1及评测未开始。不会自动续训。', 'source': 'codex-app wait_threads immediate snapshot'}, 'requested_model': 'gpt-6.1-sol', 'requested_reasoning_effort': 'xhigh', 'pause_receipt': {'path': pause.relative_to(ROOT).as_posix(), 'sha256': sha256(pause)}, 'server_terminal': {'path': (handoff / 'SERVER_TERMINAL_PROBE.json').relative_to(ROOT).as_posix(), 'sha256': sha256(handoff / 'SERVER_TERMINAL_PROBE.json')}, 'all_old_services_no_live_process': {'path': (handoff / 'OLD_SERVICE_PROCESS_PROBE.json').relative_to(ROOT).as_posix(), 'sha256': sha256(handoff / 'OLD_SERVICE_PROCESS_PROBE.json')}, 'local_job_lock_absent': True, 'local_conflicting_executors': conflicts, 'before_claim_original_bytes': saved, 'global_regular_remaining_hours_before_preparation_charge': available}
atomic_json(handoff / 'CLAIM.json', claim)
phase = {'status': 'data_preparing', 'authority': auth, 'protocol': protocol, 'GPU_hours_max': 36, 'CPU_hours_max': 16, 'combined_hours_max': 52, 'initial_data_CPU_hours_max': 2, 'data_job_seconds_max': 1800, 'data_jobs_max': 6, 'data_job_ids': [], 'raw_limits': {'training': 6, 'engineering': 8, 'evaluation': 8}, 'training_run_ids': [], 'engineering_run_ids': [], 'evaluation_run_ids': [], 'baseline_budget_used': dict(used), 'scientific_training_admitted': False, 'deck_selected': False, 'CPU_seconds_charged': 300.0, 'GPU_seconds_charged': 0.0, 'preactivation_charge': {'CPU_seconds': 300.0, 'basis': 'conservative upper-bound charge for initial read-only probes, failed sandbox scans/auth and metadata calls; not an exact measured runtime', 'includes_successful_long_path_scan_seconds': capacity['scan_seconds'], 'no_wait_exemption': True}, 'raw_replay_cumulative_limit_GiB': 20, 'new_compressed_and_temporary_data_limit_GiB': 16, 'final_reserves_protected': {'GPU_hours': 8, 'CPU_hours': 12, 'research_raw': 6}}
state['forward_phases']['PB1'] = phase
state['forward_phases']['NT1']['PB1_transfer_preserves_pause'] = True
state['controller_thread_id'] = THREAD
state['controller_handoff_receipt'] = {'path': (handoff / 'CLAIM.json').relative_to(ROOT).as_posix(), 'sha256': sha256(handoff / 'CLAIM.json'), 'new_controller_thread_id': THREAD}
state['budget_used']['cpu_job_wall_hours'] += 300 / 3600
state['budget_used']['new_workspace_artifacts_gib'] = capacity['GiB']
state['local_capacity_status'] = {'actual_working_set_GiB': capacity['GiB'], 'hard_GiB': 240, 'warning_GiB': 200, 'workspace_warning': True, 'physical_free_GiB': capacity['free_GiB'], 'physical_free_reserve_GiB': 20}
state['status'] = 'active'
state['current_phase'] = 'PB1_PUBLIC_REPLAY_DATA_PREPARATION'
state['current_user_pause'] = False
state['pause_scope'] = {'NT1': 'user-paused; never resumed by PB1', 'original_Goal': 'paused', 'existing_STOP': 'NT1 only, preserved byte-for-byte; PB1 data jobs have separate explicit scope gate'}
state['last_completed_action'] = 'PB1 sole controller claim; NT1 terminal and preservation independently checked.'
state['next_action'] = 'Fetch official date manifests, then bounded160BO3 audit before corpus expansion; no scientific training admitted.'
state['updated_at'] = utcnow()
policy['forward_authorizations']['PB1_public_replay_route'] = auth
policy['updated_at'] = utcnow()
continuation.update(at=utcnow(), current_phase=state['current_phase'], active_run_id=None, next_action=state['next_action'], controller_handoff=state['controller_handoff_receipt'], budget_snapshot=dict(state['budget_used']), PB1={'status': 'data_preparing', 'authority': auth, 'protocol': protocol, 'scientific_training_admitted': False}, NT1_still_paused=True)
note = '\n\n2026-11-09 newer direct user-created chat authority: PB1 public replay deck selection -> supervised warm start -> fixed own deck/multiple opponent decks PPO -> independent evaluation. Sole controller00000000-0000-0000-0000-30dcab3ff823 CLAIM verified old NT1 terminal/emptycgroup and no live project task. NT1 remains paused at gen27/rev739/8322pending/partial2, originalGoal remains paused. New stage independent identity/accounting; no new chat/agent/Goal/heartbeat/champion/finalpool/submission. Global caps unchanged, no NT1 automatic expansion reused; first data work only, science held until frozen protocol and real difference acceptance. See PB1_EXECUTION_PROTOCOL.md, state/latest-continuation and handoffs/PB1-controller-transfer-20261109/CLAIM.json.\n'
for name in ['AGENTS.md', 'research/autonomy/CURRENT_GOAL.md']:
    with (ROOT / name).open('a', encoding='utf-8') as stream:
        stream.write(('\n## 30. PB1 public replay route\n' if 'CURRENT_GOAL' in name else '') + note)
state['current_goal_document'] = {'path': 'research/autonomy/CURRENT_GOAL.md', 'sha256': sha256(ROOT / 'research/autonomy/CURRENT_GOAL.md')}
atomic_json(ROOT / 'research/autonomy/policy.json', policy)
atomic_json(ROOT / 'research/autonomy/state.json', state)
atomic_json(ROOT / 'research/autonomy/latest-continuation.json', continuation)
print(json.dumps({'claimed': THREAD, 'NT1_paused': True, 'global_available_before_data_charge': available, 'local_GiB': capacity['GiB'], 'claim_sha256': sha256(handoff / 'CLAIM.json')}))
