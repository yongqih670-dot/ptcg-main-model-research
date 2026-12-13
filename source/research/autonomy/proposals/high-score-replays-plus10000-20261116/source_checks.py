"""Pure source checks copied from the accepted sequential data scanner."""
import hashlib
import json
from pathlib import Path
import time
import zipfile

RANKING = {}
PROTECTED = set()
ARCHIVES = {}

def initialize(ranking, protected, cpu_indices=None):
    global RANKING, PROTECTED
    RANKING = ranking
    PROTECTED = set(protected)
    if cpu_indices:
        import multiprocessing, psutil, os
        p = psutil.Process()
        identity = multiprocessing.current_process()._identity
        position = ((identity[-1]-1) if identity else 0) % len(cpu_indices)
        p.cpu_affinity([cpu_indices[position]])
        if os.name == 'nt':
            p.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)

def inspect_source(task):
    from ptcg_lab.agents import validate_action
    began = time.process_time()
    package, source, metadata_row, member = task
    eid = metadata_row['episode_id']
    metadata = {eid: metadata_row}
    ranking, protected, seen = RANKING, PROTECTED, {}
    path = source['path']
    if path not in ARCHIVES:
        import expand
        ARCHIVES[path] = zipfile.ZipFile(expand.ROOT/path)
    z = ARCHIVES[path]
    members = {eid: z.getinfo(member)}
    entry = {'episode_id': eid, 'normal_complete_BO3': False,
        'source': package['source'], 'date': package['date'], 'dataset_version': package['dataset_version'],
        'storage_kind': 'official_zip_member', 'path': source['path'], 'archive_sha256': source['sha256'],
        'archive_member': members[eid].filename, 'min_score': float(metadata[eid]['min_score']),
        'avg_score': float(metadata[eid]['avg_score'])}
    try:
        raw = z.read(members[eid])  # ZipFile verifies the member CRC.
        assert len(raw) == int(metadata[eid]['size_bytes'])
        entry.update(raw_sha256=hashlib.sha256(raw).hexdigest(), raw_bytes=len(raw))
        episode = json.loads(raw)
        del raw
        assert str(episode['info']['EpisodeId']) == eid
        assert episode.get('name') == 'cabt' and episode['configuration']['bo'] == 3
        if episode.get('statuses') != ['DONE', 'DONE']:
            raise ValueError('Series did not finish normally')
        steps, decks, rounds, decisions = episode['steps'], {}, set(), 0
        for step_id, step in enumerate(steps[:-1]):
            assert len(step) == 2
            for seat, item in enumerate(step):
                if item.get('status') != 'ACTIVE':
                    continue
                obs = item['observation']
                action = steps[step_id+1][seat]['action']
                if isinstance(action, dict):
                    action = action['action']
                validate_action(obs, action)
                if obs.get('select') is None:
                    assert seat not in decks or decks[seat] == action
                    decks[seat] = list(action)
                    continue
                assert seat in decks and obs['current']['yourIndex'] == seat
                opponent = obs['current']['players'][1-seat]
                assert not any(card is not None and card != 0 for key in ('hand', 'prize')
                               for card in (opponent.get(key) or []))
                rounds.add(obs['current']['round'])
                decisions += 1
        assert set(decks) == {0, 1} and len(rounds) in (2, 3)
        step_hash = hashlib.sha256(json.dumps(steps, sort_keys=True, separators=(',', ':'),
                                            ensure_ascii=False).encode()).hexdigest()
        duplicate = seen.get(step_hash)
        seen.setdefault(step_hash, eid)
        teachers = [r['Name'] for r in episode['info']['Agents']]
        matches = [{'name': n, 'snapshot_rank': ranking[n]} for n in teachers if n in ranking]
        entry.update(normal_complete_BO3=True, step_payload_sha256=step_hash,
            duplicate_of_episode_id=duplicate, public_teacher_names=teachers, public_rank_matches=matches,
            old_protected_teacher_name_overlap=[n for n in teachers if n in protected],
            legal_actor_decisions=decisions, rounds=sorted(rounds), module_version=episode.get('module_version'),
            own_deck_hashes={str(s): hashlib.sha256(json.dumps(sorted(d)).encode()).hexdigest() for s, d in decks.items()},
            all_source_actor_actions_checked_legal=True, source_opponent_hidden_cards_not_exposed=True,
            future_ranked_training_candidate=not duplicate and bool(matches))
        del episode, steps
    except Exception as exc:
        entry.update(error_type=type(exc).__name__, error=str(exc)[:200], original_retained=True)
    entry['_worker_CPU_seconds'] = time.process_time()-began
    return entry
