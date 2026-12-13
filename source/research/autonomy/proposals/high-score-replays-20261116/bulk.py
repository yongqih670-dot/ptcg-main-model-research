"""Official compressed packages, followed by isolated high-score selection."""
import collections
import csv
import gc
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import time
import zipfile

import acquire as a


def freeze():
    path = a.TASK / 'BULK_FROZEN_MANIFEST.json'
    if path.exists():
        return a.read(path)
    old = a.read(a.TASK / 'FROZEN_MANIFEST.json')
    listing = a.read(a.TASK / 'OFFICIAL_DATASETS.json')
    sources = sorted(old['daily_statistics'], key=lambda r: r['date'], reverse=True)[:3]
    dataset_bytes = {r['ref']: r['totalBytes'] for r in listing['datasets']}
    packages, candidates = [], []
    old_ids = set()
    for folder in ('research/public_sources/PB1/replays',
                   'research/autonomy/proposals/PB2-coverage-expansion-20261111/replays'):
        old_ids.update(p.name.split('.')[0] for p in (a.ROOT / folder).glob('[0-9]*.json.gz'))
    protected = set(a.read(a.TASK / 'PROTECTED_PARTITIONS.json')['episode_ids'])
    for source in sources:
        csv_path = a.TASK / 'catalog' / (source['date'] + '-manifest.csv')
        rows = list(csv.DictReader(io.StringIO(csv_path.read_text(encoding='utf-8-sig'))))
        packages.append({**source, 'expected_original_bytes': sum(int(r['size_bytes']) for r in rows),
                         'expected_sources': len(rows), 'listed_dataset_bytes': dataset_bytes[source['source']],
                         'episodes': rows})
        eligible = [r for r in rows if r['agent_count'] == '2' and r['episode_id'] not in old_ids | protected]
        eligible.sort(key=lambda r: (-float(r['min_score']), -float(r['avg_score']), r['episode_id']))
        for rank, row in enumerate(eligible, 1):
            candidates.append({**row, 'date': source['date'], 'source': source['source'],
                               'dataset_version': source['dataset_version'], 'daily_min_score_rank': rank})
    candidates.sort(key=lambda r: (r['daily_min_score_rank'], -int(r['date'].replace('-', ''))))
    selected = candidates[:2000]
    assert len(selected) == 2000 and len({r['episode_id'] for r in selected}) == 2000
    original_bytes = sum(p['expected_original_bytes'] for p in packages)
    prior = a.read(a.TASK / 'DOWNLOAD_ACCOUNTING.json')['raw_bytes_charged']
    baseline = a.read(a.ROOT / 'research/autonomy/state.json')['budget_used']['raw_replay_download_gib']
    assert baseline * 2**30 + prior + original_bytes < 128 * 2**30
    plan = {'at': a.now(), 'packages': packages, 'selected': selected,
            'downloaded_source_target': sum(p['expected_sources'] for p in packages),
            'priority_selected_source_target': len(selected), 'full_original_bytes': original_bytes,
            'selection': 'Newest3 official days; prioritize both-player minimum rating with balanced daily ranks; no outcome filtering',
            'minimum_selected_player_rating': min(float(r['min_score']) for r in selected),
            'cumulative_raw_budget_GiB': 128, 'single_file_attempt_bytes_retained': prior,
            'all_package_sources_including_unselected_sources_charged_at_uncompressed_original_size': True,
            'main_frozen_science_unchanged': True, 'scientific_training_admitted': False,
            'fresh_holdout_protocol_required_for_next_training': True, 'direct_only': True}
    a.save(path, plan)
    a.save(a.TASK / 'SINGLE_FILE_PLAN_SUPERSEDED.json', {
        'at': a.now(), 'original_manifest_sha256': a.digest(a.TASK / 'FROZEN_MANIFEST.json'),
        'new_manifest_sha256': a.digest(path), 'old_five_originals_and_all_fees_preserved': True,
        'reason': 'Official full compressed archives reduce network traffic and request overhead; all source raw bytes still charged',
        'no_scientific_protocol_or_model_changed': True})
    return plan


def download_packages(plan):
    path = a.TASK / 'BULK_DOWNLOAD_ACCOUNTING.json'
    ledger = a.read(path) if path.exists() else {'at': a.now(), 'raw_bytes_charged': 0,
        'manifest_sha256': a.digest(a.TASK / 'BULK_FROZEN_MANIFEST.json'),
        'attempts': [], 'completed': {}, 'direct_only': True,
        'accounting_status': 'pending_main_controller_reconciliation'}
    folder = a.TASK / 'official-packages'
    folder.mkdir(exist_ok=True)
    with a.client() as c:
        for package in plan['packages']:
            day = package['date']
            if day in ledger['completed']:
                continue
            expected = package['expected_original_bytes']
            state = a.read(a.ROOT / 'research/autonomy/state.json')
            previous = a.read(a.TASK / 'DOWNLOAD_ACCOUNTING.json')['raw_bytes_charged']
            assert state['budget_used']['raw_replay_download_gib']*2**30 + previous + ledger['raw_bytes_charged'] + expected <= 128*2**30
            assert shutil.disk_usage(a.ROOT).free > 20*2**30 + 2*package['listed_dataset_bytes']
            attempt = 1 + sum(r['date'] == day for r in ledger['attempts'])
            partial = folder / (day + f'.attempt{attempt:02}.partial.zip')
            final = folder / (day + '.zip')
            entry = {'date': day, 'attempt': attempt, 'raw_bytes_charged': expected,
                     'actual_payload_bytes': 0, 'status': 'started', 'at': a.now()}
            ledger['attempts'].append(entry)
            ledger['raw_bytes_charged'] += expected
            a.save(path, ledger)
            h, received, last_update = hashlib.sha256(), 0, time.monotonic()
            try:
                with a.official_file(c, package['source'], package['dataset_version'], None, raw=False) as r:
                    r.raise_for_status()
                    content_length = int(r.headers.get('Content-Length', 0))
                    with partial.open('xb') as f:
                        for block in r.iter_content(1024*1024):
                            if time.monotonic() >= a.DEADLINE-60:
                                raise TimeoutError('Finite direct archive download deadline')
                            received += len(block)
                            assert received <= package['listed_dataset_bytes']*2 + 16*2**20
                            h.update(block)
                            f.write(block)
                            if time.monotonic()-last_update >= 5:
                                entry.update(actual_payload_bytes=received)
                                a.save(path, ledger)
                                print(json.dumps({'archive_date': day, 'received_MiB': round(received/2**20, 1)}), flush=True)
                                last_update = time.monotonic()
                        f.flush()
                        os.fsync(f.fileno())
                    if content_length:
                        assert received == content_length
                with zipfile.ZipFile(partial) as z:
                    members = {Path(v.filename).stem: v for v in z.infolist()
                               if v.filename.endswith('.json') and Path(v.filename).stem.isdigit()}
                    assert len(members) == package['expected_sources']
                    assert set(members) == {r['episode_id'] for r in package['episodes']}
                    for source in package['episodes']:
                        assert members[source['episode_id']].file_size == int(source['size_bytes'])
                os.replace(partial, final)
                ledger['completed'][day] = {**{k: v for k, v in package.items() if k != 'episodes'},
                    'path': final.relative_to(a.ROOT).as_posix(), 'bytes': received,
                    'sha256': h.hexdigest(), 'all_manifest_entry_names_and_sizes_verified': True,
                    'all_source_semantics_not_claimed_before_individual_audit': True}
                entry.update(status='complete', actual_payload_bytes=received, finished_at=a.now())
                a.save(path, ledger)
                print(json.dumps({'archive_complete': day, 'sources': package['expected_sources'],
                                  'actual_payload_MiB': received/2**20}), flush=True)
            except Exception as exc:
                entry.update(status='failed', actual_payload_bytes=received,
                             error_type=type(exc).__name__, finished_at=a.now())
                a.save(path, ledger)
                raise
    ledger.update(at=a.now(), complete=len(ledger['completed']) == len(plan['packages']),
                  scientific_PPO_credit=0, GPU_seconds=0)
    a.save(path, ledger)
    return ledger


def materialize(plan, ledger):
    target = a.TASK / 'BULK_SOURCE_INDEX.json'
    index = a.read(target) if target.exists() else {'at': a.now(), 'sources': {}}
    prior = a.read(a.TASK / 'DOWNLOAD_ACCOUNTING.json')['completed']
    wanted = {r['episode_id']: r for r in plan['selected']}
    folder = a.TASK / 'replays'
    folder.mkdir(exist_ok=True)
    for package in plan['packages']:
        downloaded = ledger['completed'][package['date']]
        archive_path = a.ROOT / downloaded['path']
        assert a.digest(archive_path) == downloaded['sha256']
        with zipfile.ZipFile(archive_path) as z:
            members = {Path(v.filename).stem: v for v in z.infolist()
                       if v.filename.endswith('.json') and Path(v.filename).stem.isdigit()}
            for eid, row in wanted.items():
                if row['date'] != package['date'] or eid in index['sources']:
                    continue
                if eid in prior:
                    index['sources'][eid] = prior[eid]
                    continue
                if time.monotonic() >= a.DEADLINE-60:
                    a.save(target, index)
                    return index
                member = members[eid]
                partial = folder / (eid + '.materializing.gz')
                final = folder / (eid + '.json.gz')
                assert not final.exists() and not partial.exists()
                raw_hash, original_length = hashlib.sha256(), 0
                with z.open(member) as incoming, partial.open('xb') as f:
                    with gzip.GzipFile(fileobj=f, filename='', mtime=0, mode='wb', compresslevel=3) as out:
                        for block in iter(lambda: incoming.read(1024*1024), b''):
                            raw_hash.update(block)
                            original_length += len(block)
                            out.write(block)
                    f.flush()
                    os.fsync(f.fileno())
                assert original_length == int(row['size_bytes'])
                verified, count = hashlib.sha256(), 0
                with gzip.open(partial, 'rb') as f:
                    for block in iter(lambda: f.read(1024*1024), b''):
                        verified.update(block)
                        count += len(block)
                assert count == original_length and verified.hexdigest() == raw_hash.hexdigest()
                os.replace(partial, final)
                index['sources'][eid] = {**row, 'path': final.relative_to(a.ROOT).as_posix(),
                    'raw_bytes': original_length, 'raw_sha256': raw_hash.hexdigest(),
                    'stored_bytes': final.stat().st_size, 'stored_sha256': a.digest(final),
                    'lossless_roundtrip_verified': True, 'official_archive': downloaded['path'],
                    'official_archive_sha256': downloaded['sha256'], 'official_archive_member': member.filename,
                    'source_raw_bytes_charged_once_in_bulk_download_accounting': True}
                a.save(target, index)
                if len(index['sources']) % 25 == 0:
                    print(json.dumps({'priority_sources_materialized': len(index['sources']), 'target': 2000}), flush=True)
    index.update(at=a.now(), complete=len(index['sources']) == 2000,
                 bulk_manifest_sha256=a.digest(a.TASK / 'BULK_FROZEN_MANIFEST.json'))
    a.save(target, index)
    return index


def main():
    removed = a.direct_transport()
    import psutil
    process = psutil.Process()
    process.cpu_affinity(process.cpu_affinity()[:1])
    if os.name == 'nt':
        process.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    assert a.read(a.ROOT / 'research/autonomy/policy.json')['budget']['raw_replay_download_gib_max'] == 128
    try:
        plan = freeze()
        ledger = download_packages(plan)
        index = materialize(plan, ledger)
        print(json.dumps({'packages_complete': ledger['complete'],
                          'priority_sources_complete': index.get('complete', False),
                          'downloaded_source_files': plan['downloaded_source_target'],
                          'bulk_original_GiB_charged': ledger['raw_bytes_charged']/2**30}), flush=True)
    finally:
        a.save(a.TASK / ('BULK_COST_' + time.strftime('%Y%m%dT%H%M%S') + '.json'),
               {'at': a.now(), 'CPU_job_wall_seconds': time.monotonic()-a.START,
                'actual_process_CPU_seconds': sum(process.cpu_times()[:2]), 'GPU_seconds': 0,
                'removed_proxy_variable_names': removed, 'direct_only': True,
                'accounting_status': 'pending_main_controller_reconciliation',
                'main_scientific_controller_and_state_unchanged': True})


if __name__ == '__main__':
    main()
