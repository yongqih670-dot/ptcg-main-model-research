"""Record the explicit controller transfer; preserve every old counter."""
import copy
import hashlib
import json
from pathlib import Path
import sqlite3
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from ptcg_lab.io import atomic_json, read_json, sha256, utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.stage_control import validate_activation

OLD = '00000000-0000-0000-0000-4000ec5b6d9f'
NEW = '00000000-0000-0000-0000-eae5e339ca7f'
dest = Path(__file__).parent
receipt = dest/'HANDOFF_RECEIPT_20261027.json'
if receipt.exists():
    raise RuntimeError('Existing handoff must be recovered, never repeated')
state_path = ROOT/'research/autonomy/state.json'
state = read_json(state_path)
policy = read_json(ROOT/'research/autonomy/policy.json')
assert state['status'] == 'stopped_by_user' and not state.get('active_job') and not state.get('active_run_id')
assert not (ROOT/'research/autonomy/job.lock').exists()
validate_no_unreconciled_remote(ROOT, state)
validate_activation(ROOT, policy, state)
report = read_json(ROOT/'research/autonomy/TR10-result.json')
assert report['original_current_tasks_complete'] and report['classification'] == 'inconclusive'
assert not report['confirmation_triggered'] and report['training_attempts_remaining'] == 0
assert report['actual_project_unique_PPO_trained_decisions'] == 671474
assert sha256(ROOT/'research/autonomy/TR10-result.json') == state['current_user_pause']['report']['sha256']
remote = read_json(dest/'HANDOFF_REMOTE_READONLY_20261027.json')
assert remote['project_training_processes'] == []
assert 'SubState=exited' in remote['service_properties'] and 'ExecMainStatus=0' in remote['service_properties']
assert 'InvocationID=535d90a1110d42cfb144b8da3eeb53e2' in remote['service_properties']

# Read only the original chat's last Goal mutation and its associated output.
database = Path('C:/Users/project_user/.codex/state_5.sqlite')
connection = sqlite3.connect(database.as_uri()+'?mode=ro', uri=True)
rollout = Path(connection.execute('SELECT rollout_path FROM threads WHERE id=?', (OLD,)).fetchone()[0])
connection.close()
calls = set()
pause = None
for line in rollout.open(encoding='utf-8'):
    if 'update_goal' not in line and 'paused' not in line:
        continue
    event = json.loads(line)
    item = event.get('payload', {})
    if item.get('type') == 'custom_tool_call' and 'update_goal' in item.get('input', '') and 'paused' in item['input']:
        calls.add(item['call_id'])
    if item.get('type') == 'custom_tool_call_output' and item.get('call_id') in calls:
        for output in item.get('output', []):
            try:
                value = json.loads(output.get('text', ''))
            except json.JSONDecodeError:
                continue
            goal = value.get('goal', {})
            if goal.get('threadId') == OLD and goal.get('status') == 'paused':
                pause = {'event_at':event['timestamp'], 'call_id':item['call_id'], 'goal':goal}
assert pause and pause['event_at'] >= '2026-10-27T11:13:00'

activation = ROOT/'research/autonomy/activations/continuous-mainline-controller-20261027'
activation.mkdir(exist_ok=False)
before = activation/'before'
before.mkdir()
protected = ['AGENTS.md', 'research/autonomy/CURRENT_GOAL.md', 'research/autonomy/current-goal-revision.json',
             'research/autonomy/state.json', 'research/autonomy/latest-continuation.json']
before_hashes = {}
for relative in protected:
    content = (ROOT/relative).read_bytes()
    target = before/Path(relative).name
    target.write_bytes(content)
    before_hashes[relative] = hashlib.sha256(content).hexdigest()
authorization = {'at':utcnow(), 'source':'Direct human message in the receiving chat',
                 'user_text':'可以开始推进', 'receiving_thread_id':NEW,
                 'earlier_authorization':'Explicit new-chat continuous-mainline plan and execution after original TR10 pause',
                 'scope':'Transfer the sole project controller; prepare capacity and execute only existing-budget legal diagnostic work.',
                 'budget_hardware_attempt_and_scientific_gates_not_expanded':True,
                 'original_platform_goal_remains_paused':True, 'no_new_goal_agent_chat_or_heartbeat':True}
atomic_json(activation/'authorization.json', authorization)
atomic_json(activation/'original-goal-pause-tool-proof.json', pause)
original_counters = copy.deepcopy(state['budget_used'])
original_stage = copy.deepcopy(state['research_stage'])
state.setdefault('user_pause_history', []).append(copy.deepcopy(state['current_user_pause']))
state['last_user_pause'] = state['current_user_pause']
state['current_user_pause'] = None
state.setdefault('user_resume_history', []).append(authorization)
state.update(updated_at=utcnow(), status='ready', goal_status='paused',
             current_phase='CONTINUOUS_MAINLINE_CAPACITY_PREPARATION',
             controller_thread_id=NEW,
             controller_handoff_receipt=receipt.relative_to(ROOT).as_posix(),
             next_action='Sole receiving controller: preserve all old costs/stops, complete bounded lossless local capacity maintenance, then preregister the last legal diagnostic only after full route and capacity admission.')
assert state['budget_used'] == original_counters and state['research_stage'] == original_stage
atomic_json(state_path, state)
continuation = read_json(ROOT/'research/autonomy/latest-continuation.json')
continuation.update(at=utcnow(), current_phase=state['current_phase'], project_status=state['status'],
                    controller_thread_id=NEW, active_run_id=None, exec_session_id=None,
                    goal_status_observed='paused', original_platform_goal_remains_paused=True,
                    same_goal_no_new_controller=False, one_project_controller_after_explicit_handoff=True,
                    current_user_pause=None, no_next_research_hypothesis_authorized_after_TR10=False,
                    next_action=state['next_action'], controller_handoff_receipt=receipt.relative_to(ROOT).as_posix())
atomic_json(ROOT/'research/autonomy/latest-continuation.json', continuation)
atomic_json(receipt, {'at':utcnow(), 'status':'control_transferred_capacity_preparation',
                     'from_thread':OLD, 'to_thread':NEW, 'old_goal_status':'paused',
                     'pause_tool_proof':{'path':(activation/'original-goal-pause-tool-proof.json').relative_to(ROOT).as_posix(),
                                         'sha256':sha256(activation/'original-goal-pause-tool-proof.json')},
                     'original_report':{'path':'research/autonomy/TR10-result.json','sha256':sha256(ROOT/'research/autonomy/TR10-result.json')},
                     'remote_readonly':{'path':(dest/'HANDOFF_REMOTE_READONLY_20261027.json').relative_to(ROOT).as_posix(),
                                        'sha256':sha256(dest/'HANDOFF_REMOTE_READONLY_20261027.json')},
                     'before_hashes':before_hashes, 'budget':original_counters,
                     'remaining_ordinary_raw':2, 'remaining_diagnostic_hypotheses':1,
                     'old_runs_closed_and_all_attempts_preserved':True,
                     'scientific_launch_admitted':False,
                     'pending_scientific_admission':['local capacity', 'complete parent binding', 'route differential acceptance', 'new preregistration'],
                     'platform_goal_body_changed':False, 'second_goal_created':False})
print({'control_transferred':True, 'ordinary_raw_remaining':2, 'original_goal_status':'paused',
       'scientific_launch_admitted':False, 'receipt':str(receipt)})
