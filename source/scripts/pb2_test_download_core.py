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
from datetime import timezone
from email.utils import parsedate_to_datetime
import math

ROOT = Path(os.environ.get('PTCG_PB1_PROJECT_ROOT', Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from ptcg_lab.io import atomic_json, read_json, sha256, utcnow


class DeferredDownload(RuntimeError):
    pass


def retry_after_seconds(value, now=None):
    now = time.time() if now is None else now
    try:
        delay = float(value)
        if not math.isfinite(delay):
            raise ValueError('Nonfinite retry delay')
    except (TypeError, ValueError):
        try:
            parsed = parsedate_to_datetime(value)
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            delay = parsed.timestamp()-now
        except (TypeError, ValueError, OverflowError):
            delay = 180
    return max(60., delay)


def cumulative_attempt_limit(history, forward_zero_byte_429=False, *, controller_interrupted=False):
    def eligible(row):
        return row.get('received_raw_bytes') == 0 and ((row.get('status') == 'failed' and row.get('http_status') == 429) or (controller_interrupted and row.get('status') == 'started'))
    if forward_zero_byte_429 and len(history) == 3 and all(eligible(r) for r in history):
        return 4
    return 3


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
    assert config['connections'] in (1, 2, 4) and config['attempts_per_file_max'] == 3
    repair = config.get('rate_limit_repair')
    if repair:
        if sha256(ROOT / repair['path']) != repair['sha256']:
            raise ValueError('Rate-limit forward repair proof changed')
        spec = read_json(ROOT / repair['path'])
        if config['connections'] != 1 or config.get('minimum_request_interval_seconds') != 3 or not config.get('service_probe') or not spec['old_attempts_and_fees_retained']:
            raise ValueError('Rate-limit recovery transport differs')
    interrupted_ids = set()
    if config.get('controller_interrupted_supplement'):
        supplement = config['controller_interrupted_supplement']
        if sha256(ROOT / supplement['path']) != supplement['sha256']:
            raise ValueError('Exact controller-terminated request proof changed')
        interrupted_ids = set(read_json(ROOT / supplement['path'])['exact_episode_ids'])
    rows = config['episodes']
    assert all(str(r['episode_id']).isdigit() for r in rows)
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
    abort_requests = threading.Event()
    serial_gate = threading.Lock()
    pace_gate = threading.Lock()
    next_request = 0.
    folder = ROOT / 'research/public_sources/PB1/replays'
    folder.mkdir(parents=True, exist_ok=True)
    ledger = {'at': utcnow(), 'raw_bytes_charged': 0, 'received_raw_bytes': 0, 'attempts': [], 'complete_files': [], 'failed_files': [], 'deferred_files': [], 'service_probes': [], 'rate_limit_events': [], 'initial_connections': config['connections'], 'throttle_reduction': False}
    previous_attempts = Counter()
    previous_events = {}
    clients = []
    for run_id in read_json(ROOT / 'research/autonomy/state.json')['forward_phases']['PB2']['data_job_ids']:
        prior = ROOT / 'runs' / run_id / 'download-accounting.json'
        if prior.exists() and run_id != a.output.name:
            for entry in read_json(prior)['attempts']:
                previous_attempts[str(entry['episode_id'])] += 1
                previous_events.setdefault(str(entry['episode_id']), []).append(entry)
    from ptcg_lab.server_workspace import logical_bytes
    baseline = logical_bytes(ROOT)
    initial_retained = sum(p.stat().st_size for p in folder.glob('*') if p.is_file())
    local_hard_limit = int(policy['budget']['new_workspace_artifacts_gib_max']*2**30)

    def publish():
        ledger['at'] = utcnow()
        atomic_json(a.output / 'download-accounting.json', ledger)

    def stop_gate():
        if abort_requests.is_set():
            raise DeferredDownload('Global service stop; no further source request')
        stop = ROOT / 'research/autonomy/STOP'
        if stop.exists() and read_json(stop).get('phase') != 'NT1':
            abort_requests.set()
            raise DeferredDownload('A newer user stop applies')

    def pace_request():
        nonlocal next_request
        stop_gate()
        with pace_gate:
            interval = float(config.get('minimum_request_interval_seconds', 0))
            assert 0 <= interval <= 3
            delay = max(0., next_request-time.monotonic())
            if time.time()+delay > deadline-30:
                raise DeferredDownload('Request pacing reached original deadline')
            if delay:
                time.sleep(delay)
            stop_gate()
            next_request = time.monotonic()+interval

    def bounded_client(api):
        client = api.build_kaggle_client()
        client.__enter__()
        session = client.http_client()._session
        original_send = session.send
        def send(request, **settings):
            remaining = min(30., deadline-time.time()-10)
            if remaining <= 0:
                raise TimeoutError('Original HTTP request deadline')
            settings['timeout'] = (min(10., remaining), remaining)
            return original_send(request, **settings)
        session.send = send
        return client

    def rate_limit(response):
        header = response.headers.get('Retry-After')
        delay = retry_after_seconds(header)
        abort_requests.set()
        limited.set()
        return {'at': utcnow(), 'status': 429, 'retry_after_header': str(header)[:80], 'minimum_resume_unix': time.time()+delay, 'minimum_wait_seconds': delay, 'all_further_source_requests_stopped': True}

    if config.get('service_probe'):
        probe = config['service_probe']
        response = None
        client = bounded_client(api)
        try:
            pace_request()
            request = ApiDownloadDatasetRequest()
            request.owner_slug, request.dataset_slug = probe['source'].split('/')
            request.dataset_version_number = int(probe['dataset_version'])
            request.file_name = 'manifest.csv'
            request.raw = True
            response = client.datasets.dataset_api_client.download_dataset(request)
            response.raise_for_status()
            data = bytearray()
            for block in response.iter_content(chunk_size=64*1024):
                data.extend(block)
                if len(data) > 16*2**20 or time.time() > deadline-30:
                    raise ValueError('Metadata service probe cap/deadline')
            if hashlib.sha256(data).hexdigest() != probe['sha256']:
                raise ValueError('Pinned official service probe manifest differs')
            (a.output / 'service-probe-manifest.csv').write_bytes(data)
            ledger['service_probes'].append({'at': utcnow(), 'http_status': 200, 'bytes': len(data), 'sha256': probe['sha256']})
            publish()
        except Exception as exc:
            error_response = getattr(exc, 'response', None)
            if response is None:
                response = error_response
            status = getattr(error_response, 'status_code', None)
            ledger['service_probes'].append({'at': utcnow(), 'http_status': status, 'error_type': type(exc).__name__})
            if status == 429:
                ledger['rate_limit_events'].append(rate_limit(exc.response))
            publish()
            atomic_json(a.output / 'metrics.json', {'at': utcnow(), 'complete': False, 'service_unavailable': True, 'replay_requests_sent': 0, 'requested': len(rows), 'downloaded': 0, 'raw_bytes_charged': 0})
            raise SystemExit(75)
        finally:
            if response is not None:
                response.close()
            client.__exit__(None, None, None)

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
        stop_gate()
        first_attempt = previous_attempts[str(row['episode_id'])] + 1
        maximum = cumulative_attempt_limit(previous_events.get(str(row['episode_id']), []), bool(repair), controller_interrupted=str(row['episode_id']) in interrupted_ids)
        if first_attempt > maximum:
            raise DeferredDownload('Cumulative file attempt limit exhausted; original failures retained')
        for attempt in range(first_attempt, maximum+1):
            if time.time() > deadline - 100:
                raise TimeoutError('No new transfer within closing reserve')
            pace_request()
            # A retry is conservatively charged the full source length before
            # receiving bytes; an interrupted process cannot underbook it.
            with mutex:
                if ledger['raw_bytes_charged'] + expected > remaining:
                    raise RuntimeError('Original cumulative raw download cap')
                retained = sum(p.stat().st_size for p in folder.glob('*') if p.is_file())
                assert baseline + retained - initial_retained + 4 * 256 * 2**20 + 64 * 2**20 < local_hard_limit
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
                    local.client = bounded_client(local.api)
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
                            stop_gate()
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
                error_response = getattr(exc, 'response', None)
                if response is None:
                    response = error_response
                status = getattr(error_response, 'status_code', None)
                if status in (429, 503):
                    limited.set()
                with mutex:
                    entry.update(status='failed', received_raw_bytes=count, error_type=type(exc).__name__, http_status=status)
                    ledger['received_raw_bytes'] += count
                    ledger['throttle_reduction'] = limited.is_set()
                    if status == 429:
                        ledger['rate_limit_events'].append(rate_limit(exc.response))
                    publish()
                # Retain failed partial source in place for inspection. It is
                # never parsed as a finished replay and never overwrites data.
                if status == 429:
                    raise DeferredDownload('HTTP429 stopped the whole source queue') from None
                if attempt == maximum or isinstance(exc, (ValueError, TimeoutError, DeferredDownload)) or status in (401, 403, 404):
                    raise
                time.sleep(min(2**attempt, max(0, deadline - time.time() - 100)))
            finally:
                if response is not None:
                    response.close()
                if gate:
                    gate.release()

    with ThreadPoolExecutor(max_workers=config['connections']) as pool:
        futures = {pool.submit(fetch, row): row for row in rows}
        for future in as_completed(futures):
            try:
                future.result()
            except Exception as exc:
                with mutex:
                    field = 'deferred_files' if isinstance(exc, DeferredDownload) else 'failed_files'
                    ledger[field].append({'episode_id': futures[future]['episode_id'], 'error_type': type(exc).__name__, 'reason': str(exc)[:160] if isinstance(exc, DeferredDownload) else None})
                    publish()
    for client in clients:
        client.__exit__(None, None, None)
    atomic_json(a.output / 'metrics.json', {'at': utcnow(), 'complete': len(ledger['complete_files']) == len(rows), 'requested': len(rows), 'downloaded': len(ledger['complete_files']), 'failed': len(ledger['failed_files']), 'deferred': len(ledger['deferred_files']), 'raw_bytes_charged': ledger['raw_bytes_charged'], 'received_raw_bytes': ledger['received_raw_bytes'], 'compressed_bytes': sum(r['compressed_bytes'] for r in ledger['complete_files']), 'training_started': False})
    if ledger['deferred_files']:
        raise SystemExit(75)
    if ledger['failed_files']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
