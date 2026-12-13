"""One frozen demonstration pass with complete-game optimizer batches."""
import copy
import hashlib
import json
import numpy as np


def identity(groups):
    value = [(g['episode_id'], [(x['arrays']['sha256'], x['metadata']['group_id'], x['metadata']['seat'],
                                x['metadata']['round'], x['metadata']['nonforced']) for x in g['games']]) for g in groups]
    return hashlib.sha256(json.dumps(value, separators=(',', ':')).encode()).hexdigest()


def begin(groups, seed, target_decisions_per_batch, *, dm3_source=False):
    if not groups or len({g['episode_id'] for g in groups}) != len(groups):
        raise ValueError('BC must use unique complete BO3 groups')
    if type(target_decisions_per_batch) is not int or target_decisions_per_batch < 1:
        raise ValueError('Positive whole-game accumulation target required')
    for group in groups:
        source_ids={g['metadata']['group_id'] for g in group['games']}
        allowed=({'DM3/'+group['episode_id']} if dm3_source
                 else {'PB1/'+group['episode_id'],'PB2/'+group['episode_id']})
        if not group['games'] or len(source_ids)!=1 or not source_ids<=allowed or any(g['metadata']['partition'] != 'train' for g in group['games']):
            raise ValueError('A training BO3 contains missing, mixed or validation games')
        keys = [(g['metadata']['seat'], g['metadata']['round']) for g in group['games']]
        if len(set(keys)) != len(keys):
            raise ValueError('A complete actor game is duplicated')
    order = np.random.default_rng(seed).permutation(len(groups)).tolist()
    return {'schema': 'pb2_single_frozen_demonstration_pass_v1', 'input_identity_sha256': identity(groups),
            'group_order': order, 'group_offset': 0, 'game_offset': 0,
            'target_nonforced_per_batch': target_decisions_per_batch, 'positive_optimizer_steps': 0,
            'complete_training_BO3': 0, 'complete_actor_games': 0, 'nonforced_exposures': 0,
            'finished': False, 'logs': [], 'PPO_effective_unique_credit': 0}


def validate(state, groups):
    if state.get('schema') != 'pb2_single_frozen_demonstration_pass_v1' or state['input_identity_sha256'] != identity(groups):
        raise ValueError('BC full-game input cohort changed')
    if sorted(state['group_order']) != list(range(len(groups))) or state['PPO_effective_unique_credit'] != 0:
        raise ValueError('BC shuffled BO3 order or PPO accounting changed')
    offset, inner = state['group_offset'], state['game_offset']
    if type(offset) is not int or not 0 <= offset <= len(groups) or type(inner) is not int or inner < 0:
        raise ValueError('Malformed BC complete-game cursor')
    if offset == len(groups):
        if inner or not state['finished']:
            raise ValueError('BC endpoint cursor is incomplete')
    elif inner >= len(groups[state['group_order'][offset]]['games']) or state['finished']:
        raise ValueError('BC cursor lies outside a complete actor game boundary')
    if state['complete_training_BO3'] != offset or state['positive_optimizer_steps'] != len(state['logs']):
        raise ValueError('BC update/coverage logs and complete BO3 cursor differ')
    if sum(log['nonforced_decisions'] for log in state['logs']) != state['nonforced_exposures']:
        raise ValueError('BC exposure counter differs from genuine update logs')
    prefix = [game for i in state['group_order'][:offset] for game in groups[i]['games']]
    if offset < len(groups):
        prefix += groups[state['group_order'][offset]]['games'][:inner]
    if state['complete_actor_games'] != len(prefix) or sum(log['complete_actor_games'] for log in state['logs']) != len(prefix):
        raise ValueError('BC complete-game count differs from its exact cursor prefix')
    if sum(game['metadata']['nonforced'] for game in prefix) != state['nonforced_exposures']:
        raise ValueError('BC full input prefix and counted exposures differ')
    return state


def next_batch(state, groups, stop_after_BO3):
    validate(state, groups)
    if type(stop_after_BO3) is not int or not state['group_offset'] <= stop_after_BO3 <= len(groups):
        raise ValueError('BC stage endpoint must be a bounded complete-BO3 prefix')
    offset, inner = state['group_offset'], state['game_offset']
    batch, count, completed = [], 0, 0
    while offset < stop_after_BO3:
        gi = state['group_order'][offset]
        game = groups[gi]['games'][inner]
        batch.append({'group_index': gi, 'game_index': inner})
        count += game['metadata']['nonforced']
        inner += 1
        if inner == len(groups[gi]['games']):
            offset, inner, completed = offset + 1, 0, completed + 1
        if count >= state['target_nonforced_per_batch']:
            break
    if not batch:
        return None
    return {'games': batch, 'nonforced': count, 'complete_BO3_advanced': completed,
            'end_group_offset': offset, 'end_game_offset': inner, 'stop_after_BO3': stop_after_BO3}


def acknowledge(state, groups, chosen, metrics):
    expected = next_batch(state, groups, chosen['stop_after_BO3'])
    if chosen != expected:
        raise ValueError('BC optimizer acknowledgment skipped/repeated/split a game')
    if metrics.get('one_genuine_optimizer_step') is not True or metrics.get('PPO_effective_unique_credit') != 0:
        raise ValueError('Only a genuine supervised optimizer step advances the cursor')
    if metrics['nonforced_decisions'] != chosen['nonforced'] or metrics['complete_actor_games'] != len(chosen['games']):
        raise ValueError('Actual full-game BC optimizer input differs from its cursor')
    state['logs'].append(copy.deepcopy(metrics))
    state['positive_optimizer_steps'] += 1
    state['complete_actor_games'] += len(chosen['games'])
    state['nonforced_exposures'] += chosen['nonforced']
    state['group_offset'], state['game_offset'] = chosen['end_group_offset'], chosen['end_game_offset']
    state['complete_training_BO3'] = state['group_offset']
    state['finished'] = state['group_offset'] == len(groups)
    validate(state, groups)
