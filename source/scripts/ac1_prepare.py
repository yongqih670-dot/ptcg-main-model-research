"""Freeze the focused A continuation and its independent BO3 comparison."""
from pathlib import Path
import sys
import time
from collections import Counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ptcg_lab.io import atomic_json, read_json, sha256, utcnow

AUTONOMY = ROOT / 'research/autonomy'
BASE = AUTONOMY / 'activations/AC1-A-coverage-20261122'
HS3 = AUTONOMY / 'activations/HS3-hand-reset-20261121'
CPLUS = AUTONOMY / 'activations/HS3-cplus-20261121/terminal-retest-20261122/RETEST_CLOSURE.json'
PARENT_RUN = '20261113T061637Z_pb2-D-PPO-science-002_6e102c'
CONTROLLER = '00000000-0000-0000-0000-30dcab3ff823'
TRAIN = {
    'shared-6237e143a5c3': 1, 'shared-43e36f74babd': 1, 'shared-fdf2c6bb4071': 1,
    'shared-d72a3e26a900': 3, 'shared-a70ee44f2826': 3, 'shared-81a5b058a0fb': 1,
}
HOLDOUT = {
    'shared-ddb0c0c25290': (206, 'Dragapult'),
    'shared-888f4a92d894': (206, 'Dragapult'),
    'shared-7ae2b36fb609': (204, 'Dragapult'),
    'PB1-heldout-stock-grass': (206, 'Grass mirror'),
    'shared-27d93fec501f': (206, 'Kangaskhan'),
    'PB1-heldout-parent-kangaskhan': (204, 'Kangaskhan'),
    'PB1-heldout-lucario': (204, 'Reference'),
    'PB2-established-archaludon': (204, 'Reference'),
}


def ref(path):
    return {'path': path.relative_to(ROOT).as_posix(), 'sha256': sha256(path)}


def verify(spec):
    files = spec['files']
    for name, digest in files.items():
        path = (ROOT / spec['path'] / name).resolve()
        if not path.is_relative_to(ROOT) or sha256(path) != digest:
            raise ValueError(f'Frozen identity differs: {spec["id"]}/{name}')
    return {name: files[name] for name in sorted(files)}


def freeze():
    began = time.monotonic()
    state_path = AUTONOMY / 'state.json'
    state = read_json(state_path)
    if state.get('controller_thread_id') != CONTROLLER or state.get('active_run_id') or state.get('active_job'):
        raise RuntimeError('The sole controller must be idle before freezing AC1')
    if (AUTONOMY / 'job.lock').exists() or state.get('current_user_pause') or 'AC1' in state['forward_phases']:
        raise RuntimeError('AC1 was already activated or another job or pause is present')
    if state['current_phase'] != 'HS3_CPLUS_OFFLINE_NOT_PASSED':
        raise ValueError('The closed C+ retest is required before activating AC1')
    parent = ROOT / 'runs' / PARENT_RUN
    seal_path = parent / 'SCIENTIFIC_PPO_STATE_SEALED.json'
    seal = read_json(seal_path)
    assert seal['complete'] and seal['all_original_hash_ACKs_and_two_recovery_points_verified']
    assert seal['actual_effective_unique'] == 32810 and not seal['latest_pending_decisions']
    assert not seal['partial_PPO_preserved']
    prior = read_json(HS3 / 'FRESH_BO3_COMPARISON_DESIGN.json')
    original = prior['D_original']
    assert original['training_run_id'] == PARENT_RUN and original['lineage_effective_unique'] == 972054
    verify(original)
    train_source = AUTONOMY / 'activations/PB2-coverage-20261111/main-scheme-inherited-BC960-20261113/FROZEN_PPO_OPPONENTS.json'
    available = {row['id']: row for row in read_json(train_source)['opponents']}
    training = []
    for name, slots in TRAIN.items():
        spec = dict(available[name], weight=slots / sum(TRAIN.values()))
        verify(spec)
        training.append(spec)
    panel = read_json(HS3 / 'FRESH_BC_SCHEDULE_FROZEN.json')['opponents']
    opponents, tasks = {}, []
    for name, (count, family) in HOLDOUT.items():
        spec = panel[name]['policy']
        verify(spec)
        opponents[name] = {'policy': spec, 'family': family, 'scheduled_BO3': count}
        for ordinal in range(count):
            tasks.append({'series_id': len(tasks), 'opponent_id': name, 'candidate_seat': ordinal % 2})
    assert not set(TRAIN) & set(HOLDOUT)
    assert len(tasks) == 1640 and Counter(x['candidate_seat'] for x in tasks) == {0: 820, 1: 820}
    assert not ({(x.get('model_sha256'), x.get('exact_deck_sha256')) for x in training}
                & {(r['policy'].get('model_sha256'), r['policy'].get('exact_deck_sha256')) for r in opponents.values()})
    parent_config = read_json(parent / 'config.json')
    parent_recipe = ROOT / parent_config['training_config_template']
    assert sha256(parent_recipe) == parent_config['training_config_template_sha256']
    training_recipe = read_json(parent_recipe)
    BASE.mkdir(parents=True, exist_ok=False)
    authority_path = AUTONOMY / 'authorizations/AC1-A-coverage-20261122.json'
    if authority_path.exists():
        raise FileExistsError(authority_path)
    atomic_json(authority_path, {
        'at': utcnow(), 'controller_thread_id': CONTROLLER,
        'user_instruction': 'C+ 先封存，按原方案直接转向 A 的困难对手覆盖训练。优先补足多龙、草系镜像和袋兽对局，保留独立评测集，与原版 A 做公平对照。沿用原提升门槛，额度按实测需要自行调整。',
        'Cplus_closure': ref(CPLUS), 'frozen_parent': ref(seal_path),
        'scope': 'One fixed A opponent-coverage training continuation, then a fresh equal A/AC1 comparison.',
        'automatic_prospective_budget_by_measured_need': True,
        'project_final_reserve': {'GPU_hours': 8, 'CPU_hours': 12, 'raw': 6},
        'server_physical_free_reserve_bytes': 20 * 2**30,
    })
    train_path = BASE / 'TRAINING_OPPONENTS.json'
    atomic_json(train_path, {'source': ref(train_source), 'opponents': training,
                            'target_family_probabilities': {'Dragapult': .30, 'Grass mirror': .30,
                                                            'Kangaskhan': .30, 'Alakazam': .10}})
    holdout_path = BASE / 'HOLDOUT_SCHEDULE.json'
    atomic_json(holdout_path, {'opponents': opponents, 'tasks': tasks,
                              'weights': {name: count / len(tasks) for name, (count, _) in HOLDOUT.items()},
                              'policy_seed': 2026112241, 'old_game_results_used': False,
                              'native_environment_seed_exposed': False})
    protocol_path = BASE / 'PROTOCOL.json'
    atomic_json(protocol_path, {
        'at': utcnow(), 'authority': ref(authority_path), 'original_A': original,
        'parent_full_state': ref(seal_path), 'parent_native_recipe': ref(parent_recipe),
        'training_opponents': ref(train_path), 'holdout_schedule': ref(holdout_path),
        'primary_change': 'Fixed coverage distribution for additional A native PPO',
        'inherit_actor_critic_Adam_and_RNG': True, 'inherited_PPO_settings': training_recipe['ppo'],
        'inherited_training_seed': training_recipe['seed'], 'parent_stage_unique': 32810,
        'parent_lineage_unique': 972054, 'fixed_incremental_effective_unique_target': 32768,
        'PPO_effective_unique_decisions_per_arm': 65578, 'fixed_lineage_target': 1004822,
        'allow_whole_BO3_and_update_overshoot': True, 'select_intermediate_checkpoint': False,
        'evaluation_cases': ['A', 'AC1'], 'fresh_BO3_per_arm': 1640, 'BO3_per_seat_per_arm': 820,
        'minimum_gain': .05, 'CI95_lower_strictly_greater_than': 0, 'bootstrap_replicates': 20000,
        'primary_metric': 'Frozen opponent-weighted BO3 win rate, ties worth half',
        'bootstrap_unit': 'Independent complete BO3 within each opponent-by-seat stratum',
        'no_more_samples_after_opening': True, 'opponents_disjoint_from_this_continuation': True,
        'holdout_limits': ['Grass mirror uses the same deck with an independent policy.',
                           'Some opponents appeared during A’s prior training or prior development evaluations.',
                           'Native game seeds are unavailable, so the arm estimates are independent.'],
    })
    baseline = dict(state['budget_used'])
    phase = {'status': 'preparing', 'authority': ref(authority_path), 'protocol': ref(protocol_path),
             'controller_thread_id': CONTROLLER, 'Cplus_closure': ref(CPLUS),
             'baseline_budget_used': baseline, 'frozen_PPO_opponents': ref(train_path),
             'frozen_holdout': ref(holdout_path), 'training_run_ids': [], 'evaluation_run_ids': [],
             'engineering_run_ids': [], 'arms': {'D': {'latest_scientific_source': PARENT_RUN}},
             'frozen_science_protocol': ref(protocol_path), 'budget_amendments': []}
    state['forward_phases']['AC1'] = phase
    state['budget_used']['cpu_job_wall_hours'] += (time.monotonic() - began) / 3600
    state.update(updated_at=utcnow(), current_phase='AC1_PREPARING',
                 last_completed_action='C+ retest remains sealed. Frozen AC1 original A, training panel and independent BO3 schedule.',
                 next_action='Verify the exact A archive restore and owned-server capacity, then run native PPO.')
    atomic_json(state_path, state)
    latest_path = AUTONOMY / 'latest-continuation.json'
    latest = read_json(latest_path)
    latest.update(at=utcnow(), AC1=phase, next_action=state['next_action'], budget_snapshot=state['budget_used'])
    atomic_json(latest_path, latest)
    print(f'Frozen AC1 32,768-decision continuation and {len(tasks)} new BO3 per arm.')


if __name__ == '__main__':
    freeze()
