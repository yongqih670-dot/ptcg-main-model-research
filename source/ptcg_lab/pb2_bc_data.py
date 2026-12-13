"""Lossless complete-game supervised rows; no PPO credit or hidden targets."""
from collections import defaultdict
import gzip
import hashlib
import json
import os
from pathlib import Path
import uuid
import numpy as np
from .io import sha256
from .pb2_supervision import canonical_teacher_decision
from .replay_data import actor_observation


def verified_series_games(path, expected_sha256):
    if sha256(path) != expected_sha256:
        raise ValueError('Audited actor-only BO3 changed')
    with gzip.open(path, 'rt', encoding='utf-8') as stream:
        records = [json.loads(line) for line in stream]
    if len({r['group_id'] for r in records}) != 1 or len({r['decision_id'] for r in records}) != len(records):
        raise ValueError('Mixed or duplicated BO3 source')
    games = defaultdict(list)
    for record in records:
        games[(record['seat'], record['round'])].append(record)
    if len({key[1] for key in games}) not in (2, 3):
        raise ValueError('Incomplete BO3 lifecycle')
    return dict(games)


def compile_game(records, features, instrumented):
    identity = {(r['group_id'], r['seat'], r['round']) for r in records}
    if len(identity) != 1 or len({tuple(r['own_deck']) for r in records}) != 1:
        raise ValueError('Supervision must be one complete actor game and own deck')
    if any(a['step'] >= b['step'] for a, b in zip(records, records[1:])):
        raise ValueError('Teacher visible history reordered or repeated')
    tracker = features.Tracker(records[0]['own_deck'])
    forced_run = 0
    rows, mappings, targets, raw_targets, ns = [], [], [], [], []
    step_rows, decision_steps = [0], [0]
    contexts, decision_ids = [], []
    remapped, forced = 0, 0
    for record in records:
        observation = actor_observation(record['observation'])
        tracker.update(observation)
        decision = canonical_teacher_decision(features, observation, tracker, forced_run, record['action'], instrumented)
        if decision is None:
            forced_run += 1
            forced += 1
            continue
        forced_run = 0
        remapped += decision['remapped_picks']
        contexts.append(record['context'])
        decision_ids.append(record['decision_id'])
        for step in decision['steps']:
            rows.append(step['rows'])
            mappings.append(step['mapping'])
            targets.append(step['target'])
            raw_targets.append(step['teacher_raw_target'])
            ns.append(step['n'])
            step_rows.append(step_rows[-1] + len(step['rows']))
        decision_steps.append(len(targets))
    if not rows:
        return None, {'source_visible_decisions': len(records), 'forced': forced, 'nonforced': 0}
    arrays = {'X': np.concatenate(rows).astype(np.float32, copy=False), 'mapping': np.concatenate(mappings).astype(np.int32, copy=False), 'step_row_offsets': np.asarray(step_rows, dtype=np.int64), 'decision_step_offsets': np.asarray(decision_steps, dtype=np.int64), 'targets': np.asarray(targets, dtype=np.int32), 'teacher_raw_targets': np.asarray(raw_targets, dtype=np.int32), 'n_options': np.asarray(ns, dtype=np.int32), 'contexts': np.asarray(contexts, dtype=np.int32)}
    group_id, seat, game = next(iter(identity))
    metadata = {'group_id': group_id, 'seat': seat, 'round': game, 'own_deck': records[0]['own_deck'], 'decision_ids': decision_ids, 'source_visible_decisions': len(records), 'nonforced': len(contexts), 'forced': forced, 'conditional_steps': len(targets), 'overflow_rows': len(arrays['X'])-len(targets), 'remapped_picks': remapped, 'memory_clock': 'nonforced-decision, advance once per joint action', 'reset': 'each-player-each-game', 'full_game_BPTT_required': True, 'PPO_scientific_credit': 0,
                'feature_layout': {'observation_width': features.b.OBS_SIZE, 'option_width': features.b.MAX_OPTIONS, 'STOP': features.b.STOP, 'oracle': list(features.b.OFFSETS['oracle']), 'option_mask': list(features.b.OFFSETS['opt_mask'])}}
    validate_arrays(arrays, metadata)
    return arrays, metadata


def validate_arrays(arrays, metadata):
    expected = {'X', 'mapping', 'step_row_offsets', 'decision_step_offsets', 'targets', 'teacher_raw_targets', 'n_options', 'contexts'}
    if set(arrays) != expected or arrays['X'].ndim != 2 or arrays['mapping'].ndim != 2:
        raise ValueError('Unexpected supervised fields or flattened feature/mapping rows')
    integers = {'mapping': np.int32, 'step_row_offsets': np.int64, 'decision_step_offsets': np.int64,
                'targets': np.int32, 'teacher_raw_targets': np.int32, 'n_options': np.int32, 'contexts': np.int32}
    if any(arrays[key].dtype != dtype or (key != 'mapping' and arrays[key].ndim != 1) for key, dtype in integers.items()):
        raise ValueError('Supervised boundaries/indices changed representation')
    if not metadata['full_game_BPTT_required'] or metadata['reset'] != 'each-player-each-game' or metadata['PPO_scientific_credit'] != 0:
        raise ValueError('Supervised recurrent/credit contract changed')
    if len(metadata['decision_ids']) != metadata['nonforced'] or len(set(metadata['decision_ids'])) != metadata['nonforced']:
        raise ValueError('Repeated, missing or flattened nonforced decisions')
    if arrays['X'].dtype != np.float32 or not np.isfinite(arrays['X']).all():
        raise ValueError('Quantized/nonfinite supervised input')
    if arrays['mapping'].shape[0] != len(arrays['X']):
        raise ValueError('Conditional row mapping length differs')
    if len(arrays['decision_step_offsets']) != metadata['nonforced']+1 or arrays['decision_step_offsets'][0] != 0 or arrays['decision_step_offsets'][-1] != len(arrays['targets']):
        raise ValueError('Lost complete decision boundaries')
    if len(arrays['step_row_offsets']) != len(arrays['targets'])+1 or arrays['step_row_offsets'][0] != 0 or arrays['step_row_offsets'][-1] != len(arrays['X']):
        raise ValueError('Lost conditional/overflow row boundaries')
    if np.any(np.diff(arrays['step_row_offsets']) <= 0) or np.any(np.diff(arrays['decision_step_offsets']) <= 0):
        raise ValueError('Empty or repeated conditional decision')
    if np.any(arrays['targets'] < 0) or np.any(arrays['targets'] > arrays['n_options']):
        raise ValueError('Teacher label outside raw-index/STOP range')
    if len(arrays['contexts']) != metadata['nonforced'] or any(len(arrays[k]) != len(arrays['targets']) for k in ('teacher_raw_targets', 'n_options')):
        raise ValueError('Teacher conditional labels or contexts lost alignment')
    layout = metadata.get('feature_layout')
    if layout:
        if arrays['X'].shape[1] != layout['observation_width'] or arrays['mapping'].shape[1] != layout['option_width']:
            raise ValueError('Frozen inherited feature dimensions differ')
        a, b = layout['oracle']
        if arrays['X'][:, a:b].any():
            raise ValueError('Hidden identities entered compiled actor rows')
        a, b = layout['option_mask']
        stop = layout['STOP']
        for j, (target, n) in enumerate(zip(arrays['targets'], arrays['n_options'])):
            begin, end = arrays['step_row_offsets'][j:j+2]
            mapping = arrays['mapping'][begin:end]
            mask = arrays['X'][begin:end, a:b]
            if n < 1 or not np.all(mapping[:, stop] == n) or np.any(mapping < -1) or np.any(mapping > n):
                raise ValueError('Invalid complete raw-index/STOP mapping')
            raw = mapping[:, :stop].reshape(-1)
            if not np.array_equal(np.sort(raw[raw >= 0]), np.arange(n)):
                raise ValueError('A legal raw candidate was omitted or repeated')
            if not np.any(mask[mapping == target]):
                raise ValueError('Teacher class target is masked by the inherited encoder')


def logical_digest(arrays):
    digest = hashlib.sha256()
    for key in sorted(arrays):
        value = np.ascontiguousarray(arrays[key])
        digest.update(json.dumps([key, value.dtype.str, value.shape], separators=(',', ':')).encode())
        digest.update(value.tobytes())
    return digest.hexdigest()


def write_lossless_game(path, arrays, metadata):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        raise FileExistsError('Compiled teacher input is immutable')
    temporary = path.with_name(path.name+'.'+uuid.uuid4().hex+'.partial')
    with temporary.open('xb') as stream:
        np.savez_compressed(stream, **arrays)
        stream.flush()
        os.fsync(stream.fileno())
    with np.load(temporary, allow_pickle=False) as stored:
        restored = {key: stored[key] for key in stored.files}
    validate_arrays(restored, metadata)
    if logical_digest(restored) != logical_digest(arrays):
        raise ValueError('Compressed supervised input does not restore exactly')
    os.replace(temporary, path)
    return {'path': str(path), 'bytes': path.stat().st_size, 'sha256': sha256(path), 'logical_array_sha256': logical_digest(arrays), 'lossless_restore_verified': True}


def load_teacher_game(path, metadata, *, learner_revision, expected_sha256, expected_logical_sha256):
    """Evaluate teacher actions under the current learner, never old PPO logp."""
    if sha256(path) != expected_sha256:
        raise ValueError('Compiled supervised input hash changed')
    with np.load(path, allow_pickle=False) as stored:
        arrays = {key: stored[key] for key in stored.files}
    validate_arrays(arrays, metadata)
    if logical_digest(arrays) != expected_logical_sha256:
        raise ValueError('Compiled supervised array identity changed')
    decisions = []
    for i in range(metadata['nonforced']):
        steps = []
        for j in range(int(arrays['decision_step_offsets'][i]), int(arrays['decision_step_offsets'][i+1])):
            begin, end = map(int, arrays['step_row_offsets'][j:j+2])
            steps.append({'rows': arrays['X'][begin:end], 'mapping': arrays['mapping'][begin:end], 'n': int(arrays['n_options'][j]), 'target': int(arrays['targets'][j])})
        decisions.append({'steps': steps, 'series_id': metadata['group_id'], 'round': metadata['round'], 'learner_seat': metadata['seat'], 'policy_version': learner_revision, 'context': int(arrays['contexts'][i]), 'sequence_start': i == 0, 'sequence_index': i, 'terminal': i == metadata['nonforced']-1, 'source_role': 'teacher_forced_current_learner_forward_only'})
    return decisions
