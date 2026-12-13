"""Freeze HS4's source roster and claim the idle project under the delegated request."""
from collections import defaultdict
from contextlib import ExitStack
from hashlib import sha256 as digest
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json, read_json, sha256, utcnow

AUTONOMY = ROOT / 'research/autonomy'
BASE = AUTONOMY / 'activations/HS4-hand-information-20261122'
HANDOFF = AUTONOMY / 'handoffs/HS4-controller-transfer-20261122'
PROTOCOL = BASE / 'DIAGNOSTIC_PROTOCOL.json'
ROSTER = BASE / 'SOURCE_ROSTER.json'
OWNER = '00000000-0000-0000-0000-a4f1bb14869b'
PREVIOUS = '00000000-0000-0000-0000-30dcab3ff823'


def ref(path):
    return {'path': path.relative_to(ROOT).as_posix(), 'sha256': sha256(path)}


def verify(reference):
    path = ROOT / reference['path']
    if ref(path) != reference:
        raise ValueError(f'Frozen file changed: {path}')
    return path


def priority(value):
    return digest(value.encode()).hexdigest()


def freeze_roster():
    protocol = read_json(PROTOCOL)
    schedule_path = ROOT / protocol['source_schedule']
    schedule = read_json(schedule_path)
    strata = defaultdict(list)
    episode_dir = schedule_path.parent / 'eval-A'
    for task in schedule['tasks']:
        opponent, seat, sid = (task[k] for k in ('opponent_id', 'candidate_seat', 'series_id'))
        episode = episode_dir / f'episode-{sid:05d}.json.gz'
        if not episode.is_file():
            raise ValueError(f'Original A archive is incomplete at {sid}')
        strata[opponent, seat].append({**task, 'replay': episode.relative_to(ROOT).as_posix(),
            'family': schedule['opponents'][opponent]['family']})
    groups = {'diagnostic': [], 'component_holdout': [], 'training': [], 'engineering': []}
    count_by_opponent = {opponent: len(rows) for (opponent, seat), rows in strata.items() if seat == 0}
    if len(count_by_opponent) != 8 or sum(count_by_opponent.values()) != 820:
        raise ValueError('Expected the frozen eight-opponent, 820-per-seat source roster')
    slots = {opponent: n // 4 for opponent, n in count_by_opponent.items()}
    remainder = 205 - sum(slots.values())
    for opponent in sorted(slots, key=lambda key: (-(count_by_opponent[key] % 4), key))[:remainder]:
        slots[opponent] += 1
    for (opponent, seat), rows in sorted(strata.items()):
        ranked = sorted(rows, key=lambda row: priority(f'HS4:2026112207:{opponent}:{seat}:{row["series_id"]}'))
        if len(ranked) != count_by_opponent[opponent]:
            raise ValueError('Original A schedule is not seat-balanced within opponent')
        cut = slots[opponent]
        for i, row in enumerate(ranked):
            if row['series_id'] == 0:
                groups['engineering'].append(row)
                if i < 2 * cut:
                    ranked[i] = ranked.pop(2 * cut)
                else:
                    ranked.pop(i)
                break
        groups['diagnostic'].extend(ranked[:cut])
        groups['component_holdout'].extend(ranked[cut:2 * cut])
        groups['training'].extend(ranked[2 * cut:])
    ordered = sorted(groups['training'], key=lambda row: priority(f'HS4:2026112208:{row["series_id"]}'))
    groups['engineering'].extend(ordered[:7])
    groups['training'] = ordered[7:]
    ids = [row['series_id'] for group in groups.values() for row in group]
    if len(ids) != 1640 or len(set(ids)) != len(ids):
        raise ValueError('Roster must cover all original A slots exactly once')
    original_archives = []
    for archive_name in protocol['source_archives']:
        archive = ROOT / archive_name
        transfer = read_json(archive.with_name('ARTIFACT_DOWNLOAD.json'))
        if archive.stat().st_size != transfer['bytes'] or transfer['exit_code'] != 0:
            raise ValueError('Unverified AC1 archive transfer')
        original_archives.append({'path': archive_name, 'sha256': transfer['sha256'], 'bytes': transfer['bytes']})
    old = AUTONOMY / 'activations/HS3-hand-reset-20261121'
    hs3_schedule = old / 'FRESH_BC_SCHEDULE_FROZEN.json'
    spec = read_json(hs3_schedule)['policies']['C']
    verify(spec['predictor'])
    a = schedule['policies']['A']
    if sha256(ROOT / a['path'] / 'model.pt') != a['model_sha256']:
        raise ValueError('Original A model changed')
    atomic_json(ROSTER, {'at': utcnow(), 'protocol': ref(PROTOCOL), 'schedule': ref(schedule_path),
        'policy_seed': schedule['policy_seed'], 'A': a, 'groups': groups,
        'source_archives': original_archives, 'opponent_weights': schedule['weights'],
        'HS3_search_schedule': ref(hs3_schedule), 'HS2_predictor': spec['predictor'],
        'windows_native': ref(old / 'dev-native/hs3_pair.dll'), 'linux_native': spec['paired_library'],
        'selection_opened_individual_outcomes': False})


def claim():
    state_path, latest_path = AUTONOMY / 'state.json', AUTONOMY / 'latest-continuation.json'
    policy_path = AUTONOMY / 'policy.json'
    observation = HANDOFF / 'SERVER_OBSERVATION.json'
    server = read_json(observation)
    props = server['current_unit_properties']
    if (server['project_active_services'] or server['project_active_scopes'] or props['MainPID'] != '0'
            or props['ControlGroup'] or props['Result'] != 'success' or props['SubState'] != 'exited'
            or props['InvocationID'] != server['archived_invocation_id']):
        raise ValueError('Server terminal identity must be independently verified')
    auth = AUTONOMY / 'authorizations/HS4-hand-information-delegated-20261122.json'
    authority = read_json(auth)
    if authority['new_controller_thread_id'] != OWNER or authority['prior_controller_thread_id'] != PREVIOUS:
        raise ValueError('Delegation identity does not match this claim')
    with ExitStack() as stack:
        for name in ('ac1-followthrough.lock', 'ac1-evaluation-sequence.lock', 'hs4-controller.lock'):
            stack.enter_context(exclusive(AUTONOMY / name))
        state, latest, policy = (read_json(path) for path in (state_path, latest_path, policy_path))
        if (state['controller_thread_id'] != PREVIOUS or state['active_run_id'] or state['active_job']
                or (AUTONOMY / 'job.lock').exists() or latest['active_run_id']
                or state['forward_phases']['AC1']['status'] != 'complete_inconclusive'):
            raise ValueError('Previous owner may still be active')
        comparison = state['forward_phases']['AC1']['comparison_results']
        verify(comparison)
        before = {}
        for path in (state_path, latest_path, policy_path, AUTONOMY / 'CURRENT_GOAL.md'):
            backup = HANDOFF / 'before-claim' / (path.name + '.bin')
            backup.parent.mkdir(exist_ok=True)
            with backup.open('xb') as stream:
                stream.write(path.read_bytes())
            before[path.relative_to(ROOT).as_posix()] = ref(backup)
        stop = ref(AUTONOMY / 'STOP')
        used, budget = state['budget_used'], policy['budget']
        raw_reserve = policy['stopping']['new_raw_research_runs_reserved_final']
        balance = {'GPU_hours': budget['gpu_job_wall_hours_max'] - budget['gpu_job_wall_hours_reserved_final'] - used['gpu_job_wall_hours'],
            'CPU_hours': budget['cpu_job_wall_hours_max'] - budget['cpu_job_wall_hours_reserved_final'] - used['cpu_job_wall_hours'],
            'raw': budget['executed_research_experiments_max'] - raw_reserve - used['executed_research_experiments'],
            'ledger_artifact_GiB': budget['new_workspace_artifacts_gib_max'] - used['new_workspace_artifacts_gib'],
            'local_free_bytes': shutil.disk_usage(ROOT).free}
        claim_path = HANDOFF / 'CLAIM.json'
        atomic_json(claim_path, {'at': utcnow(), 'sole_controller_thread_id': OWNER,
            'prior_controller_thread_id': PREVIOUS, 'authority': ref(auth), 'old_chat_snapshot': authority['old_chat_snapshot'],
            'last_AC1_comparison': comparison, 'server_observation': ref(observation),
            'local_job_lock_absent_and_AC1_OS_locks_acquired': True, 'prior_files': before,
            'historical_STOP_unchanged': stop, 'balance_excluding_final_reserves': balance})
        phase = {'status': 'diagnostic_preparation', 'controller_thread_id': OWNER, 'goal': {'thread_id': OWNER, 'status': 'active'},
                 'authority': ref(auth), 'protocol': ref(PROTOCOL), 'roster': ref(ROSTER), 'controller_claim': ref(claim_path),
                 'baseline_budget_used': dict(used), 'remaining_budget_after_final_reserves': balance,
                 'scientific_training_admitted': False, 'formal_play_admitted': False, 'run_ids': []}
        state['forward_phases']['HS4'] = phase
        next_action = 'Verify aligned hand truth, public candidate parity and disjoint terminal world banks before diagnosis.'
        state.update(controller_thread_id=OWNER, controller_handoff_receipt={**ref(claim_path), 'new_controller_thread_id': OWNER},
                     current_phase='HS4_DIAGNOSTIC_PREPARATION', next_action=next_action)
        latest.update(HS4=phase, current_phase=state['current_phase'], next_action=next_action,
                      controller_handoff=state['controller_handoff_receipt'])
        atomic_json(state_path, state)
        atomic_json(latest_path, latest)
    return balance


if __name__ == '__main__':
    if not ROSTER.exists():
        freeze_roster()
    if not (HANDOFF / 'CLAIM.json').exists():
        print(claim())
