"""Fail-closed split and provenance rules for selected PB2 demonstrations."""
import hashlib
import json
import re
from pathlib import Path
from .io import read_json, sha256


def deck_digest(deck):
    return hashlib.sha256(json.dumps(sorted(deck), separators=(',', ':')).encode()).hexdigest()


def observed_name_aliases(name):
    """Link literal JSON Unicode escape spellings; preserve the original name.

    This adds conservative split exclusions only. It does not turn a display
    name into a verified team/submission ID or make fuzzy identity guesses.
    """
    aliases = {name}
    current = name
    for _ in range(2):
        def decode(match):
            try:
                value = json.loads('"'+match.group()+'"')
                value.encode('utf-8', errors='strict')
                return value
            except (ValueError, UnicodeError):
                return match.group()
        updated = re.sub(r'(?:\\u[0-9a-fA-F]{4})+', decode, current)
        if updated == current:
            break
        aliases.add(updated)
        current = updated
    return sorted(aliases)


def test_reservation(root, ref):
    root = Path(root).resolve()

    def document(reference):
        path = (root / reference['path']).resolve()
        if not path.is_relative_to(root) or path.is_symlink() or sha256(path) != reference['sha256']:
            raise ValueError('Frozen test reservation/exposure evidence changed')
        return read_json(path)

    value = document(ref)
    if value.get('schema') != 'PB2_unexposed_offline_test_IDs_v1' or value.get('no_test_decks_actions_results_read_for_selection') is not True:
        raise ValueError('Offline test IDs must be frozen without inspecting their decks/actions/results')
    episodes = value['episodes']
    ids = [str(row['episode_id']) for row in episodes]
    if not ids or any(not key.isdigit() for key in ids) or len(set(ids)) != len(ids):
        raise ValueError('The untouched test must contain unique concrete public episode IDs')
    seen = set(map(str, value['prior_public_episode_ids']))
    development = document(value['development_corpus'])
    seen.update(str(row['episode_id']) for row in development['episodes'])
    for reference in value['exposed_metadata']:
        metadata = document(reference)
        records = metadata.get('episodes', [])
        for result in metadata.get('results', []):
            records += [row for rows in result['episodes_by_submission'].values() for row in rows]
        seen.update(str(row['id']) for row in records)
    if seen.intersection(ids):
        raise ValueError('A previously viewed outcome/source ID cannot enter the untouched test')
    return {'episode_ids': set(ids), 'episode_create_dates': {row['create_time'][:10] for row in episodes},
            'complete_BO3_IDs_reserved': len(ids), 'source': ref}


def teacher_components(groups):
    """Conservatively link observed name/team/submission aliases, never infer IDs."""
    parent = {}

    def find(key):
        parent.setdefault(key, key)
        if parent[key] != key:
            parent[key] = find(parent[key])
        return parent[key]

    labels = {}
    for group in groups:
        for seat in group['eligible_seats']:
            identity = group['teacher_identity'][str(seat)]
            name = identity.get('name')
            keys = ['name:' + alias for alias in observed_name_aliases(name)] if name and name != 'UNKNOWN' else []
            for field in ('verified_team_id', 'verified_submission_id'):
                if identity.get(field) is not None:
                    keys.append(field + ':' + str(identity[field]))
            if not keys:
                raise ValueError('An anonymous teacher cannot establish teacher isolation')
            root = find(keys[0])
            for key in keys[1:]:
                parent[find(key)] = root
            labels[(group['episode_id'], seat)] = keys[0]
    return {key: find(value) for key, value in labels.items()}


def validate_manifest(root, manifest):
    if manifest.get('schema') != 'pb2_supervised_complete_BO3_v1':
        raise ValueError('Unregistered supervised corpus schema')
    if manifest.get('actor_targets_only') is not True or manifest.get('whole_game_BPTT') is not True:
        raise ValueError('Actor-only full-game supervision is required')
    if manifest.get('scientific_PPO_credit') != 0:
        raise ValueError('Demonstrations cannot earn scientific PPO decision credit')
    root = Path(root).resolve()
    for ref in [manifest['audit_series'], *manifest['encoder_files']]:
        path = (root / ref['path']).resolve()
        if not path.is_relative_to(root) or path.is_symlink() or sha256(path) != ref['sha256']:
            raise ValueError('Frozen supervised input/source identity changed')
    audit = {r['episode_id']: r for r in read_json(root / manifest['audit_series']['path'])['series']}
    reserved = test_reservation(root, manifest['offline_test_reservation'])
    groups = manifest['groups']
    if not groups or len({g['episode_id'] for g in groups}) != len(groups):
        raise ValueError('An entire BO3 must occur in exactly one partition')
    if len({g['visible_BO3_trajectory_sha256'] for g in groups}) != len(groups):
        raise ValueError('Duplicated visible trajectory crosses or repeats in the corpus')
    allowed = set(manifest['supervision_allowed_deck_sha256'])
    if manifest['selected_own_deck_sha256'] not in allowed:
        raise ValueError('Chosen concrete deck is absent from registered supervision')
    partitions = {'train', 'validation', 'test'}
    dates, counts = {}, {key: 0 for key in partitions}
    labels = teacher_components(groups)
    teacher_roles = {}
    for group in groups:
        role = group['partition']
        if role not in partitions or not group['eligible_seats'] or len(set(group['eligible_seats'])) != len(group['eligible_seats']):
            raise ValueError('Invalid full-BO3 partition or actor seat list')
        original = audit[group['episode_id']]
        if (role == 'test' or group['episode_id'] in reserved['episode_ids']
                or group['episode_create_date'] in reserved['episode_create_dates']):
            raise ValueError('The untouched test IDs/dates cannot be opened in a training/validation freeze')
        if original.get('source_episode_identity_verified') is not True:
            raise ValueError('A demonstration needs official source EpisodeId/hash binding')
        for field in ('actor_audit_path', 'actor_audit_sha256', 'visible_BO3_trajectory_sha256', 'episode_create_date'):
            if group[field] != original[field]:
                raise ValueError('Frozen group differs from accepted original audit')
        if group['episode_create_date'] in dates and dates[group['episode_create_date']] != role:
            raise ValueError('Episode-create date crosses supervised partitions')
        dates[group['episode_create_date']] = role
        for seat in group['eligible_seats']:
            if type(seat) is not int or seat not in (0, 1) or original['deck_hashes'][str(seat)] not in allowed:
                raise ValueError('Teacher own deck differs from frozen eligible exact lists')
            identity = group['teacher_identity'][str(seat)]
            if identity.get('name') != original['teacher_name_proxies'][seat]:
                raise ValueError('Teacher display name differs from original source')
            submission = identity.get('verified_submission_id')
            if submission is not None and submission != original['verified_submission_ids'].get(str(seat)):
                raise ValueError('A display name cannot be promoted to a verified submission ID')
            # Current accepted audits do not yet expose verified team IDs.
            # Add them through a hash-bound public-metadata audit before use.
            if identity.get('verified_team_id') is not None and identity['verified_team_id'] != original.get('verified_team_ids', {}).get(str(seat)):
                raise ValueError('A teacher team ID requires an exact metadata match')
            component = labels[(group['episode_id'], seat)]
            if component in teacher_roles and teacher_roles[component] != role:
                raise ValueError('Observed teacher alias component crosses partitions')
            teacher_roles[component] = role
        counts[role] += 1
    if not counts['train'] or not counts['validation']:
        raise ValueError('A training and isolated validation corpus are required')
    return {'complete_BO3_by_partition': counts, 'observed_teacher_alias_components': len(teacher_roles),
            'date_isolation': True, 'teacher_alias_isolation': True,
            'offline_test_complete_BO3_IDs_reserved': reserved['complete_BO3_IDs_reserved'],
            'offline_test_reservation': manifest['offline_test_reservation'],
            'unmapped_names_remain_proxies': True, 'test_may_be_separately_reserved': counts['test'] == 0}
