"""Byte-exact compact return for the isolated representative comparison."""
from contextlib import contextmanager
import gzip
import hashlib
import os
from pathlib import Path
import time
import zipfile

from .io import read_json, sha256
from .pf1_background import verify_bundle, verify_rollout
from .server_workspace import inside


COMPACT_PROTOCOL = 'PF1_regular_compact_original_bytes_v1'


def original_representations(job):
    metrics = read_json(job/'metrics.json')
    recovered = {}
    compressed = {}
    for generation in range(1, metrics['checkpoint_generations']+1):
        bundle = read_json(job/'prediction-server-receipts'/f'{generation:06}.json')['bundle']
        expected = f'prediction-checkpoints/{generation:06}.zip'
        if bundle['relative_path'] != expected or bundle['generation'] != generation:
            raise ValueError('Invalid checkpoint archive reference')
        descriptor = bundle['descriptor']
        encoded = inside(job, job/expected)
        raw = encoded.with_suffix('.pt')
        compressed[raw] = (encoded, bundle)
        recovered[raw] = (encoded, descriptor['checkpoint_bytes'], descriptor['checkpoint_sha256'])
    for row in metrics['archive_rows']:
        sid = row['series_id']
        raw_name, gzip_name = f'rollouts-original/{sid:06}.pt', f'control/native-pilot-output/rollouts/{sid:06}.pt.gz'
        if row['relative_path'] != gzip_name or row['original_source_relative_path'] != raw_name:
            raise ValueError('Invalid complete BO3 archive reference')
        raw, encoded = inside(job, job/raw_name), inside(job, job/gzip_name)
        if raw in recovered:
            raise ValueError('Duplicate original archive reference')
        compressed[raw] = (encoded, row)
        recovered[raw] = (encoded, row['original_bytes'], row['original_sha256'])
    return recovered, compressed


def pack_regular(job, archive, maximum_bytes):
    """Package a terminal trial. Raw originals remain present on the server."""
    began = time.process_time()
    job, archive = Path(job).resolve(), Path(archive).resolve()
    if archive.parent != job or archive.exists():
        raise ValueError('Compact package must be a new archive in the exact job')
    originals, compressed = original_representations(job)
    for raw, (encoded, receipt) in compressed.items():
        if encoded.suffix == '.zip':
            verify_bundle(encoded, receipt, raw)
        else:
            verify_rollout(encoded, receipt, raw)
    files = []
    for item in sorted(job.rglob('*')):
        name = item.relative_to(job)
        if name.parts[0] == 'tmp' or (name.parts[0] == 'control' and name.parts[:2] != ('control','native-pilot-output')):
            continue
        if item.is_symlink():
            raise ValueError('Compact package refuses symlink members')
        if item.is_file() and item not in originals:
            inside(job, item)
            files.append(name)
    # ZIP_STORED keeps the forecast bounded by exact bytes and the ZIP headers.
    forecast = sum((job/name).stat().st_size + 240 + 2*len(name.as_posix().encode('utf-8')) for name in files) + 1024
    if forecast > maximum_bytes:
        raise ValueError('Compact package exceeds the frozen archive envelope')
    with zipfile.ZipFile(archive, 'x', compression=zipfile.ZIP_STORED) as payload:
        for name in files:
            payload.write(job/name, name.as_posix())
    with archive.open('r+b') as payload:
        os.fsync(payload.fileno())
    if archive.stat().st_size > maximum_bytes:
        raise RuntimeError('Compact archive exceeded its cap')
    return {'archive_protocol': COMPACT_PROTOCOL, 'files': [name.as_posix() for name in files],
            'bytes': archive.stat().st_size, 'sha256': sha256(archive),
            'reconstructible_original_count': len(originals), 'server_archive_CPU_seconds': time.process_time()-began}


@contextmanager
def open_original(encoded):
    if encoded.suffix == '.zip':
        with zipfile.ZipFile(encoded) as package, package.open('state.pt') as source:
            yield source
    else:
        with gzip.open(encoded, 'rb') as source:
            yield source


def restore_original_representations(output):
    """Recreate raw originals after safe extraction of the verified compact package."""
    output = Path(output).resolve()
    originals, _ = original_representations(output)
    for raw, (encoded, raw_bytes, digest) in originals.items():
        if raw.exists():
            if raw.stat().st_size != raw_bytes or sha256(raw) != digest:
                raise ValueError('Previously reconstructed original does not match its receipt')
            continue
        raw.parent.mkdir(parents=True, exist_ok=True)
        partial = raw.with_suffix('.pt.partial')
        seen = 0
        actual = hashlib.sha256()
        with open_original(encoded) as source, partial.open('xb') as destination:
            while block := source.read(262144):
                seen += len(block)
                if seen > raw_bytes:
                    raise ValueError('Reconstructed original exceeds its expected byte count')
                actual.update(block)
                destination.write(block)
            destination.flush()
            os.fsync(destination.fileno())
        if seen != raw_bytes or actual.hexdigest() != digest:
            raise ValueError('Reconstructed original does not match its receipt')
        os.replace(partial, raw)
