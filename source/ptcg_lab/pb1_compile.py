"""Compile registered whole BO3 shards without selecting teachers or outcomes."""
from collections import Counter
import gzip
import json
import os
import shutil
from pathlib import Path
import time
from .io import atomic_json, read_json, sha256, utcnow
from .pb1_bc_data import verified_series_games, compile_game, write_lossless_game
from .pb1_data_contract import validate_manifest, deck_digest
from .pb1_replays import trajectory_digest
from .pb1_supervision import class_key_encoder
from .token_features import TokenFeatures


def run(root, config, output):
    root, output = Path(root).resolve(), Path(output).resolve()
    ref = config['frozen_supervision_manifest']
    if sha256(root / ref['path']) != ref['sha256']:
        raise ValueError('Supervised split/selection manifest changed')
    manifest = read_json(root / ref['path'])
    contract = validate_manifest(root, manifest)
    roles = set(config['partitions'])
    if not roles or not roles.issubset({'train', 'validation'}):
        raise ValueError('Training compiler cannot inspect the reserved test')
    requested = set(config['episode_ids'])
    groups = [g for g in manifest['groups'] if g['episode_id'] in requested]
    if len(requested) != len(config['episode_ids']) or {g['episode_id'] for g in groups} != requested:
        raise ValueError('A fixed compile shard must reference complete registered BO3s')
    if any(g['partition'] not in roles for g in groups):
        raise ValueError('Compile shard crosses its registered partition roles')
    if not requested or (output / 'dataset-index.json').exists():
        raise ValueError('Empty or already finalized compile shard')
    deadline = float(os.environ['PTCG_PB1_DEADLINE'])
    ceiling = int(config['compressed_output_bytes_max'])
    if not 0 < ceiling <= 4*2**30:
        raise ValueError('Compile shard output must have a bounded local envelope')
    snapshot = output / 'source/feature_bundle'
    source_root = Path(__file__).resolve().parents[1]
    if source_root != output / 'source' or not snapshot.is_dir():
        raise ValueError('Compilation must use its immutable delivered encoder/helper snapshot')
    prefix = manifest['feature_bundle'].rstrip('/') + '/'
    for encoder_ref in manifest['encoder_files']:
        if encoder_ref['path'].startswith(prefix):
            path = snapshot / encoder_ref['path'][len(prefix):]
        elif encoder_ref['path'].startswith('ptcg_lab/'):
            path = source_root / encoder_ref['path']
        else:
            raise ValueError('An encoder dependency has no immutable compile snapshot')
        if sha256(path) != encoder_ref['sha256']:
            raise ValueError('Actual delivered compile encoder/helper differs from the frozen source')
    features = TokenFeatures(snapshot)
    instrumented = class_key_encoder(features.encode)
    index, totals, contexts, completed = [], Counter(), Counter(), []
    started = time.monotonic()
    for group in groups:
        if time.time() > deadline - 60:
            raise TimeoutError('Compile shard reached its closing reserve')
        source = root / group['actor_audit_path']
        games = verified_series_games(source, group['actor_audit_sha256'])
        with gzip.open(source, 'rt', encoding='utf-8') as stream:
            records = [json.loads(line) for line in stream]
        if trajectory_digest(records) != group['visible_BO3_trajectory_sha256'] or any(r['group_id'] != 'PB1/' + group['episode_id'] for r in records):
            raise ValueError('Complete visible trajectory identity changed')
        eligible = set(group['eligible_seats'])
        if {seat for seat, _ in games}.intersection(eligible) != eligible:
            raise ValueError('An eligible teacher is absent from the complete source BO3')
        for (seat, game), game_records in sorted(games.items()):
            if seat not in eligible:
                continue
            if deck_digest(game_records[0]['own_deck']) not in manifest['supervision_allowed_deck_sha256']:
                raise ValueError('Compiler cannot substitute another teacher deck')
            arrays, metadata = compile_game(game_records, features, instrumented)
            if arrays is None:
                raise ValueError('A wholly forced actor game needs explicit corpus review')
            if shutil.disk_usage(root).free - sum(v.nbytes for v in arrays.values()) - 256*2**20 < 20*2**30:
                raise ValueError('Compilation must preserve the physical20GiB reserve')
            metadata.update(partition=group['partition'], teacher_identity=group['teacher_identity'][str(seat)],
                            source_actor_audit_sha256=group['actor_audit_sha256'],
                            source_visible_BO3_trajectory_sha256=group['visible_BO3_trajectory_sha256'])
            relative = Path('games') / group['partition'] / f"{group['episode_id']}-s{seat}-g{game}.npz"
            receipt = write_lossless_game(output / relative, arrays, metadata)
            receipt['path'] = relative.as_posix()
            index.append({'arrays': receipt, 'metadata': metadata})
            totals.update({key: metadata[key] for key in ('nonforced', 'forced', 'conditional_steps', 'source_visible_decisions', 'remapped_picks')})
            totals['compressed_bytes'] += receipt['bytes']
            contexts.update(map(str, arrays['contexts'].tolist()))
            if totals['compressed_bytes'] > ceiling:
                raise ValueError('Compile output exceeded its registered byte envelope')
        completed.append(group['episode_id'])
        atomic_json(output / 'compile-progress.json', {'at': utcnow(), 'complete_BO3': len(completed),
                    'complete_actor_games': len(index), 'totals': dict(totals)})
    atomic_json(output / 'dataset-index.json', {'schema': 'pb1_lossless_complete_game_shard_v1', 'at': utcnow(),
                'frozen_supervision_manifest': ref, 'contract': contract, 'complete_BO3_ids': completed,
                'games': index, 'totals': dict(totals), 'contexts': dict(contexts),
                'PPO_effective_unique_credit': 0, 'test_rows_opened': False})
    result = {'at': utcnow(), 'complete': True, 'complete_BO3': len(completed), 'complete_actor_games': len(index),
              'totals': dict(totals), 'dataset_index_sha256': sha256(output / 'dataset-index.json'),
              'wall_seconds': time.monotonic()-started, 'test_rows_opened': False, 'model_or_optimizer_steps': 0}
    atomic_json(output / 'metrics.json', result)
    return result
