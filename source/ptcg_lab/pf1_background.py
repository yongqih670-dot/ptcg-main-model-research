"""Server durability and reattachment contracts for the future PF1 parallel path."""
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import signal
import time
import zipfile

from .io import atomic_json, read_json, sha256, utcnow
from .pf1_checkpoint import Publications
from .server_workspace import inside, observed_bytes, owned_root

SERVER_SCHEMA = 'PF1_SERVER_DURABLE_PARALLEL_v1'


def sync_path(path):
    flags = os.O_RDONLY
    if path.is_dir():
        flags |= getattr(os, 'O_DIRECTORY', 0)
        if os.name != 'posix':  # Windows hosts only exercise receipt verification.
            return
    fd = os.open(path, flags)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def durable_json(path, value):
    atomic_json(path, value)
    sync_path(path.parent)
    sync_path(path.parent.parent)


def verify_bundle(package, bundle, full=None):
    descriptor = bundle['descriptor']
    if package.stat().st_size != bundle['bytes'] or sha256(package) != bundle['sha256']:
        raise ValueError('Checkpoint package SHA or size differs')
    with zipfile.ZipFile(package) as archive:
        if (sorted(archive.namelist()) != ['descriptor.json', 'state.pt'] or
                archive.getinfo('state.pt').file_size != descriptor['checkpoint_bytes'] or
                json.loads(archive.read('descriptor.json')) != descriptor):
            raise ValueError('Checkpoint package descriptor differs')
        with archive.open('state.pt') as stream:
            if hashlib.file_digest(stream, 'sha256').hexdigest() != descriptor['checkpoint_sha256']:
                raise ValueError('Checkpoint state SHA differs')
    if full is not None and (full.stat().st_size != descriptor['checkpoint_bytes'] or
                             sha256(full) != descriptor['checkpoint_sha256']):
        raise ValueError('Standalone checkpoint state differs')


def verify_rollout(encoded, row, original=None):
    if encoded.stat().st_size != row['encoded_bytes'] or sha256(encoded) != row['encoded_sha256']:
        raise ValueError('Encoded complete BO3 bytes differ')
    digest, length = hashlib.sha256(), 0
    with gzip.open(encoded, 'rb') as stream:
        while block := stream.read(262144):
            length += len(block)
            if length > row['original_bytes']:
                raise ValueError('Complete BO3 exceeds its original size')
            digest.update(block)
    if length != row['original_bytes'] or digest.hexdigest() != row['original_sha256']:
        raise ValueError('Decoded complete BO3 is not byte identical')
    if original is not None and (original.stat().st_size != length or sha256(original) != digest.hexdigest()):
        raise ValueError('Retained raw complete BO3 differs')


def verify_returned_bundle(package, receipt, expected_identity, expected_binding):
    if (receipt['schema'] != SERVER_SCHEMA or receipt['identity'] != expected_identity or
            receipt['local_archive_pending'] is not True or receipt['local_ACK_created'] is not False or
            receipt['bundle']['descriptor']['binding'] != expected_binding):
        raise ValueError('Server recovery receipt belongs to a different invocation or experiment')
    verify_bundle(package, receipt['bundle'])


def finish_local_return(staging, terminal, metrics, expected_identity, expected_binding):
    """Reconcile a downloaded terminal run. The caller supplies an owned return folder."""
    if (terminal['identity'] != expected_identity or terminal['terminal_and_empty'] is not True or
            metrics['service_identity'] != expected_identity or metrics['recovery_mode'] != SERVER_SCHEMA or
            metrics['local_archive_pending'] is not True):
        raise ValueError('Local archive requires the exact terminal and empty service')
    staging = Path(staging).resolve()
    latest = metrics['checkpoint_bundle']
    generation = latest['generation']
    if type(generation) is not int or generation < 2:
        raise ValueError('Two complete recovery points are required')
    points = []
    for i in (generation - 1, generation):
        receipt = read_json(inside(staging, staging / 'prediction-server-receipts' / f'{i:06}.json'))
        bundle = receipt['bundle']
        if (bundle['generation'] != i or bundle['descriptor']['generation'] != i or
                bundle['relative_path'] != f'prediction-checkpoints/{i:06}.zip' or
                (i == generation and bundle != latest)):
            raise ValueError('Returned checkpoint sequence or latest bundle differs')
        package = inside(staging, staging / bundle['relative_path'])
        verify_returned_bundle(package, receipt, expected_identity, expected_binding)
        points.append({'generation': i, 'package_sha256': bundle['sha256'],
                       'state_sha256': bundle['descriptor']['checkpoint_sha256']})
    rows = metrics['rollout_objects']
    if len(rows) != metrics['BO3_cursor']:
        raise ValueError('Local return does not contain the complete BO3 prefix')
    for i, row in enumerate(rows):
        if row['series_id'] != i or row['arm'] != expected_binding['arm']:
            raise ValueError('Returned complete BO3 identities differ')
        encoded = inside(staging, staging / row['relative_path'])
        verify_rollout(encoded, row)
    result = {'schema': 'PF1_PARALLEL_LOCAL_FULL_RETURN_v1', 'local_full_archive_verified': True,
              'identity': expected_identity, 'checkpoint_points': points, 'verified_complete_BO3': len(rows),
              'at': utcnow()}
    path = staging / 'LOCAL_FULL_RETURN.json'
    if path.exists():
        previous = read_json(path)
        if any(previous[k] != v for k, v in result.items() if k != 'at'):
            raise ValueError('Conflicting previous local return receipt')
        return previous
    durable_json(path, result)
    return result


def invocation(job):
    group = next(line[3:] for line in Path('/proc/self/cgroup').read_text().splitlines() if line.startswith('0::'))
    unit = 'ptcg-hybrid-prepare-cpu-' + job.name.rsplit('_', 1)[-1] + '.service'
    invocation_id = os.environ['INVOCATION_ID']
    if group.rsplit('/', 1)[-1] != unit or not re.fullmatch('[0-9a-f]{32}', invocation_id):
        raise RuntimeError('Expected exact owned user service invocation')
    return {'unit': unit, 'invocation_id': invocation_id,
            'boot_id': Path('/proc/sys/kernel/random/boot_id').read_text().strip()}


def validate_parallel_selection(scope, parameters, qualification):
    """Keep speed-based selection separate from a frozen, explicit cost tradeoff."""
    if qualification.get('end_to_end_speed_passed') is True:
        return
    if (scope.get('parallel_selection') != 'explicit_cost_tradeoff' or
            parameters.get('parallel_selection') != scope['parallel_selection']):
        raise ValueError('Parallel performance is unqualified for speed-based selection')
    comparison = qualification.get('same_input_comparison', {})
    parallel_mode = 'triple' if len(parameters.get('parallel_gpus', ())) == 3 else 'dual'
    for mode in ('single', parallel_mode):
        result = comparison.get(mode, {})
        for name in ('end_to_end_seconds', 'GPU_device_seconds'):
            value = result.get(name)
            if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
                raise ValueError(f'Parallel cost tradeoff lacks measured {mode} {name}')


def contract(root, parameters):
    ref = parameters['parallel_contract']
    path = inside(root, root / ref['path'])
    if sha256(path) != ref['sha256']:
        raise ValueError('Parallel admission file SHA differs')
    scope = read_json(path)
    bindings = ('parallel_gpus', 'initial_origin', 'resume', 'arm', 'engineering_only',
                'job_seconds_max', 'protocol', 'feature_schema', 'source_hashes',
                'parallel_arena_library', 'reserved_future_bytes', 'work_deadline_unix', 'deadline_unix',
                'CPU_cores', 'hs1_storage_profile', 'output_folder', 'target_effective_unique')
    if (scope['schema'] != 'PF1_parallel_background_admission_v1' or
            scope['checkpoint_mode'] != 'server_durable_local_return_pending' or
            any(k not in scope or scope[k] != parameters.get(k) for k in bindings)):
        raise ValueError('Parallel admission does not bind the exact job and resources')
    reserved_gpu_seconds = len(parameters['parallel_gpus']) * parameters['job_seconds_max']
    if type(scope['reserved_GPU_seconds']) is not int or scope['reserved_GPU_seconds'] != reserved_gpu_seconds:
        raise ValueError('Parallel budget must reserve GPU count times wall limit')
    if not parameters['engineering_only']:
        qualification = scope['parallel_GPU_qualification']
        proof = inside(root, root / qualification['path'])
        if sha256(proof) != qualification['sha256']:
            raise ValueError('GPU qualification receipt SHA differs')
        value = read_json(proof)
        for key in ('parallel_gpus', 'source_hashes', 'parallel_arena_library', 'arm', 'protocol', 'feature_schema'):
            if value.get(key) != parameters[key]:
                raise ValueError(f'GPU qualification scope differs: {key}')
        if (value.get('CPU_cores', 2) != parameters['CPU_cores'] or
                value.get('parallel_cpu_profile') != parameters.get('parallel_cpu_profile') or
                scope.get('parallel_cpu_profile') != parameters.get('parallel_cpu_profile')):
            raise ValueError('GPU qualification does not cover the requested CPU cap and topology')
        for key in ('accepted', 'same_input_PPO_and_Adam', 'two_cold_recoveries', 'fixed_VRAM_residency',
                    'disconnect_exit_and_local_return'):
            if value.get(key) is not True:
                raise ValueError(f'GPU qualification missing: {key}')
        validate_parallel_selection(scope, parameters, value)
    return scope


class BackgroundPublications(Publications):
    def __init__(self, job, output, binding, model, opt, stream, parameters, identity):
        super().__init__(job, output, binding, model, opt, stream)
        self.parameters = parameters
        self.identity = identity
        self.root = owned_root(parameters['project_root'], parameters['project_id'])
        self.storage = parameters['hs1_storage_profile']
        self.last_storage = 0.
        self.durable_bundle = None

    def check(self):
        if time.time() >= self.parameters['deadline_unix'] - 55:
            raise TimeoutError('Server job deadline reached')
        if time.monotonic() - self.last_ack >= 740:
            raise TimeoutError('No verified server recovery point before the 740-second reserve')
        if shutil.disk_usage(self.root).free < 20 * 2**30 + 256 * 2**20:
            raise OSError('Physical storage reserve reached')
        if time.monotonic() - self.last_storage >= 60:
            used, _, _ = observed_bytes(self.root, self.storage, completion_cache=True)
            if used + 256 * 2**20 > self.storage['hard_max_bytes']:
                raise OSError('Project storage reserve reached')
            self.last_storage = time.monotonic()

    def progress(self, state, extra=None):
        super().progress(state, {'recovery_mode': SERVER_SCHEMA, 'local_archive_pending': True,
                                'server_durable_generation': self.last_acked,
                                'server_durable_checkpoint_bundle': self.durable_bundle,
                                'service_identity': self.identity, **(extra or {})})

    def publish(self, state, model=None, opt=None, force=False):
        before = self.generation
        super().publish(state, model, opt, force)
        if before == self.generation:
            return
        package = inside(self.job, self.job / self.latest['relative_path'])
        full = package.with_suffix('.pt')
        verify_bundle(package, self.latest, full)
        for path in (full, package, package.parent):
            sync_path(path)
        self.check()
        committed = time.monotonic()
        receipt = {'schema': SERVER_SCHEMA, 'at': utcnow(), 'identity': self.identity,
                   'bundle': self.latest, 'server_committed_monotonic': committed,
                   'local_archive_pending': True, 'local_ACK_created': False}
        path = self.job / 'prediction-server-receipts' / f'{self.generation:06}.json'
        if path.exists():
            raise FileExistsError(path)
        durable_json(path, receipt)
        self.check()
        self.last_ack = committed
        self.last_acked = self.generation
        self.durable_bundle = self.latest
        self.timeline.append({'generation': self.generation, 'SERVER_DURABLE_monotonic': committed,
                              'local_archive_pending': True})
        signal.setitimer(signal.ITIMER_REAL, max(.001, 800 - (time.monotonic() - committed)))
        durable_json(self.output / 'recovery-timeline.json', {'records': self.timeline,
                         'hard_gap_seconds': 800, 'mode': SERVER_SCHEMA})
        self.progress(state)

    def keep_rollout(self, row):
        encoded = inside(self.job, self.job / row['relative_path'])
        original = inside(self.job, self.job / row['original_source_relative_path'])
        verify_rollout(encoded, row, original)
        for path in (encoded, original, encoded.parent, encoded.parent.parent, original.parent, self.job):
            sync_path(path)
        path = self.job / 'rollout-server-receipts' / f"{row['series_id']:06}.json"
        if path.exists():
            raise FileExistsError(path)
        durable_json(path, {'schema': SERVER_SCHEMA, 'identity': self.identity, 'rollout_object': row,
                            'local_archive_pending': True, 'local_ACK_created': False})
