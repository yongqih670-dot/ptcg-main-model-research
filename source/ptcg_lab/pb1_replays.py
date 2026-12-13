"""Offline public replay interpretation; never pretend to replay its engine."""
import copy
import gzip
import hashlib
import json
from collections import Counter
from .agents import validate_action
from .replay_data import actor_observation


def source_episode_id(path):
    """Read the official source ID without scanning action/result data again."""
    decoder = json.JSONDecoder()
    with gzip.open(path, 'rt', encoding='utf-8') as stream:
        prefix = ''
        for _ in range(64):
            prefix += stream.read(4096)
            try:
                position = len(prefix)-len(prefix.lstrip())
                if prefix[position] != '{':
                    raise ValueError('Official replay must be a JSON object')
                position += 1
                while True:
                    while prefix[position].isspace() or prefix[position] == ',':
                        position += 1
                    key, position = decoder.raw_decode(prefix, position)
                    while prefix[position].isspace():
                        position += 1
                    if prefix[position] != ':':
                        raise ValueError('Invalid public replay top-level key')
                    position += 1
                    while prefix[position].isspace():
                        position += 1
                    if key == 'steps':
                        break
                    value, position = decoder.raw_decode(prefix, position)
                    if key == 'info':
                        return value['EpisodeId']
            except (IndexError, json.JSONDecodeError):
                continue
            break
    # Some older publishers may put info after steps. The normal header path
    # stays bounded; a rare fallback still reads only this verified source.
    with gzip.open(path, 'rt', encoding='utf-8') as stream:
        return json.load(stream)['info']['EpisodeId']


def trajectory_digest(records):
    """Identify a complete visible BO3 independently of publisher episode IDs."""
    digest = hashlib.sha256()
    for record in records:
        # Group/decision IDs, cached fingerprints, names and publisher fields
        # identify a source, not a different demonstration. Retain seat, game,
        # order, own deck, complete visible observation and actual action.
        value = [record['seat'], record['round'], record['step'],
                 sorted(record['own_deck']), record['observation'], record['action']]
        raw = json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()
        digest.update(len(raw).to_bytes(8, 'big'))
        digest.update(raw)
    return digest.hexdigest()


def extract_public_episode(episode, group_id):
    if episode.get('name') != 'cabt' or episode.get('configuration', {}).get('bo') != 3:
        raise ValueError('Require identified CABT BO3')
    if episode.get('statuses') != ['DONE', 'DONE']:
        raise ValueError('Require normally completed full series')
    records, decks, contexts = [], {}, Counter()
    steps = episode['steps']
    for step_id, step in enumerate(steps[:-1]):
        if len(step) != 2:
            raise ValueError('Two acting-seat records required')
        for seat, item in enumerate(step):
            if item.get('status') != 'ACTIVE':
                continue
            obs = item['observation']
            action = steps[step_id + 1][seat]['action']
            # Official cabt.py unwraps precisely this payload. Score/value
            # diagnostics are neither targets nor actor features.
            if isinstance(action, dict):
                action = action['action']
            validate_action(obs, action)
            if obs.get('select') is None:
                if seat in decks and decks[seat] != action:
                    raise ValueError('Deck changed inside series')
                decks[seat] = list(action)
                continue
            if seat not in decks or obs['current']['yourIndex'] != seat:
                raise ValueError('Missing own deck or acting-seat mismatch')
            if not isinstance(obs['current']['round'], int):
                raise ValueError('Missing game identity')
            opponent = obs['current']['players'][1 - seat]
            # Face-down opponents' hand/prize IDs cannot enter actor rows.
            if any(card is not None and card != 0 for key in ('hand', 'prize') for card in (opponent.get(key) or [])):
                raise ValueError('Opponent hidden card identities exposed')
            visible = actor_observation(obs)
            fingerprint = hashlib.sha256(json.dumps(visible, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
            contexts[str(obs['select']['context'])] += 1
            records.append({'group_id': group_id, 'decision_id': f'{group_id}:{step_id}:{seat}', 'step': step_id, 'seat': seat, 'round': obs['current']['round'], 'own_deck': decks[seat], 'observation': visible, 'action': list(action), 'observation_sha256': fingerprint, 'context': obs['select']['context']})
    if set(decks) != {0, 1}:
        raise ValueError('Both submitted decks required')
    rounds = sorted({r['round'] for r in records})
    if not rounds or len(rounds) not in (2, 3):
        raise ValueError('Incomplete or unidentified BO3 game lifecycle')
    return records, {'group_id': group_id, 'decision_count': len(records), 'contexts': dict(contexts), 'own_decks': decks, 'rounds': rounds, 'original_configuration_version': episode.get('configuration', {}).get('version'), 'module_version': episode.get('module_version'), 'interpretation': 'source observation/options and next acting-seat action; no new-engine replay claim'}


def poison_excluded_fields(episode):
    poisoned = copy.deepcopy(episode)
    poisoned['rewards'] = ['POISON', 'POISON']
    for step in poisoned['steps']:
        for item in step:
            item['visualize'] = {'private_truth': 'POISON'}
            if isinstance(item.get('observation'), dict):
                item['observation']['search_begin_input'] = 'POISON'
                item['observation']['future_reward'] = 'POISON'
    return poisoned
