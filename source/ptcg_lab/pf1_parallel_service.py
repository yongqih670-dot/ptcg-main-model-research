"""Future bounded user service for a prepared, admitted PF1 parallel capsule."""
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import time

from .fixed_cuda import gpu_plan, probe
from .hs3_training_contract import WORKLOAD as HS3_WORKLOAD, WORKER as HS3_WORKER, verify_admission as hs3_admission
from .io import read_json, sha256
from .pf1_background import SERVER_SCHEMA, contract, durable_json, finish_local_return
from .pf1_cpu_quota import MEMORY_MAX_BYTES, check_cpu_headroom, cpu_allocation
from .server_workspace import inside, observed_bytes, owned_root
from .systemd_job import inspect_service, terminal, user_manager_environment


def representative_limits(parameters):
    """Require an independently recorded forward authorization for this exact scope."""
    authorization = parameters.get('representative_authorization', {})
    digest = hashlib.sha256(json.dumps(authorization, sort_keys=True, ensure_ascii=False,
                                       separators=(',', ':')).encode('utf-8')).hexdigest()
    if (authorization.get('schema') != 'PF1_representative_forward_authorization_v1'
            or authorization.get('approved_by_user') is not True
            or not re.fullmatch('[0-9a-f-]{36}', authorization.get('direct_message_id', ''))
            or not re.fullmatch('[0-9a-f]{64}', authorization.get('bounds_sha256', ''))
            or authorization.get('cases') != ['baseline', 'candidate', 'candidate', 'baseline']
            or authorization.get('GPU_seconds_per_case') != 3000
            or authorization.get('GPU_device_seconds_total') != 12000
            or authorization.get('CPU_only_wall_seconds_total') != 3900
            or authorization.get('wall_seconds_total') != 15900
            or authorization.get('server_capacity_GiB') != 409
            or authorization.get('formal_enablement') is not False
            or parameters.get('representative_authorization_digest') != digest):
        raise ValueError('An independently approved representative authorization is required')
    if (parameters.get('workload') != 'regular_8192_one_update_v1' or parameters.get('engineering_only') is not True
            or parameters.get('comparison_mode') != 'native_e2e' or parameters.get('CPU_cores') != 2
            or parameters.get('job_seconds_max') != authorization['GPU_seconds_per_case']
            or (type(parameters.get('representative_ordinal')) is not int or not 1 <= parameters['representative_ordinal'] <= 4)
            or parameters.get('hs1_storage_profile', {}).get('hard_max_bytes') != authorization['server_capacity_GiB'] * 2**30
            or parameters.get('hs1_storage_profile', {}).get('free_reserve_bytes') != 20 * 2**30):
        raise ValueError('Representative case differs from the exact approved bounds')
    return authorization


def service_command(parameters, now):
    cards = gpu_plan(parameters)
    root = PurePosixPath(parameters['project_root'])
    job = PurePosixPath(parameters['job'])
    if (not root.is_absolute() or job.parent != root / 'jobs' or '..' in job.parts or
            not re.fullmatch(r'[a-zA-Z0-9_-]+_[a-f0-9]{6}', job.name)):
        raise ValueError('Invalid owned job path')
    cores, seconds = cpu_allocation(parameters, len(cards)), parameters['job_seconds_max']
    deadline, work_deadline = parameters['deadline_unix'], parameters['work_deadline_unix']
    cap = 1800 if parameters['engineering_only'] else 28800
    if parameters.get('workload') == 'regular_8192_one_update_v1':
        cap = representative_limits(parameters)['GPU_seconds_per_case']
    smoke = parameters.get('smoke_only', False)
    if smoke and not (parameters['engineering_only'] is True and parameters.get('comparison_mode') == 'dual'
                      and seconds == 180):
        raise ValueError('Invalid fixed-pool probe scope')
    if (type(seconds) is not int or
            not 60 < deadline - now - 60 <= seconds <= cap or
            not now < work_deadline <= deadline - (85 if smoke else 300)):
        raise ValueError('Invalid bounded CPU quota or job deadlines')
    comparison = parameters.get('comparison_mode')
    if comparison is not None and (parameters['engineering_only'] is not True or
                                   len(cards) != {'single': 1, 'dual': 2, 'triple': 3, 'native_e2e': 1}.get(comparison)):
        raise ValueError('Invalid engineering comparison scope')
    control = job / 'control'
    unit = 'ptcg-hybrid-prepare-cpu-' + job.name.rsplit('_', 1)[-1] + '.service'
    props = {'StandardInput': 'null', 'StandardOutput': 'append:' + str(job / 'stdout.log'),
             'StandardError': 'append:' + str(job / 'stderr.log'),
             'RuntimeMaxSec': str(int(deadline - now) - 60), 'TimeoutStopSec': '45s',
             'KillMode': 'control-group', 'SendSIGKILL': 'yes', 'Restart': 'no',
             'MemoryMax': str(MEMORY_MAX_BYTES), 'MemorySwapMax': '0', 'TasksMax': '128',
             'CPUQuota': str(cores * 100) + '%', 'CPUWeight': '20', 'Nice': '10', 'UMask': '0077'}
    env = {'CUDA_VISIBLE_DEVICES': ','.join(card['uuid'] for card in cards),
           'CUBLAS_WORKSPACE_CONFIG': ':4096:8',
           'PYTORCH_ALLOC_CONF': 'backend:native,expandable_segments:False',
           'PYTHONDONTWRITEBYTECODE': '1', 'PYTHONNOUSERSITE': '1', 'OMP_NUM_THREADS': '1',
           'MKL_NUM_THREADS': '1', 'OPENBLAS_NUM_THREADS': '1',
           'HOME': str(job / 'tmp/home'), 'TMPDIR': str(job / 'tmp'),
           'XDG_CACHE_HOME': str(job / 'tmp/cache'), 'CUDA_CACHE_PATH': str(job / 'tmp/cuda')}
    args = ['systemd-run', '--user', '--quiet', '--unit=' + unit, '--service-type=exec',
            '--expand-environment=no', '--remain-after-exit', '--working-directory=' + str(control)]
    args += [f'--property={k}={v}' for k, v in props.items()]
    args += [f'--setenv={k}={v}' for k, v in env.items()]
    worker = 'scripts/pf1_parallel_acceptance_worker.py' if comparison else 'scripts/pf1_parallel_worker.py'
    if comparison == 'native_e2e':
        worker = 'scripts/pf1_e2e_worker.py'
    if parameters.get('workload') == HS3_WORKLOAD:
        if comparison or smoke or parameters['case'] != 'HS3_branch_training':
            raise ValueError('Invalid HS3 background job scope')
        worker = HS3_WORKER
    return unit, args + [str(root / '.venv/bin/python'), '-B', str(control / worker),
                         str(job / 'parameters.json')]


def read_handle(unit):
    props = inspect_service(unit)
    if props.get('LoadState') != 'loaded' or not re.fullmatch('[0-9a-f]{32}', props.get('InvocationID', '')):
        raise RuntimeError('Owned service invocation could not be identified')
    identity = {'unit': unit, 'invocation_id': props['InvocationID'],
                'boot_id': Path('/proc/sys/kernel/random/boot_id').read_text().strip()}
    group = props['ControlGroup']
    if group and (group.rsplit('/', 1)[-1] != unit or '..' in group.split('/')):
        raise RuntimeError('Owned service cgroup differs')
    cgroup = Path('/sys/fs/cgroup') / group.lstrip('/') if group else None
    events = cgroup / 'cgroup.events' if cgroup is not None else None
    try:
        populated = dict(line.split() for line in events.read_text().splitlines())['populated'] if events else '0'
    except FileNotFoundError:
        if not terminal(props):
            raise
        populated = '0'
    return {'identity': identity, 'properties': props, 'terminal_and_empty': terminal(props) and populated == '0'}


def start_prepared(parameters, *, current_dispatch_run_id):
    """Call only from the sole controller with an existing registered dispatch."""
    root = owned_root(parameters['project_root'], parameters['project_id'])
    job = inside(root, parameters['job'])
    if current_dispatch_run_id != job.name:
        raise ValueError('The sole dispatcher has not registered this exact job')
    control = inside(job, job / 'control')
    if read_json(inside(job, job / 'parameters.json')) != parameters:
        raise ValueError('Server parameters differ from the staged job')
    if parameters.get('workload') == HS3_WORKLOAD:
        hs3_admission(control, parameters)
    else:
        contract(control, parameters)
    profile = parameters['hs1_storage_profile']
    base = read_json(root / '.ptcg-storage.json')
    base_sha = hashlib.sha256(json.dumps(base, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    if (profile['base_profile_canonical_sha256'] != base_sha or profile['root'] != str(root) or
            profile['project_id'] != parameters['project_id'] or profile['free_reserve_bytes'] != 20 * 2**30 or
            profile['retained_roots'] != base['retained_roots'] or parameters['case'] not in profile['allowed_cases']):
        raise ValueError('Storage authority differs from the existing PF1 scope')
    used, _, _ = observed_bytes(root, profile, completion_cache=True)
    free = shutil.disk_usage(root).free
    growth = parameters['reserved_future_bytes']
    if (type(growth) is not int or growth <= 0 or used + growth > profile['hard_max_bytes'] or
            free - growth < profile['free_reserve_bytes']):
        raise RuntimeError('Insufficient storage for complete recovery and original BO3 retention')
    linger = subprocess.run(['loginctl', 'show-user', str(os.getuid()), '-p', 'Linger', '--value'],
                            check=True, capture_output=True, text=True, timeout=10)
    if linger.stdout.strip() != 'yes':
        raise RuntimeError('User service persistence after logout is not established')
    env = user_manager_environment()
    services = subprocess.run(['systemctl', '--user', 'list-units', 'ptcg-hybrid-*.service',
                               '--state=active,activating,deactivating', '--no-legend', '--plain'],
                              check=True, capture_output=True, text=True, timeout=10, env=env)
    if any(row and len(row.split()) >= 4 and row.split()[3] != 'exited' for row in services.stdout.splitlines()):
        raise RuntimeError('An existing project service is still running')
    probe(gpu_plan(parameters))
    check_cpu_headroom(parameters)
    unit, args = service_command(parameters, time.time())
    if inspect_service(unit)['LoadState'] != 'not-found':
        raise RuntimeError('Existing unit must be reattached, not launched again')
    # A lost launch reply leaves this intent as a fence against duplicate dispatch.
    intent = job / 'parallel-launch-intent.json'
    contract_ref = parameters['hs3_contract'] if parameters.get('workload') == HS3_WORKLOAD else parameters['parallel_contract']
    with intent.open('x') as stream:
        json.dump({'run_id': job.name, 'unit': unit, 'parallel_contract': contract_ref}, stream)
        stream.flush()
        os.fsync(stream.fileno())
    from .pf1_background import sync_path
    sync_path(job)
    subprocess.run(args, check=True, capture_output=True, text=True, timeout=20, env=env)
    result = read_handle(unit)
    durable_json(job / 'parallel-service-identity.json', result['identity'])
    return result


def reattach(job, recorded_identity):
    result = read_handle(recorded_identity['unit'])
    if result['identity'] != recorded_identity:
        raise RuntimeError('Service or host boot identity changed')
    progress = Path(job) / 'progress.json'
    value = read_json(progress) if progress.exists() else None
    if value is not None and value.get('service_identity') != recorded_identity:
        raise RuntimeError('Progress belongs to a different service invocation')
    return {**result, 'progress': value}


def recover_launch_identity(parameters, *, current_dispatch_run_id):
    """Resolve a lost launch response without issuing another start."""
    root = owned_root(parameters['project_root'], parameters['project_id'])
    job = inside(root, parameters['job'])
    intent = read_json(inside(job, job / 'parallel-launch-intent.json'))
    contract_ref = parameters['hs3_contract'] if parameters.get('workload') == HS3_WORKLOAD else parameters['parallel_contract']
    if (current_dispatch_run_id != job.name or intent['run_id'] != job.name or
            intent['parallel_contract'] != contract_ref or
            intent['unit'] != 'ptcg-hybrid-prepare-cpu-' + job.name.rsplit('_', 1)[-1] + '.service'):
        raise ValueError('Launch intent is not bound to the exact registered capsule')
    result = read_handle(intent['unit'])
    receipt = read_json(inside(job, job / 'parallel-worker-identity.json'))
    if receipt != result['identity']:
        raise RuntimeError('Staged worker and current service identities differ')
    return result


def terminal_return_plan(job, identity, lease_gpu_count):
    """Read immutable object identities after the exact service and cgroup exit."""
    job = Path(job).resolve(strict=True)
    status = reattach(job, identity)
    if status['terminal_and_empty'] is not True:
        raise RuntimeError('Wait for terminal service and empty cgroup before return')
    props = status['properties']
    began = int(props['ExecMainStartTimestampMonotonic'])
    ended = int(props['ExecMainExitTimestampMonotonic'])
    if not 0 < began <= ended or type(lease_gpu_count) is not int or not 2 <= lease_gpu_count <= 4:
        raise ValueError('Missing exact terminal clock or GPU count')
    files = []

    def add(relative):
        path = inside(job, job / relative)
        files.append({'path': relative, 'bytes': path.stat().st_size, 'sha256': sha256(path)})

    for relative in ('parameters.json', 'parallel-worker-identity.json', 'stdout.log', 'stderr.log',
                     'metrics.json', 'progress.json', 'artifacts.zip'):
        if (job / relative).is_file():
            add(relative)
    metrics = read_json(job / 'metrics.json') if (job / 'metrics.json').exists() else None
    progress = status['progress'] or {}
    complete = props['Result'] == 'success' and props['ExecMainStatus'] == '0' and metrics is not None
    latest = metrics['checkpoint_bundle'] if complete else progress.get('server_durable_checkpoint_bundle')
    if latest:
        for generation in range(max(1, latest['generation'] - 1), latest['generation'] + 1):
            receipt_path = f'prediction-server-receipts/{generation:06}.json'
            receipt = read_json(inside(job, job / receipt_path))
            if (receipt['schema'] != SERVER_SCHEMA or receipt['identity'] != identity or
                    receipt['bundle']['relative_path'] != f'prediction-checkpoints/{generation:06}.zip'):
                raise ValueError('Returned checkpoint receipt identity differs')
            add(receipt_path)
            # Both hashes were verified before the durable checkpoint receipt was issued.
            bundle = receipt['bundle']
            files.append({'path': bundle['relative_path'], 'bytes': bundle['bytes'], 'sha256': bundle['sha256']})
    # On failure include the most recent committed whole BO3 prefix, for recovery evidence.
    for row in (metrics if complete else progress).get('rollout_objects', []):
        relative = row['relative_path']
        inside(job, job / relative)
        files.append({'path': relative, 'bytes': row['encoded_bytes'], 'sha256': row['encoded_sha256']})
    if len({entry['path'] for entry in files}) != len(files):
        raise ValueError('Duplicate path in terminal return plan')
    return {'status': status, 'files': files, 'clean_worker_exit': complete,
            'GPU_seconds': (ended - began) * lease_gpu_count / 1_000_000,
            'wall_seconds': (ended - began) / 1_000_000, 'GPU_count': lease_gpu_count}


def return_existing(staging, plan, expected_identity, expected_binding, fetch):
    """Use the controller's existing authenticated transfer for each original, serially."""
    if plan['status']['identity'] != expected_identity or not plan['status']['terminal_and_empty']:
        raise ValueError('Terminal return plan is from another invocation')
    staging = Path(staging).resolve(strict=True)
    for entry in plan['files']:
        target = inside(staging, staging / entry['path'])
        target.parent.mkdir(parents=True, exist_ok=True)
        if not (target.is_file() and target.stat().st_size == entry['bytes'] and sha256(target) == entry['sha256']):
            fetch(entry, target)
        if target.stat().st_size != entry['bytes'] or sha256(target) != entry['sha256']:
            raise ValueError('Downloaded original differs from terminal identity')
    if not plan['clean_worker_exit']:
        result = {'status': 'FAILED_RUN_ORIGINALS_RETURNED', 'identity': expected_identity,
                  'files': plan['files'], 'GPU_seconds': plan['GPU_seconds'], 'local_full_archive_verified': False}
        durable_json(staging / 'FAILED_RUN_RETURN.json', result)
        return result
    metrics = read_json(staging / 'metrics.json')
    return finish_local_return(staging, plan['status'], metrics, expected_identity, expected_binding)
