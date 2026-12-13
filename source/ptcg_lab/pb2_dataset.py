"""Join immutable compiled shards into one frozen lossless training index."""
from pathlib import Path
from .io import read_json, sha256
from .pb2_data_contract import validate_manifest, deck_digest


def assemble(root, frozen_manifest, shard_refs, *, supervision_decks=None):
    root = Path(root).resolve()
    if sha256(root / frozen_manifest['path']) != frozen_manifest['sha256']:
        raise ValueError('Supervised source split/teacher/deck manifest changed')
    manifest = read_json(root / frozen_manifest['path'])
    allowed_view = set(supervision_decks or manifest['supervision_allowed_deck_sha256'])
    if not allowed_view or not allowed_view.issubset(manifest['supervision_allowed_deck_sha256']):
        raise ValueError('A supervised view may only use its frozen eligible exact deck lists')
    contract = validate_manifest(root, manifest)
    expected = {g['episode_id']: g for g in manifest['groups'] if g['partition'] in ('train', 'validation')}
    audit = {g['episode_id']: g for g in read_json(root / manifest['audit_series']['path'])['series']}
    entries, group_ids, source_map, receipts = {}, set(), {}, []
    for ref in shard_refs:
        folder = (root / ref['path']).parent
        if sha256(root / ref['path']) != ref['sha256']:
            raise ValueError('Compiled dataset shard index changed')
        index = read_json(root / ref['path'])
        if index.get('metadata_binding_correction'):
            correction = index['metadata_binding_correction']
            original = correction['original_index']
            original_path = root/original['path']
            config_path = root/correction['original_input_config']['path']
            source_path = root/correction['original_compiler_source']['path']
            if (sha256(original_path) != original['sha256']
                    or sha256(config_path) != correction['original_input_config']['sha256']
                    or sha256(source_path) != correction['original_compiler_source']['sha256']):
                raise ValueError('Original compile-index correction provenance changed')
            old = read_json(original_path)
            if (read_json(config_path)['frozen_supervision_manifest'] != frozen_manifest
                    or index != {**old, 'frozen_supervision_manifest': frozen_manifest,
                                 'metadata_binding_correction': correction}
                    or old['frozen_supervision_manifest'] != manifest['encoder_files'][-1]):
                raise ValueError('A metadata-only binding correction changed compiled arrays or source identity')
        if (index['schema'] != 'pb2_lossless_complete_game_shard_v1'
                or index['frozen_supervision_manifest'] != frozen_manifest or index['test_rows_opened']):
            raise ValueError('A compiled shard has another source/role or opened test inputs')
        for eid in index['complete_BO3_ids']:
            if eid in group_ids or eid not in expected:
                raise ValueError('A complete BO3 repeats or is absent from the frozen selected cohort')
            group_ids.add(eid)
        for row in index['games']:
            meta, arrays = row['metadata'], row['arrays']
            eid = meta['group_id'].removeprefix('PB2/')
            if eid not in index['complete_BO3_ids']:
                raise ValueError('An actor game is detached from its source BO3')
            group = expected[eid]
            if (meta['partition'] != group['partition'] or meta['seat'] not in group['eligible_seats']
                    or deck_digest(meta['own_deck']) not in manifest['supervision_allowed_deck_sha256']
                    or meta['source_actor_audit_sha256'] != group['actor_audit_sha256']
                    or meta['source_visible_BO3_trajectory_sha256'] != group['visible_BO3_trajectory_sha256']
                    or meta['teacher_identity'] != group['teacher_identity'][str(meta['seat'])]):
                raise ValueError('Compiled actor source/teacher/own-deck/split identity differs')
            path = (folder / arrays['path']).resolve()
            if not path.is_relative_to(root) or path.is_symlink() or path.stat().st_size != arrays['bytes'] or sha256(path) != arrays['sha256']:
                raise ValueError('Compiled lossless teacher array bytes changed')
            digest = arrays['sha256']
            remote = 'inputs/pb1-supervision/' + digest + '.npz'
            source_map.setdefault(digest, {'local_path': path.relative_to(root).as_posix(), 'remote_path': remote,
                                          'sha256': digest, 'bytes': arrays['bytes']})
            entries.setdefault(eid, []).append({'arrays': {**arrays, 'path': remote}, 'metadata': meta})
        receipts.append(ref)
    if group_ids != set(expected):
        raise ValueError('Frozen train/validation cohort has missing compiled complete BO3 groups')
    groups, validation = [], []
    for eid, source in expected.items():
        games = entries.get(eid, [])
        actual = [(x['metadata']['seat'], x['metadata']['round']) for x in games]
        wanted = {(seat, rd) for seat in source['eligible_seats'] for rd in audit[eid]['rounds']}
        if set(actual) != wanted or len(actual) != len(wanted):
            raise ValueError('An eligible actor game or BO3 round was omitted or duplicated')
        games = [x for x in games if deck_digest(x['metadata']['own_deck']) in allowed_view]
        if not games:
            continue
        games.sort(key=lambda x: (x['metadata']['seat'], x['metadata']['round']))
        group = {'episode_id': eid, 'games': games}
        (groups if source['partition'] == 'train' else validation).append(group)
    groups.sort(key=lambda g: g['episode_id'])
    validation.sort(key=lambda g: g['episode_id'])
    if not groups or not validation:
        raise ValueError('Each supervised policy view needs train and isolated validation BO3s')
    used = {x['arrays']['sha256'] for g in groups + validation for x in g['games']}
    result = {'schema': 'pb2_frozen_training_dataset_v1', 'frozen_supervision_manifest': frozen_manifest,
              'compiled_shard_receipts': receipts, 'contract': contract, 'train_groups': groups,
              'supervision_exact_deck_filter': sorted(allowed_view),
              'validation_groups': validation, 'test_rows_included': False, 'PPO_effective_unique_credit': 0,
              'train_complete_BO3': len(groups), 'validation_complete_BO3': len(validation),
              'train_nonforced_decisions': sum(x['metadata']['nonforced'] for g in groups for x in g['games']),
              'maximum_complete_actor_game_nonforced': max(x['metadata']['nonforced'] for g in groups for x in g['games'])}
    return result, [row for key, row in source_map.items() if key in used]


def load_index(control_root, ref):
    root = Path(control_root).resolve()
    path = (root / ref['path']).resolve()
    if not path.is_relative_to(root) or path.is_symlink() or sha256(path) != ref['sha256']:
        raise ValueError('Delivered lossless supervised dataset index changed')
    value = read_json(path)
    if (value.get('schema') != 'pb2_frozen_training_dataset_v1' or value['test_rows_included']
            or value['PPO_effective_unique_credit'] != 0 or not value['contract']['whole_BO3_isolation']
            or not value['contract']['actor_only']):
        raise ValueError('Delivered supervised partition/input contract differs')
    for group in value['train_groups'] + value['validation_groups']:
        for game in group['games']:
            name = (root / game['arrays']['path']).resolve()
            if not name.is_relative_to(root) or name.is_symlink():
                raise ValueError('A teacher input escaped its controlled input directory')
    return value
