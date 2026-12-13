"""Direct-only official replay expansion; no scientific training or evaluation."""
import argparse
import collections
import csv
import gc
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import sys
import time
import zipfile

ROOT = Path(__file__).resolve().parents[4]
TASK = Path(__file__).resolve().parent
PREVIOUS = ROOT / 'research/autonomy/proposals/high-score-replays-20261116'
sys.path.insert(0, str(PREVIOUS))
sys.path.insert(0, str(ROOT))
import acquire as support

support.TASK = TASK
START = time.monotonic()
DEADLINE = START + 7200
support.DEADLINE = DEADLINE
read, save, digest, now = support.read, support.save, support.digest, support.now


def reference(path):
    return {'path': path.relative_to(ROOT).as_posix(), 'sha256': digest(path)}


def existing_ids():
    ids = set()
    for folder in ('research/public_sources/PB1/replays',
                   'research/autonomy/proposals/PB2-coverage-expansion-20261111/replays'):
        ids.update(p.name.split('.')[0] for p in (ROOT / folder).glob('[0-9]*.json.gz'))
    plan = read(PREVIOUS / 'BULK_FROZEN_MANIFEST.json')
    ids.update(row['episode_id'] for package in plan['packages'] for row in package['episodes'])
    ids.update(read(PREVIOUS / 'DOWNLOAD_ACCOUNTING.json')['completed'])
    return ids


def plan():
    target = TASK / 'FROZEN_MANIFEST.json'
    if target.exists():
        return read(target)
    from kagglesdk.datasets.types.dataset_api_service import ApiListDatasetsRequest, DatasetSortBy
    from kagglesdk.competitions.types.competition_api_service import ApiGetLeaderboardRequest
    with support.client() as c:
        req = ApiGetLeaderboardRequest()
        req.competition_name = 'the-pokemon-company-ptcg-ai-battle-challenge-playground'
        req.page_size = 100
        req.override_public = True
        response = c.competitions.competition_api_client.get_leaderboard(req)
        board = type(response).to_dict(response)
        for rank, row in enumerate(board['submissions'], 1):
            row['snapshot_rank'] = rank
        save(TASK / 'PUBLIC_TOP100.json', {'at': now(), 'public_only': True, **board})
        req = ApiListDatasetsRequest()
        req.search = 'PTCG AI Battle Challenge Playground Episodes'
        req.user = 'kaggle'
        req.page_size = 100
        req.sort_by = DatasetSortBy.DATASET_SORT_BY_UPDATED
        response = c.datasets.dataset_api_client.list_datasets(req)
        listing = type(response).to_dict(response)
        save(TASK / 'OFFICIAL_DATASETS.json', {'at': now(), **listing})
        old_ids = existing_ids()
        old_dates = {p['date'] for p in read(PREVIOUS / 'BULK_FROZEN_MANIFEST.json')['packages']}
        sources = []
        for row in listing['datasets']:
            source = row.get('ref', '')
            if not source.startswith(support.PREFIX):
                continue
            day = source[-10:]
            try:
                __import__('datetime').date.fromisoformat(day)
            except ValueError:
                continue
            if day not in old_dates:
                sources.append({'source': source, 'date': day,
                                'dataset_version': row['currentVersionNumber'],
                                'listed_dataset_bytes': row['totalBytes']})
        sources.sort(key=lambda r: r['date'], reverse=True)
        packages, current_ids, alternatives = [], set(), []
        for source in sources[:10]:
            path = TASK / 'catalog' / (source['date'] + '-manifest.csv')
            path.parent.mkdir(exist_ok=True)
            cached = PREVIOUS / 'catalog' / path.name
            if cached.exists() and source['dataset_version'] == 1:
                path.write_bytes(cached.read_bytes())
            else:
                with support.official_file(c, source['source'], source['dataset_version'], 'manifest.csv') as r:
                    r.raise_for_status()
                    raw = r.content
                    assert len(raw) < 16*2**20
                    path.write_bytes(raw)
            rows = list(csv.DictReader(io.StringIO(path.read_text(encoding='utf-8-sig'))))
            wanted = [r for r in rows if r['episode_id'] not in old_ids | current_ids]
            packages.append({**source, 'episodes': rows, 'new_source_ids': [r['episode_id'] for r in wanted],
                'expected_sources': len(rows), 'new_unique_sources': len(wanted),
                'expected_original_bytes': sum(int(r['size_bytes']) for r in rows),
                'manifest': reference(path)})
            current_ids.update(r['episode_id'] for r in wanted)
            alternatives.append((abs(len(current_ids)-10000), len(packages), len(current_ids)))
            if len(current_ids) >= 10000:
                break
        distance, count, unique = min(alternatives)
        packages = packages[:count]
        assert 8500 <= unique <= 11500
        baseline = read(ROOT / 'research/autonomy/state.json')['budget_used']['raw_replay_download_gib']
        raw = sum(p['expected_original_bytes'] for p in packages)
        required = baseline + raw/2**30*1.3
        cap = max(128, int(__import__('math').ceil(required/64))*64)
        frozen = {'at': now(), 'target_approximately_new_unique_BO3': 10000,
            'selected_new_unique_sources': unique, 'previous_unique_sources': len(old_ids),
            'package_source_files_including_existing_duplicates': sum(p['expected_sources'] for p in packages),
            'packages': packages, 'full_original_bytes': raw, 'baseline_raw_GiB': baseline,
            'measured_need_plus30pct_cumulative_raw_GiB': required,
            'new_cumulative_raw_budget_GiB': cap, 'direct_only': True,
            'selection': 'Newest not-fully-downloaded official days; choose package prefix closest to10000 new IDs; all source raw sizes charged',
            'existing_episode_IDs_excluded_from_new_corpus': True,
            'no_result_or_winrate_based_selection': True, 'scientific_training_admitted': False,
            'old_frozen_science_unchanged': True, 'fresh_holdout_protocol_required_before_retraining': True,
            'transport_helper': reference(PREVIOUS / 'acquire.py')}
        save(target, frozen)
        print(json.dumps({k: v for k, v in frozen.items() if k != 'packages'}), flush=True)
        return frozen


def activate_budget(frozen):
    activated = TASK / 'BUDGET_ACTIVATED.json'
    if activated.exists():
        return read(activated)
    policy_path = ROOT / 'research/autonomy/policy.json'
    before = policy_path.read_bytes()
    policy = json.loads(before)
    cap = frozen['new_cumulative_raw_budget_GiB']
    assert policy['budget']['raw_replay_download_gib_max'] == 128
    authority_path = ROOT / 'research/autonomy/authorizations/public-replay-plus10000-20261116.json'
    assert not authority_path.exists()
    authority = {'at': now(), 'source': 'direct human instruction in this side conversation',
        'verbatim_instruction': '再多下载一些，预算给够，再下载1万场左右吧，依旧走直连',
        'previous_cumulative_raw_GiB': 128, 'new_cumulative_raw_GiB': cap,
        'numeric_basis': 'Current actual cumulative raw + actual official package original sizes*1.30, rounded up to64GiB',
        'frozen_manifest': reference(TASK / 'FROZEN_MANIFEST.json'),
        'scope': 'Additional approximately10000 official replay sources only; no scientific training or evaluation launch',
        'direct_only': True, 'all_GPU_CPU_limits_final_reserves_and_storage_limits_unchanged': True,
        'main_scientific_controller_preserved': True}
    save(authority_path, authority)
    (TASK / 'POLICY_BEFORE.json').write_bytes(before)
    policy['budget']['raw_replay_download_gib_max'] = cap
    policy.setdefault('forward_authorizations', {})['public_replay_plus10000_20261116'] = reference(authority_path)
    assert policy_path.read_bytes() == before
    save(policy_path, policy)
    result = {'at': now(), 'authority': reference(authority_path),
              'previous': 128, 'current': cap, 'only_raw_download_budget_and_authority_reference_changed': True}
    save(activated, result)
    return result


def download(frozen):
    path = TASK / 'DOWNLOAD_ACCOUNTING.json'
    ledger = read(path) if path.exists() else {'at': now(), 'manifest': reference(TASK / 'FROZEN_MANIFEST.json'),
        'raw_bytes_charged': 0, 'attempts': [], 'completed': {}, 'direct_only': True,
        'accounting_status': 'pending_terminal_reconciliation'}
    folder = TASK / 'official-packages'
    folder.mkdir(exist_ok=True)
    with support.client() as c:
        for package in frozen['packages']:
            day = package['date']
            if day in ledger['completed']:
                continue
            expected = package['expected_original_bytes']
            used = read(ROOT / 'research/autonomy/state.json')['budget_used']['raw_replay_download_gib']
            assert used*2**30 + ledger['raw_bytes_charged']+expected <= frozen['new_cumulative_raw_budget_GiB']*2**30
            assert shutil.disk_usage(ROOT).free > 20*2**30 + 2*package['listed_dataset_bytes']
            attempt = 1+sum(r['date'] == day for r in ledger['attempts'])
            assert attempt <= 3
            partial = folder / (day+f'.attempt{attempt:02}.partial.zip')
            final = folder / (day+'.zip')
            row = {'date': day, 'attempt': attempt, 'at': now(), 'raw_bytes_charged': expected,
                   'actual_payload_bytes': 0, 'status': 'started'}
            ledger['attempts'].append(row)
            ledger['raw_bytes_charged'] += expected
            save(path, ledger)
            received, h, last = 0, hashlib.sha256(), time.monotonic()
            try:
                with support.official_file(c, package['source'], package['dataset_version'], None, raw=False) as r:
                    r.raise_for_status()
                    content_length = int(r.headers.get('Content-Length', 0))
                    with partial.open('xb') as f:
                        for block in r.iter_content(1024*1024):
                            if time.monotonic() >= DEADLINE-60:
                                raise TimeoutError('Finite download deadline')
                            received += len(block)
                            assert received <= package['listed_dataset_bytes']*2+16*2**20
                            h.update(block)
                            f.write(block)
                            if time.monotonic()-last >= 10:
                                row.update(actual_payload_bytes=received)
                                save(path, ledger)
                                print(json.dumps({'downloading_date': day, 'received_MiB': round(received/2**20, 1)}), flush=True)
                                last = time.monotonic()
                        f.flush()
                        os.fsync(f.fileno())
                    if content_length:
                        assert received == content_length
                with zipfile.ZipFile(partial) as z:
                    entries = {Path(v.filename).stem: v for v in z.infolist()
                               if v.filename.endswith('.json') and Path(v.filename).stem.isdigit()}
                    assert set(entries) == {r['episode_id'] for r in package['episodes']}
                    for source in package['episodes']:
                        assert entries[source['episode_id']].file_size == int(source['size_bytes'])
                os.replace(partial, final)
                row.update(status='complete', actual_payload_bytes=received, finished_at=now())
                ledger['completed'][day] = {'date': day, 'source': package['source'],
                    'path': final.relative_to(ROOT).as_posix(), 'sha256': h.hexdigest(), 'bytes': received,
                    'manifest_entries_and_sizes_verified': True, 'source_files': package['expected_sources']}
                save(path, ledger)
                print(json.dumps({'archive_complete': day, 'new_unique_sources': package['new_unique_sources'],
                                  'actual_payload_MiB': received/2**20}), flush=True)
            except Exception as exc:
                response = getattr(exc, 'response', None)
                row.update(status='failed', actual_payload_bytes=received, error_type=type(exc).__name__,
                           http_status=getattr(response, 'status_code', None), finished_at=now())
                save(path, ledger)
                raise
    ledger.update(at=now(), complete=len(ledger['completed']) == len(frozen['packages']), GPU_seconds=0,
                  new_scientific_raw=0)
    save(path, ledger)
    return ledger


def scan(frozen):
    from ptcg_lab.agents import validate_action
    ledger = read(TASK / 'DOWNLOAD_ACCOUNTING.json')
    assert ledger['complete']
    target = TASK / 'SOURCE_QUALITY_INDEX.json'
    rows = read(target)['rows'] if target.exists() else []
    done = {r['episode_id'] for r in rows}
    seen = {r['step_payload_sha256']: r['episode_id'] for r in rows if r.get('step_payload_sha256')}
    ranking = {r['teamName']: r['snapshot_rank'] for r in read(TASK / 'PUBLIC_TOP100.json')['submissions']}
    protected = set(read(PREVIOUS / 'PROTECTED_PARTITIONS.json')['display_name_proxies'])

    def publish():
        good = [r for r in rows if r.get('normal_complete_BO3') and not r.get('duplicate_of_episode_id')]
        result = {'at': now(), 'complete': len(rows) == frozen['selected_new_unique_sources'],
            'target_new_sources': frozen['selected_new_unique_sources'], 'processed': len(rows),
            'normal_unique_BO3': len(good), 'invalid_retained': sum(not r.get('normal_complete_BO3') for r in rows),
            'duplicate_step_payloads_retained': sum(bool(r.get('duplicate_of_episode_id')) for r in rows),
            'both_names_in_current_public_top100': sum(len(r.get('public_rank_matches', [])) == 2 for r in good),
            'at_least_one_name_in_current_public_top100': sum(bool(r.get('public_rank_matches')) for r in good),
            'ranked_training_candidates': sum(bool(r.get('public_rank_matches')) for r in good),
            'unique_public_teacher_names': len({n for r in good for n in r['public_teacher_names']}),
            'legal_actor_decisions': sum(r['legal_actor_decisions'] for r in good),
            'old_validation_or_test_teacher_name_overlap': sum(bool(r['old_protected_teacher_name_overlap']) for r in good),
            'source_versions': dict(collections.Counter(str(r.get('module_version')) for r in good)),
            'scientific_training_admitted': False, 'fresh_holdout_protocol_required_before_retraining': True,
            'ranking_match_is_public_team_name_proxy_not_certified_account_identity': True,
            'deduplication': 'Official episode IDs excluded across all previous sources; canonical whole-step payload hashes deduplicated within this batch',
            'no_outcome_based_selection_or_winner_only_filtering': True, 'rows': rows}
        save(target, result)
        return result

    try:
        for package in frozen['packages']:
            source = ledger['completed'][package['date']]
            archive_path = ROOT / source['path']
            assert digest(archive_path) == source['sha256']
            wanted = set(package['new_source_ids'])
            metadata = {r['episode_id']: r for r in package['episodes']}
            with zipfile.ZipFile(archive_path) as z:
                members = {Path(v.filename).stem: v for v in z.infolist()
                           if v.filename.endswith('.json') and Path(v.filename).stem.isdigit()}
                order = sorted(wanted, key=lambda eid: (-float(metadata[eid]['min_score']), eid))
                for eid in order:
                    if eid in done:
                        continue
                    if time.monotonic() >= DEADLINE-60:
                        return publish()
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
                    rows.append(entry)
                    done.add(eid)
                    if len(rows) % 50 == 0:
                        result = publish()
                        print(json.dumps({k: result[k] for k in ('processed', 'target_new_sources', 'normal_unique_BO3',
                            'invalid_retained', 'at_least_one_name_in_current_public_top100')}), flush=True)
                    gc.collect()
    finally:
        result = publish()
        print(json.dumps({k: v for k, v in result.items() if k != 'rows'}), flush=True)
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--stage', choices=['plan', 'download', 'scan'], required=True)
    args = parser.parse_args()
    removed = support.direct_transport()
    import psutil
    process = psutil.Process()
    process.cpu_affinity(process.cpu_affinity()[:1])
    if os.name == 'nt':
        process.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    try:
        frozen = plan()
        if args.stage == 'plan':
            activate_budget(frozen)
        else:
            assert read(ROOT / 'research/autonomy/policy.json')['budget']['raw_replay_download_gib_max'] == frozen['new_cumulative_raw_budget_GiB']
            if args.stage == 'download':
                download(frozen)
            else:
                scan(frozen)
    finally:
        save(TASK / ('COST_'+args.stage+'_'+time.strftime('%Y%m%dT%H%M%S')+'.json'), {
            'at': now(), 'stage': args.stage, 'CPU_job_wall_seconds': time.monotonic()-START,
            'actual_process_CPU_seconds': sum(process.cpu_times()[:2]), 'GPU_seconds': 0,
            'new_scientific_raw': 0, 'direct_only': True, 'removed_proxy_variable_names': removed,
            'accounting_status': 'pending_terminal_reconciliation'})


if __name__ == '__main__':
    main()
