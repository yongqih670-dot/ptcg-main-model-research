"""Direct-only, isolated official replay acquisition; never runs training."""
import argparse
import collections
from concurrent.futures import ThreadPoolExecutor
import csv
import datetime
import gzip
import gc
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import sys
import threading
import time
import urllib.request
import zipfile
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[4]
TASK = Path(__file__).resolve().parent
PREFIX = 'kaggle/the-pokemon-company-ptcg-ai-battle-challenge-playground-episodes-'
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True
START = time.monotonic()
DEADLINE = START + 7200
MUTEX = threading.RLock()
PACE = threading.Lock()
NEXT_REQUEST = 0.


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name('.' + path.name + '.tmp')
    with tmp.open('w', encoding='utf-8') as f:
        json.dump(value, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def digest(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def record(value):
    with MUTEX:
        with (TASK / 'direct-http.jsonl').open('a', encoding='utf-8') as f:
            f.write(json.dumps({'at': now(), **value}, ensure_ascii=False) + '\n')
            f.flush()


def direct_transport():
    removed = []
    for key in list(os.environ):
        if key.lower() in ('http_proxy', 'https_proxy', 'all_proxy'):
            removed.append(key)
            os.environ.pop(key, None)
    os.environ['NO_PROXY'] = '*'
    os.environ['no_proxy'] = '*'
    urllib.request.install_opener(urllib.request.build_opener(urllib.request.ProxyHandler({})))
    import requests
    old_init, old_send = requests.Session.__init__, requests.Session.send

    def initialize(self, *args, **kwargs):
        old_init(self, *args, **kwargs)
        self.trust_env = False
        self.proxies.clear()

    def send(self, request, **kwargs):
        host = urlparse(request.url).hostname
        allowed = ('kaggle.com', 'googleapis.com', 'googleusercontent.com', 'kaggleusercontent.com')
        assert urlparse(request.url).scheme == 'https'
        assert any(host == name or host.endswith('.' + name) for name in allowed), host
        if time.monotonic() >= DEADLINE:
            raise TimeoutError('Finite acquisition deadline')
        kwargs.update(proxies={}, timeout=(10, 30), verify=True)
        response = old_send(self, request, **kwargs)
        peer = None
        try:
            peer = list(response.raw._connection.sock.getpeername())
        except (AttributeError, OSError):
            pass
        record({'method': request.method, 'host': host, 'status': response.status_code,
                'peer': peer, 'trust_env': False, 'explicit_proxy_used': False,
                'no_proxy_fallback': True, 'credentials_and_signed_queries_not_logged': True})
        return response

    requests.Session.__init__, requests.Session.send = initialize, send
    return removed


def client():
    from kaggle.api.kaggle_api_extended import KaggleApi
    api = KaggleApi()
    api.authenticate()
    return api.build_kaggle_client()


def official_file(c, source, version, filename, raw=True):
    from kagglesdk.datasets.types.dataset_api_service import ApiDownloadDatasetRequest
    req = ApiDownloadDatasetRequest()
    req.owner_slug, req.dataset_slug = source.split('/', 1)
    req.dataset_version_number = int(version)
    req.file_name = filename
    req.raw = raw
    return c.datasets.dataset_api_client.download_dataset(req)


def catalog():
    if (TASK / 'FROZEN_MANIFEST.json').exists():
        return read(TASK / 'FROZEN_MANIFEST.json')
    from kagglesdk.datasets.types.dataset_api_service import ApiListDatasetsRequest, DatasetSortBy
    from kagglesdk.competitions.types.competition_api_service import ApiGetLeaderboardRequest
    with client() as c:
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
        sources = []
        for row in listing['datasets']:
            ref = row.get('ref', '')
            if ref.startswith(PREFIX):
                try:
                    day = datetime.date.fromisoformat(ref[-10:])
                except ValueError:
                    continue
                sources.append({'source': ref, 'date': str(day),
                                'dataset_version': row['currentVersionNumber']})
        sources.sort(key=lambda row: row['date'], reverse=True)
        sources = sources[:10]
        assert len(sources) == 10
        old_ids = set()
        for folder in ('research/public_sources/PB1/replays',
                       'research/autonomy/proposals/PB2-coverage-expansion-20261111/replays'):
            old_ids.update(p.name.split('.')[0] for p in (ROOT / folder).glob('[0-9]*.json.gz'))
        roster = read(ROOT / 'research/autonomy/activations/HS1-hand-search-20261115/DATA_ROSTER_FROZEN.json')
        protected = [r for r in roster['sources'] if r['partition'] in ('test', 'validation')]
        protected_ids = {r['episode_id'] for r in protected}
        protected_names = sorted({name for r in protected for name in r['teacher_name_proxies']})
        reserved = read(ROOT / 'research/autonomy/activations/PB1-public-replay-20261109/OFFLINE_TEST_500_IDS_FROZEN.json')
        protected_ids.update(str(r['episode_id']) for r in reserved['episodes'])
        candidates, statistics = [], []
        for source in sources:
            path = TASK / 'catalog' / (source['date'] + '-manifest.csv')
            if path.exists():
                raw = path.read_bytes()
            else:
                with official_file(c, source['source'], source['dataset_version'], 'manifest.csv') as r:
                    r.raise_for_status()
                    raw = bytearray()
                    for block in r.iter_content(65536):
                        raw.extend(block)
                        assert len(raw) < 16 * 2**20
                    raw = bytes(raw)
                path.parent.mkdir(exist_ok=True)
                path.write_bytes(raw)
            rows = list(csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))))
            rows = [r for r in rows if r['agent_count'] == '2']
            scores = sorted(float(r['min_score']) for r in rows)
            cutoff = scores[int(.80 * (len(scores) - 1))]
            eligible = [r for r in rows if r['episode_id'] not in old_ids | protected_ids
                        and float(r['min_score']) >= cutoff]
            eligible.sort(key=lambda r: (-float(r['min_score']), -float(r['avg_score']), r['episode_id']))
            for rank, row in enumerate(eligible, 1):
                candidates.append({**row, **source, 'daily_high_score_cutoff': cutoff,
                                   'daily_candidate_rank': rank, 'manifest_sha256': digest(path)})
            statistics.append({**source, 'official_rows': len(rows), 'min_score_top20pct_cutoff': cutoff,
                               'new_eligible': len(eligible), 'manifest_sha256': digest(path)})
            print(json.dumps({'catalog_date': source['date'], 'new_high_score_candidates': len(eligible)}), flush=True)
        candidates.sort(key=lambda r: (r['daily_candidate_rank'], -int(r['date'].replace('-', ''))))
        selected, selected_ids, original_bytes = [], set(), 0
        for row in candidates:
            if len(selected) >= 2000:
                break
            if row['episode_id'] in selected_ids:
                continue
            size = int(row['size_bytes'])
            if original_bytes + size > 48 * 2**30:
                continue
            selected.append(row)
            selected_ids.add(row['episode_id'])
            original_bytes += size
        assert len(selected) == 2000
        save(TASK / 'PROTECTED_PARTITIONS.json', {'at': now(), 'episode_ids': sorted(protected_ids),
             'display_name_proxies': protected_names, 'proxy_names_not_certified_person_identity': True,
             'frozen_existing_test_and_validation_unchanged': True})
        plan = {'at': now(), 'target_sources': len(selected), 'episodes': selected,
                'source_raw_bytes': original_bytes, 'maximum_attempt_raw_bytes': min(60*2**30, int(original_bytes*1.3)),
                'cumulative_raw_cap_GiB': 128, 'selection': 'latest10 published official days, both-player minimum score in daily top20pct; daily-rank interleaving',
                'no_outcome_based_selection': True, 'existing_episode_IDs_excluded': len(old_ids),
                'daily_statistics': statistics, 'direct_only': True, 'new_training_started': False,
                'roster_sha256': digest(ROOT / 'research/autonomy/activations/HS1-hand-search-20261115/DATA_ROSTER_FROZEN.json')}
        save(TASK / 'FROZEN_MANIFEST.json', plan)
        return plan


def transfer(c, row, ledger):
    global NEXT_REQUEST
    eid = row['episode_id']
    completed = ledger['completed']
    expected = int(row['size_bytes'])
    assert shutil.disk_usage(ROOT).free >= 20*2**30 + expected
    folder = TASK / 'replays'
    folder.mkdir(exist_ok=True)
    final = folder / (eid + '.json.gz')
    assert not final.exists()
    with MUTEX:
        if eid in completed:
            return
        state = read(ROOT / 'research/autonomy/state.json')
        assert state['budget_used']['raw_replay_download_gib'] * 2**30 + ledger['raw_bytes_charged'] + expected <= 128 * 2**30
        assert ledger['raw_bytes_charged'] + expected <= ledger['maximum_attempt_raw_bytes']
        attempt_number = 1 + sum(r['episode_id'] == eid for r in ledger['attempts'])
        assert attempt_number <= 3
    partial = folder / (eid + f'.attempt{attempt_number:02}.partial.gz')
    entry = {'episode_id': eid, 'attempt': attempt_number, 'raw_bytes_charged': expected,
             'received_raw_bytes': 0, 'status': 'started', 'at': now()}
    with PACE:
        delay = max(0., NEXT_REQUEST-time.monotonic())
        if delay:
            time.sleep(delay)
        NEXT_REQUEST = time.monotonic()+3
    with MUTEX:
        ledger['raw_bytes_charged'] += expected
        ledger['attempts'].append(entry)
        save(TASK / 'DOWNLOAD_ACCOUNTING.json', ledger)
    h, received, wire_bytes = hashlib.sha256(), 0, 0
    transport_path = folder / (eid + f'.attempt{attempt_number:02}.official-response')
    try:
        with official_file(c, row['source'], row['dataset_version'], eid + '.json', raw=False) as r:
            r.raise_for_status()
            content_type = r.headers.get('Content-Type', '')
            with transport_path.open('xb') as incoming:
                for block in r.iter_content(256*1024):
                    if time.monotonic() > DEADLINE - 45:
                        raise TimeoutError('Finite download closing reserve')
                    wire_bytes += len(block)
                    assert wire_bytes <= expected + 2**20
                    incoming.write(block)
                incoming.flush()
                os.fsync(incoming.fileno())
        zipped = zipfile.is_zipfile(transport_path)
        if zipped:
            archive = zipfile.ZipFile(transport_path)
            members = [v for v in archive.infolist() if not v.is_dir()]
            assert len(members) == 1 and Path(members[0].filename).name == eid + '.json'
            assert members[0].file_size == expected
            source = archive.open(members[0])
        else:
            archive = None
            source = transport_path.open('rb')
        with source:
            with partial.open('xb') as raw:
                with gzip.GzipFile(fileobj=raw, mode='wb', filename='', mtime=0, compresslevel=3) as packed:
                    for block in iter(lambda: source.read(256*1024), b''):
                        received += len(block)
                        assert received <= expected
                        h.update(block)
                        packed.write(block)
                raw.flush()
                os.fsync(raw.fileno())
        if archive:
            archive.close()
        assert received == expected
        restored = hashlib.sha256()
        total = 0
        with gzip.open(partial, 'rb') as f:
            for block in iter(lambda: f.read(1024*1024), b''):
                restored.update(block)
                total += len(block)
        assert total == expected and restored.hexdigest() == h.hexdigest()
        os.replace(partial, final)
        result = {**row, 'path': final.relative_to(ROOT).as_posix(), 'raw_bytes': expected,
                  'raw_sha256': h.hexdigest(), 'stored_bytes': final.stat().st_size,
                  'stored_sha256': digest(final), 'lossless_roundtrip_verified': True}
        if zipped:
            result['original_official_compressed_payload'] = transport_path.relative_to(ROOT).as_posix()
            result['original_official_payload_sha256'] = digest(transport_path)
        else:
            # Verified gzip is a byte-exact retained original; release only this
            # operation's redundant uncompressed response after the full check.
            transport_path.unlink()
        with MUTEX:
            entry.update(status='complete', received_raw_bytes=received, actual_payload_bytes=wire_bytes,
                         official_compressed_transport=zipped, content_type=content_type, finished_at=now())
            completed[eid] = result
    except Exception as exc:
        response = getattr(exc, 'response', None)
        with MUTEX:
            entry.update(status='failed', received_raw_bytes=received, actual_payload_bytes=wire_bytes, error_type=type(exc).__name__,
                         http_status=getattr(response, 'status_code', None), finished_at=now())
        raise
    finally:
        with MUTEX:
            ledger.update(at=now(), wall_seconds=time.monotonic()-START,
                          accounting_status='pending_main_controller_reconciliation',
                          scientific_PPO_credit=0, GPU_seconds=0)
            save(TASK / 'DOWNLOAD_ACCOUNTING.json', ledger)


def download(plan, limit):
    path = TASK / 'DOWNLOAD_ACCOUNTING.json'
    ledger = read(path) if path.exists() else {
        'at': now(), 'manifest_sha256': digest(TASK / 'FROZEN_MANIFEST.json'),
        'raw_bytes_charged': 0, 'attempts': [], 'completed': {},
        'maximum_attempt_raw_bytes': plan['maximum_attempt_raw_bytes'], 'direct_only': True,
        'accounting_status': 'pending_main_controller_reconciliation'}
    assert ledger['manifest_sha256'] == digest(TASK / 'FROZEN_MANIFEST.json')
    todo = [r for r in plan['episodes'] if r['episode_id'] not in ledger['completed']]
    todo = iter(todo[:max(0, limit-len(ledger['completed']))])
    stop = threading.Event()

    def worker():
        with client() as c:
            while not stop.is_set() and time.monotonic() < DEADLINE-75:
                with MUTEX:
                    row = next(todo, None)
                if row is None:
                    return
                try:
                    transfer(c, row, ledger)
                    with MUTEX:
                        count = len(ledger['completed'])
                        if count % 10 == 0 or limit <= 5:
                            print(json.dumps({'downloaded': count, 'fixed_target': plan['target_sources'],
                                              'raw_GiB_charged': ledger['raw_bytes_charged']/2**30}), flush=True)
                except Exception:
                    stop.set()
                    raise

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(worker) for _ in range(2)]
        for future in futures:
            future.result()
    ledger['complete'] = len(ledger['completed']) == plan['target_sources']
    save(path, ledger)
    return ledger


def inspect_first(ledger):
    row = next(iter(ledger['completed'].values()))
    with gzip.open(ROOT / row['path'], 'rt', encoding='utf-8') as f:
        episode = json.load(f)
    info = episode.get('info', {})
    print(json.dumps({'first_source': row['episode_id'], 'statuses': episode.get('statuses'),
                      'configuration': episode.get('configuration'), 'info': info}, ensure_ascii=False)[:6000], flush=True)


def audit():
    from ptcg_lab.pb1_replays import extract_public_episode, trajectory_digest
    ledger = read(TASK / 'DOWNLOAD_ACCOUNTING.json')
    bulk_index = TASK / 'BULK_SOURCE_INDEX.json'
    if bulk_index.exists():
        for eid, row in read(bulk_index)['sources'].items():
            if eid in ledger['completed']:
                assert ledger['completed'][eid]['raw_sha256'] == row['raw_sha256']
            else:
                ledger['completed'][eid] = row
    board = read(TASK / 'PUBLIC_TOP100.json')
    ranks = {r['teamName']: r['snapshot_rank'] for r in board['submissions']}
    protected = read(TASK / 'PROTECTED_PARTITIONS.json')
    protected_names = set(protected['display_name_proxies'])
    old = read(ROOT / 'research/autonomy/activations/HS1-hand-search-20261115/DATA_ROSTER_FROZEN.json')
    seen = {r['visible_BO3_trajectory_sha256']: r['episode_id'] for r in old['sources']}
    old = read(ROOT / 'research/autonomy/proposals/PB2-coverage-expansion-20261111/SUPPLEMENT_AUDIT.json')
    seen.update({r['visible_BO3_trajectory_sha256']: r['episode_id'] for r in old['rows']
                 if r.get('visible_BO3_trajectory_sha256')})
    target = TASK / 'QUALITY_AUDIT.json'
    previous = read(target) if target.exists() else {'rows': []}
    rows = previous['rows']
    done = {r['episode_id'] for r in rows}
    for row in rows:
        if row.get('visible_BO3_trajectory_sha256'):
            seen.setdefault(row['visible_BO3_trajectory_sha256'], row['episode_id'])
    began = time.monotonic()

    def publish():
        good = [r for r in rows if r.get('future_training_candidate')]
        teacher_counts = collections.Counter(n for r in good for n in r['public_teacher_names'])
        summary = {'at': now(), 'complete': len(rows) == len(ledger['completed']),
            'downloaded_sources': len(ledger['completed']), 'audited_sources': len(rows),
            'normal_complete_BO3': sum(r.get('normal_complete_BO3', False) for r in rows),
            'unique_future_training_candidates': len(good),
            'invalid_retained': sum(not r.get('normal_complete_BO3', False) for r in rows),
            'duplicate_trajectories_retained': sum(bool(r.get('duplicate_of_episode_id')) for r in rows),
            'at_least_one_public_top100_name_match': sum(bool(r.get('matched_public_ranks')) for r in rows),
            'both_public_names_in_top100': sum(len(r.get('matched_public_ranks', [])) == 2 for r in rows),
            'old_validation_or_test_teacher_proxy_overlap': sum(bool(r.get('protected_teacher_proxy_overlap')) for r in rows),
            'unique_public_teacher_names': len(teacher_counts), 'teacher_source_appearances': dict(teacher_counts),
            'actor_visible_decisions': sum(r.get('actor_visible_decisions', 0) for r in good),
            'source_version_counts': dict(collections.Counter(str(r.get('module_version')) for r in good)),
            'main_frozen_datasets_models_and_search_unchanged': True,
            'scientific_training_admitted': False,
            'requires_fresh_frozen_holdout_protocol_before_retraining': True,
            'ranking_match_uses_public_team_name_not_verified_person_or_submission_identity': True,
            'download_manifest_sha256': digest(TASK / 'FROZEN_MANIFEST.json'),
            'bulk_manifest_sha256': digest(TASK / 'BULK_FROZEN_MANIFEST.json') if bulk_index.exists() else None,
            'bulk_source_index_sha256': digest(bulk_index) if bulk_index.exists() else None,
            'no_winner_only_filtering': True, 'rows': rows}
        save(target, summary)
        return summary

    try:
        for eid, source in ledger['completed'].items():
            if eid in done:
                continue
            if time.monotonic() - began >= 1740:
                break
            result = {'episode_id': eid, 'normal_complete_BO3': False, 'future_training_candidate': False}
            try:
                path = ROOT / source['path']
                assert digest(path) == source['stored_sha256']
                with gzip.open(path, 'rb') as f:
                    raw = f.read()
                assert len(raw) == source['raw_bytes'] and hashlib.sha256(raw).hexdigest() == source['raw_sha256']
                episode = json.loads(raw)
                del raw
                assert str(episode.get('info', {}).get('EpisodeId')) == eid
                assert eid not in protected['episode_ids']
                records, summary = extract_public_episode(episode, 'HIGH_SCORE_20261116/' + eid)
                visible_hash = trajectory_digest(records)
                duplicate = seen.get(visible_hash)
                seen.setdefault(visible_hash, eid)
                teachers = [r['Name'] for r in episode['info']['Agents']]
                matching = [{'name': name, 'snapshot_rank': ranks[name]} for name in teachers if name in ranks]
                result.update(normal_complete_BO3=True,
                    visible_BO3_trajectory_sha256=visible_hash, duplicate_of_episode_id=duplicate,
                    public_teacher_names=teachers, matched_public_ranks=matching,
                    protected_teacher_proxy_overlap=[name for name in teachers if name in protected_names],
                    future_training_candidate=not duplicate and bool(matching),
                    actor_visible_decisions=len(records), rounds=summary['rounds'],
                    module_version=summary['module_version'],
                    min_score=float(source['min_score']), avg_score=float(source['avg_score']),
                    source_date=source['date'], all_source_actor_actions_legal=True,
                    opponent_hidden_cards_excluded_from_actor_rows=True,
                    own_deck_hashes={str(seat): hashlib.sha256(json.dumps(sorted(deck)).encode()).hexdigest()
                                     for seat, deck in summary['own_decks'].items()},
                    no_outcome_based_exclusion=True)
                del episode, records, summary
            except Exception as exc:
                result.update(error_type=type(exc).__name__, error=str(exc)[:200], original_preserved=True)
            rows.append(result)
            done.add(eid)
            if len(rows) % 10 == 0:
                summary = publish()
                print(json.dumps({'audited': len(rows), 'downloaded': len(ledger['completed']),
                    'normal_BO3': summary['normal_complete_BO3'],
                    'future_training_candidates': summary['unique_future_training_candidates']}), flush=True)
            gc.collect()
    finally:
        summary = publish()
        print(json.dumps({k: v for k, v in summary.items() if k not in ('rows', 'teacher_source_appearances')}), flush=True)
    return summary


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--stage', choices=['catalog', 'download', 'inspect', 'audit'], default='download')
    p.add_argument('--limit', type=int, default=2000)
    a = p.parse_args()
    removed = direct_transport()
    try:
        authorization = read(ROOT / 'research/autonomy/authorizations/public-replay-raw128-20261116.json')
        assert authorization['new_cumulative_raw_GiB'] == 128 and authorization['direct_only']
        assert read(ROOT / 'research/autonomy/policy.json')['budget']['raw_replay_download_gib_max'] == 128
        import psutil
        process = psutil.Process()
        process.cpu_affinity(process.cpu_affinity()[:1])
        if os.name == 'nt':
            process.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
        plan = read(TASK / 'FROZEN_MANIFEST.json') if a.stage == 'audit' else catalog()
        if a.stage == 'download':
            ledger = download(plan, a.limit)
            if a.limit <= 2:
                inspect_first(ledger)
        elif a.stage == 'inspect':
            inspect_first(read(TASK / 'DOWNLOAD_ACCOUNTING.json'))
        elif a.stage == 'audit':
            audit()
    finally:
        save(TASK / ('PROCESS_COST_' + datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ') + '.json'),
             {'at': now(), 'CPU_job_wall_seconds': time.monotonic()-START, 'GPU_seconds': 0,
              'removed_proxy_variable_names': removed, 'direct_only': True,
              'accounting_status': 'pending_main_controller_reconciliation',
              'main_scientific_controller_and_state_unchanged': True})


if __name__ == '__main__':
    main()
