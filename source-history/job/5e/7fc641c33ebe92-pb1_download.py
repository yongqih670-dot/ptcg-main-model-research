"""Bounded four-connection streaming of exact public replay bytes to gzip."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import threading
import time

ROOT = Path(os.environ.get('PTCG_PB1_PROJECT_ROOT', Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ptcg_lab.io import atomic_json, read_json, sha256, utcnow


def effective_raw_cap(root, policy, state):
    cap = policy['budget']['raw_replay_download_gib_max']
    if cap == 64:
        authority = state['forward_phases']['PB1']['raw_download_authority']
        if authority != policy['forward_authorizations'].get('PB1_public_replay_raw64'):
            raise ValueError('Policy/state raw64 authority binding differs')
        if authority['path'] != 'research/autonomy/authorizations/PB1-public-replay-raw64-20261109.json' or sha256(root / authority['path']) != authority['sha256']:
            raise ValueError('PB1 raw64 human authority changed')
        document = read_json(root / authority['path'])
        if document['new_cumulative_raw_GiB'] != 64 or document['verbatim_answer'] != '提高到64 GiB（推荐）':
            raise ValueError('PB1 raw64 scope differs')
    elif cap != 20:
        raise ValueError('Unregistered cumulative replay quota')
    return cap


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--config', type=Path, required=True)
    a = p.parse_args()
    config = read_json(a.config)
    deadline = float(os.environ['PTCG_PB1_DEADLINE'])
    assert config['connections'] == 4 and config['attempts_per_file_max'] == 3
    rows = config['episodes']
    assert len({r['episode_id'] for r in rows}) == len(rows)
    remaining = config['raw_download_charge_limit_bytes']
    policy = read_json(ROOT / 'research/autonomy/policy.json')
    state = read_json(ROOT / 'research/autonomy/state.json')
    cap = effective_raw_cap(ROOT, policy, state)
    assert 0 < remaining <= (cap - state['budget_used']['raw_replay_download_gib']) * 2**30
    from kaggle.api.kaggle_api_extended import KaggleApi, ApiDownloadDatasetRequest
    api = KaggleApi()
    api.authenticate()
    local = threading.local()
    mutex = threading.Lock()
    limited = threading.Event()
    serial_gate = threading.Lock()
    folder = ROOT / 'research/public_sources/PB1/replays'
    folder.mkdir(parents=True, exist_ok=True)
    ledger = {'at': utcnow(), 'raw_bytes_charged': 0, 'received_raw_bytes': 0, 'attempts': [], 'complete_files': [], 'failed_files': [], 'initial_connections': 4, 'throttle_reduction': False}
    previous_attempts = Counter()
    clients = []
    for run_id in read_json(ROOT / 'research/autonomy/state.json')['forward_phases']['PB1']['data_job_ids']:
        prior = ROOT / 'runs' / run_id / 'download-accounting.json'
        if prior.exists() and run_id != a.output.name:
            for entry in read_json(prior)['attempts']:
                previous_attempts[str(entry['episode_id'])] += 1
    baseline = read_json(ROOT / 'research/autonomy/handoffs/PB1-controller-transfer-20261109/LOCAL_CAPACITY_PROBE.json')['bytes']

    def publish():
        ledger['at'] = utcnow()
        atomic_json(a.output / 'download-accounting.json', ledger)

    def fetch(row):
        expected = int(row['size_bytes'])
        assert 0 < expected <= 256 * 2**20
        target = folder / (str(row['episode_id']) + '.json.gz')
        receipt = target.with_suffix('.receipt.json')
        if target.exists() and receipt.exists():
            known = read_json(receipt)
            assert sha256(target) == known['compressed_sha256'] and known['raw_bytes'] == expected
            with mutex:
                ledger['complete_files'].append({**known, 'reused': True})
                publish()
            return
        if target.exists():
            raise ValueError('Existing unreceipted object requires reconciliation')
        first_attempt = previous_attempts[str(row['episode_id'])] + 1
        if first_attempt > 3:
            raise RuntimeError('Cumulative three-attempt file limit exhausted')
        for attempt in range(first_attempt, 4):
            if time.time() > deadline - 100:
                raise TimeoutError('No new transfer within closing reserve')
            # A retry is conservatively charged the full source length before
            # receiving bytes; an interrupted process cannot underbook it.
            with mutex:
                if ledger['raw_bytes_charged'] + expected > remaining:
                    raise RuntimeError('Original cumulative raw download cap')
                retained = sum(p.stat().st_size for p in folder.glob('*') if p.is_file())
                assert baseline + retained + 4 * 256 * 2**20 + 64 * 2**20 < 240 * 2**30
                assert retained + 4 * 256 * 2**20 < 16 * 2**30
                assert shutil.disk_usage(ROOT).free - 4 * 256 * 2**20 > 20 * 2**30
                ledger['raw_bytes_charged'] += expected
                entry = {'episode_id': row['episode_id'], 'attempt': attempt, 'raw_bytes_charged': expected, 'received_raw_bytes': 0, 'status': 'started', 'at': utcnow()}
                ledger['attempts'].append(entry)
                publish()
            temporary = folder / (str(row['episode_id']) + '.' + a.output.name + '.' + str(attempt) + '.partial.gz')
            assert not temporary.exists()
            digest = hashlib.sha256()
            count = 0
            response = None
            gate = serial_gate if limited.is_set() else None
            try:
                if gate:
                    gate.acquire()
                if not hasattr(local, 'api'):
                    local.api = KaggleApi()
                    local.api.authenticate()
                    local.client = local.api.build_kaggle_client()
                    local.client.__enter__()
                    with mutex:
                        clients.append(local.client)
                owner, slug = row['source'].split('/')
                request = ApiDownloadDatasetRequest()
                request.owner_slug = owner
                request.dataset_slug = slug
                request.dataset_version_number = int(row.get('dataset_version', 1))
                request.file_name = str(row['episode_id']) + '.json'
                request.raw = True
                response = local.client.datasets.dataset_api_client.download_dataset(request)
                response.raise_for_status()
                with temporary.open('xb') as rawfile:
                    with gzip.GzipFile(fileobj=rawfile, mode='wb', filename='', mtime=0, compresslevel=3) as compressed:
                        for chunk in response.iter_content(chunk_size=256 * 1024):
                            if time.time() > deadline - 30:
                                raise TimeoutError('Transfer deadline')
                            count += len(chunk)
                            if count > expected:
                                raise ValueError('Downloaded source exceeds frozen manifest length')
                            digest.update(chunk)
                            compressed.write(chunk)
                    rawfile.flush()
                    os.fsync(rawfile.fileno())
                if count != expected:
                    raise ValueError('Downloaded source length differs')
                restored = hashlib.sha256()
                restore_count = 0
                with gzip.open(temporary, 'rb') as stream:
                    for chunk in iter(lambda: stream.read(2**20), b''):
                        restored.update(chunk)
                        restore_count += len(chunk)
                assert restore_count == count and restored.digest() == digest.digest()
                os.replace(temporary, target)
                record = {**row, 'path': target.relative_to(ROOT).as_posix(), 'raw_bytes': count, 'raw_sha256': digest.hexdigest(), 'compressed_bytes': target.stat().st_size, 'compressed_sha256': sha256(target), 'lossless_restoration_verified': True, 'run_id': a.output.name}
                atomic_json(receipt, record)
                with mutex:
                    entry.update(status='completed', received_raw_bytes=count)
                    ledger['received_raw_bytes'] += count
                    ledger['complete_files'].append(record)
                    publish()
                    if len(ledger['complete_files']) % 10 == 0:
                        print(json.dumps({'downloaded': len(ledger['complete_files']), 'raw_GiB_charged': ledger['raw_bytes_charged'] / 2**30, 'compressed_MiB': sum(r['compressed_bytes'] for r in ledger['complete_files']) / 2**20}), flush=True)
                return
            except Exception as exc:
                status = getattr(getattr(exc, 'response', None), 'status_code', None)
                if status in (429, 503):
                    limited.set()
                with mutex:
                    entry.update(status='failed', received_raw_bytes=count, error_type=type(exc).__name__, http_status=status)
                    ledger['received_raw_bytes'] += count
                    ledger['throttle_reduction'] = limited.is_set()
                    publish()
                # Retain failed partial source in place for inspection. It is
                # never parsed as a finished replay and never overwrites data.
                if attempt == 3 or isinstance(exc, (ValueError, TimeoutError)) or status in (401, 403, 404):
                    raise
                time.sleep(min(2**attempt, max(0, deadline - time.time() - 100)))
            finally:
                if response is not None:
                    response.close()
                if gate:
                    gate.release()

    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {pool.submit(fetch, row): row for row in rows}
        for future in as_completed(futures):
            try:
                future.result()
            except Exception as exc:
                with mutex:
                    ledger['failed_files'].append({'episode_id': futures[future]['episode_id'], 'error_type': type(exc).__name__})
                    publish()
    for client in clients:
        client.__exit__(None, None, None)
    atomic_json(a.output / 'metrics.json', {'at': utcnow(), 'complete': len(ledger['complete_files']) == len(rows), 'requested': len(rows), 'downloaded': len(ledger['complete_files']), 'failed': len(ledger['failed_files']), 'raw_bytes_charged': ledger['raw_bytes_charged'], 'received_raw_bytes': ledger['received_raw_bytes'], 'compressed_bytes': sum(r['compressed_bytes'] for r in ledger['complete_files']), 'training_started': False})
    if ledger['failed_files']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
