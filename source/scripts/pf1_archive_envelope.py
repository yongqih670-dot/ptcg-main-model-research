"""Measure a lossless compact return envelope using original PF1 update artifacts."""
import gzip
import hashlib
import json
import math
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ptcg_lab.io import atomic_json, read_json, sha256, utcnow
from ptcg_lab.pf1_background import verify_bundle, verify_rollout


PROBE = ROOT / 'runs/20261120T103213Z_pf1-native-timing_55074a'
BASELINE = PROBE / 'S4_REPRESENTATIVE_HISTORICAL_BASELINE.json'


def members(source, metrics, window):
    items = {}
    for generation in range(window['start_generation']+1, window['end_generation']+1):
        path = source / 'prediction-recovery' / f'{generation:06}'
        bundle = read_json(path/'LOCAL_FULL_ACK.json')['checkpoint_bundle']
        package = path/'bundle.zip'
        verify_bundle(package, bundle, path/'state.pt')
        descriptor = bundle['descriptor']
        items[f'checkpoints/{generation:06}.zip'] = (package, descriptor['checkpoint_bytes'], descriptor['checkpoint_sha256'])
    for row in metrics['rollout_objects'][window['series_first']:window['series_last']+1]:
        path = ROOT / row['canonical_path']
        verify_rollout(path, row)
        items[f"bo3/{row['series_id']:06}.pt.gz"] = (path, row['original_bytes'], row['original_sha256'])
    return items


def measure(items, output):
    started = time.monotonic()
    with zipfile.ZipFile(output, 'x', compression=zipfile.ZIP_STORED) as package:
        for name, (path, _, _) in items.items():
            package.write(path, name)
    pack_seconds = time.monotonic()-started
    started = time.monotonic()
    with zipfile.ZipFile(output) as package:
        if package.namelist() != list(items):
            raise ValueError('Compact archive member inventory differs')
        for name, (path, raw_bytes, raw_sha) in items.items():
            with package.open(name) as encoded:
                if hashlib.file_digest(encoded, 'sha256').hexdigest() != sha256(path):
                    raise ValueError(f'Encoded member changed at {name}')
                encoded.seek(0)
                if name.endswith('.zip'):
                    with zipfile.ZipFile(encoded) as bundle, bundle.open('state.pt') as raw:
                        seen_size, seen_sha = digest_stream(raw)
                else:
                    with gzip.GzipFile(fileobj=encoded) as raw:
                        seen_size, seen_sha = digest_stream(raw)
                if (seen_size, seen_sha) != (raw_bytes, raw_sha):
                    raise ValueError(f'Original member changed at {name}')
    return {'compact_archive_bytes': output.stat().st_size, 'compact_archive_sha256': sha256(output),
            'members_verified_encoded_and_original_SHA': len(items), 'build_wall_seconds': pack_seconds,
            'verify_wall_seconds': time.monotonic()-started}


def digest_stream(stream):
    size = 0
    digest = hashlib.sha256()
    while block := stream.read(262144):
        size += len(block)
        digest.update(block)
    return size, digest.hexdigest()


def main(output):
    started = time.monotonic()
    started_cpu = time.process_time()
    if output.exists():
        raise FileExistsError(output)
    historical = read_json(BASELINE)
    source = ROOT/'runs'/historical['source_run']
    metrics = read_json(source/'metrics.json')
    windows = []
    with TemporaryDirectory(dir=ROOT/'tmp', prefix='pf1-archive-envelope-') as temp:
        for window in historical['windows']:
            items = members(source, metrics, window)
            encoded_bytes = sum(path.stat().st_size for path, _, _ in items.values())
            raw_bytes = sum(size for _, size, _ in items.values())
            result = measure(items, Path(temp)/f"update-{window['version']}.zip")
            windows.append({'historical_version':window['version'],'BO3':window['complete_BO3'],
                            'original_plus_encoded_server_bytes':raw_bytes+encoded_bytes, **result})
    transfer_paths = [PROBE/'RESUMED_TRANSFER.json']
    prior_parallel = ROOT/'runs/20261120T084120Z_pf1-parallel-pool-repair_842df2'
    transfer_paths += [prior_parallel/lane/'RESUMED_TRANSFER.json' for lane in ('single','dual')]
    rates = []
    for path in transfer_paths:
        record = read_json(path)
        rates.append({'path':path.relative_to(ROOT).as_posix(), 'sha256':sha256(path),
                      'received_bytes':record['bytes'],'wall_seconds':record['seconds'],
                      'end_to_end_bytes_per_second':record['bytes']/record['seconds']})
    slow = min(row['end_to_end_bytes_per_second'] for row in rates)
    maximum = max(row['compact_archive_bytes'] for row in windows)
    receipt = {'at':utcnow(),'historical_archive_source_SHA':sha256(BASELINE),'windows':windows,'prior_observed_transfers':rates,
               'largest_compact_archive_bytes':maximum, 'slowest_prior_full_transfers_bytes_per_second':slow,
               'estimated_transfer_only_seconds_plus30':math.ceil(1.3*maximum/slow),
               'estimate_excludes_new_server_package_serialization_and_job_runtime':True,
               'same_return_codec_required_in_both_arms':True,'temporary_envelopes_not_new_canonical_originals':True,
               'new_GPU_device_seconds':0,'real_multi_stage_ABBA_started':False,
               'local_process_CPU_seconds':time.process_time()-started_cpu,'local_elapsed_seconds':time.monotonic()-started}
    atomic_json(output, receipt)
    print(json.dumps({key:receipt[key] for key in ('largest_compact_archive_bytes', 'estimated_transfer_only_seconds_plus30',
                                                  'local_elapsed_seconds')}))


if __name__ == '__main__':
    main(Path(sys.argv[1]))
