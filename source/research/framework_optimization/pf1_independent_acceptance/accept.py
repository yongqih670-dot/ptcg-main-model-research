"""Independent, finite PF1 GPU function check. This entry never dispatches training."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import stat
import subprocess
import sys
import time
import uuid

MIB = 2**20
GIB = 2**30
MAX_SECONDS = 480
RAM = 3 * GIB
IO = {'rbps': 4 * MIB, 'wbps': 2 * MIB, 'riops': 64, 'wiops': 32}
PREFIX = 'ptcg-pf1-isolated-'
HERE = Path(__file__).resolve().parent
SOURCE = HERE.parents[2]
GPU_UUID = re.compile(r'GPU-[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}')
RUN = re.compile(r'check-[a-f0-9]{32}')


def command(*args, timeout=10):
    return subprocess.run(args, capture_output=True, text=True, check=True, timeout=timeout).stdout


def put(path, value):
    temporary = path.with_suffix('.tmp')
    with temporary.open('x', encoding='utf-8') as out:
        json.dump(value, out, indent=2, allow_nan=False)
        out.write('\n')
        out.flush()
        os.fsync(out.fileno())
    os.replace(temporary, path)
    directory = os.open(path.parent, os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0))
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


def read(path):
    with path.open('rb') as stream:
        value = stream.read(4 * MIB + 1)
    if len(value) > 4 * MIB:
        raise ValueError(f'Observation JSON exceeds the read bound: {path.name}')
    return json.loads(value)


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def boot_id():
    return Path('/proc/sys/kernel/random/boot_id').read_text().strip()


def gpu_rows():
    inventory = command('nvidia-smi', '--query-gpu=index,uuid,memory.free,utilization.gpu',
                        '--format=csv,noheader,nounits')
    apps = command('nvidia-smi', '--query-compute-apps=gpu_uuid,pid', '--format=csv,noheader,nounits')
    return ([tuple(map(str.strip, row.split(','))) for row in inventory.splitlines() if row.strip()],
            [tuple(map(str.strip, row.split(','))) for row in apps.splitlines() if row.strip()])


def select_cards(selected, training_gpu, inventory, applications):
    if len(selected) != 2 or len(set(selected)) != 2 or any(not GPU_UUID.fullmatch(gpu) for gpu in (*selected, training_gpu)):
        raise ValueError('Bind exactly two distinct test UUIDs and one protected GPU UUID')
    if training_gpu in selected:
        raise ValueError('A selected card belongs to the protected training')
    cards = []
    active = {gpu for gpu, _ in applications}
    rows = {key: (int(index), free, load) for index, key, free, load in inventory}
    for key in selected:
        index, free, load = rows[key]
        if index not in (4, 5, 6, 7) or key in active or int(load) != 0 or int(free) < 7168:
            raise RuntimeError(f'Test GPU is outside scope, busy or short of VRAM: {key}')
        cards.append({'uuid': key, 'index': index, 'arena_mib': 4096})
    return cards


def pid_start(pid):
    fields = Path(f'/proc/{pid}/stat').read_text().rsplit(')', 1)[1].split()
    if fields[0] in ('Z', 'X'):
        raise RuntimeError('Protected training process has exited')
    return int(fields[19])


def health_limits(progress, checkpoint, limit):
    if not 0 <= progress < limit:
        raise RuntimeError(f'Protected training progress age {progress:.1f}s exceeds {limit}s')
    if not 0 <= checkpoint < 600:
        raise RuntimeError(f'Protected training checkpoint age {checkpoint:.1f}s exceeds 600s')


def protected_sample(plan, applications):
    watch = plan['training']
    pid = watch['pid']
    if (pid_start(pid) != watch['start_ticks'] or
            (watch['gpu'], str(pid)) not in applications):
        raise RuntimeError('Protected training process or GPU identity changed')
    directory = Path(watch['job'])
    with os.scandir(directory / 'prediction-acks') as items:
        generations = [int(item.name[:6]) for item in items if re.fullmatch(r'\d{6}\.json', item.name)]
    if not generations:
        raise RuntimeError('Protected training has no acknowledged checkpoint')
    generation = max(generations)
    ack = read(directory / 'prediction-acks' / f'{generation:06}.json')
    progress = read(directory / 'progress.json')
    published = progress['checkpoint_bundle']['generation']
    at = datetime.fromisoformat(progress['at'].replace('Z', '+00:00')).timestamp()
    if (generation > published or ack['checkpoint_bundle']['generation'] != generation or
            (generation == published and ack['checkpoint_bundle'] != progress['checkpoint_bundle'])):
        raise RuntimeError('Protected training checkpoint identity is inconsistent')
    progress_age = time.time() - at
    checkpoint_age = time.monotonic() - ack['server_committed_monotonic']
    health_limits(progress_age, checkpoint_age, watch['max_progress_age'])
    return {'progress_age_seconds': progress_age, 'checkpoint_age_seconds': checkpoint_age,
            'ack_generation': generation, 'progress_at': at, 'ack_monotonic': ack['server_committed_monotonic']}


def disk_device(path):
    record = command('findmnt', '--noheadings', '--output', 'MAJ:MIN,FSTYPE', '--target', str(path)).split()
    if len(record) != 2 or record[1] not in ('ext4', 'xfs'):
        raise RuntimeError('Expect a directly backed ext4 or XFS filesystem')
    device = (Path('/sys/dev/block') / record[0]).resolve(strict=True)
    if (device / 'partition').exists():
        device = device.parent
    if 'virtual' in device.parts or any((device / 'slaves').iterdir()):
        raise RuntimeError('Stacked or virtual block storage needs separate verified I/O limits')
    number = (device / 'dev').read_text().strip()
    node = Path('/dev/block') / number
    info = node.stat()
    if not stat.S_ISBLK(info.st_mode) or f'{os.major(info.st_rdev)}:{os.minor(info.st_rdev)}' != number:
        raise RuntimeError('Cannot verify the physical disk node')
    return {'node': str(node.resolve()), 'number': number}


def reserves(job, launching=False):
    info = Path('/proc/meminfo').read_text().splitlines()
    available = int(next(line.split()[1] for line in info if line.startswith('MemAvailable:'))) * 1024
    if available < 8 * GIB + (RAM if launching else 0):
        raise RuntimeError('Host memory reserve reached')
    if shutil.disk_usage(job).free < 20 * GIB + 64 * MIB:
        raise RuntimeError('Host disk reserve reached')


def test_unit(job):
    if not RUN.fullmatch(job.name):
        raise ValueError('Invalid independent run directory')
    return PREFIX + job.name[6:] + '.service'


def service_command(job, plan):
    disk = plan['disk']['node']
    properties = {'StandardInput': 'null', 'StandardOutput': f'append:{job}/stdout.log',
                  'StandardError': f'append:{job}/stderr.log', 'Restart': 'no', 'KillMode': 'control-group',
                  'TimeoutStopSec': '10s', 'RuntimeMaxSec': f'{plan["max_seconds"]}s',
                  'CPUQuota': '100%', 'CPUWeight': '10', 'MemoryMax': RAM, 'MemorySwapMax': 0,
                  'TasksMax': 48, 'Nice': 10, 'UMask': '0077', 'LimitFSIZE': 32 * MIB, 'LimitCORE': 0,
                  'UnsetEnvironment': 'LD_PRELOAD LD_LIBRARY_PATH PTCG_PROJECT_ROOT PTCG_PROJECT_ID',
                  'IOReadBandwidthMax': f'{disk} {IO["rbps"]}', 'IOWriteBandwidthMax': f'{disk} {IO["wbps"]}',
                  'IOReadIOPSMax': f'{disk} {IO["riops"]}', 'IOWriteIOPSMax': f'{disk} {IO["wiops"]}'}
    env = {'CUDA_VISIBLE_DEVICES': ','.join(card['uuid'] for card in plan['cards']),
           'CUBLAS_WORKSPACE_CONFIG': ':4096:8', 'PYTORCH_ALLOC_CONF': 'backend:native,expandable_segments:False',
           'OMP_NUM_THREADS': '1', 'MKL_NUM_THREADS': '1', 'OPENBLAS_NUM_THREADS': '1',
           'PYTHONNOUSERSITE': '1', 'PYTHONPATH': '', 'HOME': str(job / 'tmp'), 'TMPDIR': str(job / 'tmp'),
           'XDG_CACHE_HOME': str(job / 'tmp'), 'CUDA_CACHE_PATH': str(job / 'tmp')}
    return ['systemd-run', '--user', '--service-type=exec', '--remain-after-exit', '--expand-environment=no',
            '--unit=' + test_unit(job), '--working-directory=' + str(job),
            *(f'--property={k}={v}' for k, v in properties.items()),
            *(f'--setenv={k}={v}' for k, v in env.items()), plan['python'], '-I', '-B',
            str(job / 'accept.py'), '_supervise', str(job), sha(job / 'plan.json')]


def verified_limits(cgroup, number):
    cpu, period = (cgroup / 'cpu.max').read_text().split()
    physical = next((line.split()[1:] for line in (cgroup / 'io.max').read_text().splitlines()
                     if line.strip() and line.split()[0] == number), [])
    io = dict(item.split('=', 1) for item in physical)
    if (cpu == 'max' or not 0 < int(cpu) <= int(period) or
            not 0 < int((cgroup / 'memory.max').read_text()) <= RAM or
            int((cgroup / 'memory.swap.max').read_text()) != 0 or
            not all(io.get(key, 'max').isdigit() and 0 < int(io[key]) <= limit for key, limit in IO.items())):
        raise RuntimeError('Effective kernel CPU, RAM, swap or disk I/O limits are missing')
    return {'cpu_max': [int(cpu), int(period)], 'memory_max': int((cgroup / 'memory.max').read_text()),
            'disk': number, 'io_max': io}


def test_identity(job):
    group = next(line[3:] for line in Path('/proc/self/cgroup').read_text().splitlines()
                 if line.startswith('0::'))
    unit = test_unit(job)
    invocation = os.environ.get('INVOCATION_ID', '')
    if group.rsplit('/', 1)[-1] != unit or not re.fullmatch(r'[a-f0-9]{32}', invocation):
        raise RuntimeError('Expected exact independent systemd invocation')
    return {'unit': unit, 'invocation_id': invocation, 'boot_id': boot_id()}, Path('/sys/fs/cgroup') / group.lstrip('/')


def checked_plan(job, digest):
    plan_file = job / 'plan.json'
    if sha(plan_file) != digest:
        raise RuntimeError('Frozen plan SHA changed')
    plan = read(plan_file)
    if plan['job'] != str(job) or plan['boot_id'] != boot_id():
        raise RuntimeError('Frozen job path or boot identity changed')
    for name, expected in plan['hashes'].items():
        if sha(job / name) != expected:
            raise RuntimeError(f'Frozen staged input SHA changed: {name}')
    return plan


def start(args):
    import fcntl
    if sys.platform != 'linux' or os.geteuid() == 0:
        raise RuntimeError('Use the existing, unprivileged Linux acceptance account')
    work = args.workspace.resolve(strict=True)
    training = args.training_job.resolve(strict=True)
    if (work.is_relative_to(training) or training.is_relative_to(work) or
            work.stat().st_uid != os.getuid() or work.stat().st_mode & 0o077 or
            not work.is_dir()):
        raise RuntimeError('Use an owned 0700 workspace outside the protected job tree')
    if not 150 <= args.seconds <= MAX_SECONDS or not 30 <= args.max_progress_age <= 300 or args.training_pid < 2:
        raise ValueError('Run limit must be 150–480s, progress limit 30–300s, and protected PID valid')
    python = args.python.parent.resolve(strict=True) / args.python.name
    if (not python.is_relative_to(work) or not (python.parent.parent / 'pyvenv.cfg').is_file() or
            not os.access(python, os.X_OK) or not os.access('/usr/bin/c++', os.X_OK)):
        raise RuntimeError('Use an existing private venv and the existing host C++ compiler')
    disk = disk_device(work)
    if disk_device(python.parent.parent) != disk:
        raise RuntimeError('Private environment must use the same controlled disk')
    if command('loginctl', 'show-user', str(os.getuid()), '-p', 'Linger', '--value').strip() != 'yes':
        raise RuntimeError('Existing user manager must survive logout (Linger=yes)')
    with (work / 'launch.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        active = command('systemctl', '--user', 'list-units', PREFIX + '*.service', '--state=active,activating,deactivating,reloading',
                         '--no-legend', '--plain')
        if any(len(row.split()) >= 4 and row.split()[3] != 'exited' for row in active.splitlines()):
            raise RuntimeError('An independent acceptance is already running on this account')
        reserves(work, launching=True)
        plan = {'boot_id': boot_id(), 'python': str(python), 'disk': disk, 'max_seconds': args.seconds,
                'training': {'pid': args.training_pid, 'start_ticks': pid_start(args.training_pid),
                             'gpu': args.training_gpu, 'job': str(training), 'max_progress_age': args.max_progress_age}}
        for _ in range(2):
            inventory, apps = gpu_rows()
            plan['cards'] = select_cards(args.gpu, args.training_gpu, inventory, apps)
            plan['baseline'] = protected_sample(plan, apps)
            time.sleep(2)
        job = work / ('check-' + uuid.uuid4().hex)
        job.mkdir(mode=0o700)
        (job / 'tmp').mkdir(mode=0o700)
        plan['job'] = str(job)
        stage(job)
        plan['hashes'] = {path.relative_to(job).as_posix(): sha(path) for path in job.rglob('*') if path.is_file()}
        put(job / 'plan.json', plan)
        print(f'{job}', flush=True)
        command(*service_command(job, plan), timeout=20)


def stage(job):
    # The transfer bundle contains only the small runtime closure, no production data.
    manifest = HERE / 'runtime-files.txt'
    for name in manifest.read_text(encoding='utf-8').splitlines():
        if not name:
            continue
        target = job / name
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        shutil.copyfile(SOURCE / name, target)
    for name in ('accept.py', 'worker.py'):
        shutil.copyfile(HERE / name, job / name)


def supervise(job, digest):
    plan = checked_plan(job, digest)
    identity, cgroup = test_identity(job)
    put(job / 'identity.json', identity)
    outcome = {'status': 'FAIL', 'identity': identity, 'scientific_updates': 0,
               'formal_speed_test': False, 'GPU_count': 2}
    began = time.monotonic()
    child = None
    previous = plan['baseline']

    def interrupted(signum, _):
        raise RuntimeError(f'Independent service received signal {signum}')

    def guard():
        nonlocal previous
        if (job / 'STOP').exists():
            raise RuntimeError('Operator stopped this acceptance')
        if time.monotonic() - began >= plan['max_seconds'] - 12:
            raise TimeoutError('Independent acceptance ran out of time')
        verified_limits(cgroup, plan['disk']['number'])
        reserves(job)
        inventory, apps = gpu_rows()
        observation = protected_sample(plan, apps)
        if previous and any(observation[k] < previous[k] for k in ('progress_at', 'ack_generation', 'ack_monotonic')):
            raise RuntimeError('Protected training progress or checkpoint moved backwards')
        previous = observation
        choices = [card['uuid'] for card in plan['cards']]
        if child is None:
            cards = select_cards(choices, plan['training']['gpu'], inventory, apps)
            if cards != plan['cards']:
                raise RuntimeError('GPU bindings changed')
        elif any(gpu in choices and pid != str(child.pid) for gpu, pid in apps):
            raise RuntimeError('Another process appeared on an acceptance GPU')
        put(job / 'guard-latest.json', observation)

    signal.signal(signal.SIGTERM, interrupted)
    signal.signal(signal.SIGINT, interrupted)
    try:
        outcome['kernel_limits'] = verified_limits(cgroup, plan['disk']['number'])
        allowed_env = {'INVOCATION_ID', 'CUDA_VISIBLE_DEVICES', 'CUBLAS_WORKSPACE_CONFIG', 'PYTORCH_ALLOC_CONF',
                       'OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'HOME', 'TMPDIR',
                       'XDG_CACHE_HOME', 'CUDA_CACHE_PATH'}
        environment = {key: os.environ[key] for key in allowed_env}
        environment.update(PATH='/usr/bin:/bin', LC_ALL='C.UTF-8')

        def run_child(args, stage):
            nonlocal child
            guard()
            child = subprocess.Popen(args, stdin=subprocess.DEVNULL, env=environment, start_new_session=True)
            while child.poll() is None:
                guard()
                time.sleep(3)
            if child.returncode != 0:
                raise RuntimeError(f'{stage} child exit code {child.returncode}')
            child = None

        native = 'ptcg_lab/fixed_cuda_arena.cpp'
        arena = job / 'arena.so'
        run_child(['/usr/bin/c++', '-std=c++17', '-O2', '-shared', '-fPIC', '-pthread',
                   str(job / native), '-o', str(arena)], 'arena build')
        put(job / 'build.json', {'source_sha256': plan['hashes'][native], 'library_sha256': sha(arena)})
        for phase in ('warm', 'cold'):
            run_child([plan['python'], '-I', '-B', str(job / 'worker.py'), phase, str(job), digest], phase)
            if phase == 'warm':
                time.sleep(2)  # Allow the original process's CUDA context to leave NVML.
        guard()
        for filename, expected in read(job / 'sha256.json').items():
            if sha(job / filename) != expected:
                raise RuntimeError('Checkpoint or recovery receipt failed final full SHA verification')
        outcome.update(status='FUNCTION_PASS_SERVER_ONLY', cold=read(job / 'cold.json'))
    except Exception as error:
        outcome['reason'] = f'{type(error).__name__}: {error}'
        raise
    finally:
        if child is not None and child.poll() is None:
            try:
                os.killpg(child.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                child.wait(timeout=4)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(child.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                child.wait(timeout=4)
        elapsed = time.monotonic() - began
        outcome.update(service_supervisor_seconds=elapsed, conservative_GPU_seconds=2 * elapsed)
        put(job / 'outcome.json', outcome)


def status(job):
    unit = test_unit(job)
    fields = ('ActiveState', 'SubState', 'Result', 'ExecMainStatus', 'InvocationID', 'ControlGroup',
              'ExecMainStartTimestampMonotonic', 'ExecMainExitTimestampMonotonic')
    info = dict(line.split('=', 1) for line in command('systemctl', '--user', 'show', unit,
                *(f'--property={name}' for name in fields)).splitlines())
    own = read(job / 'identity.json')
    if own != {'unit': unit, 'boot_id': boot_id(), 'invocation_id': info['InvocationID']}:
        raise RuntimeError('Recorded test and live service identities differ')
    group = info['ControlGroup']
    events = Path('/sys/fs/cgroup') / group.lstrip('/') / 'cgroup.events'
    if group and Path(group).name != unit:
        raise RuntimeError('Unexpected cgroup')
    terminal = info['ActiveState'] in ('failed', 'inactive') or info['SubState'] == 'exited'
    empty = not group or not events.exists() or 'populated 0' in events.read_text().splitlines()
    began = int(info['ExecMainStartTimestampMonotonic'])
    ended = int(info['ExecMainExitTimestampMonotonic'])
    charged = 2 * (ended - began) / 1_000_000 if terminal and empty and 0 < began <= ended else None
    return {'unit': unit, 'identity': own, 'systemd': info, 'terminal_and_empty': terminal and empty,
            'GPU_seconds_from_service_clock': charged,
            **{name[:-5]: read(job / name) for name in ('progress.json', 'guard-latest.json', 'outcome.json')
               if (job / name).is_file()}}


def verify_return(job, before, terminal):
    """Verify local archive and bind observed progress across two connections."""
    if (terminal['terminal_and_empty'] is not True or terminal['systemd']['Result'] != 'success' or
            terminal['systemd']['ExecMainStatus'] != '0' or
            terminal['outcome']['status'] != 'FUNCTION_PASS_SERVER_ONLY'):
        raise RuntimeError('Independent test did not exit successfully with an empty cgroup')
    first, final = before['progress'], terminal['progress']
    identity = terminal['identity']
    if (before['identity'] != identity or first['identity'] != identity or final['identity'] != identity or
            terminal['outcome']['identity'] != identity or first['stage'] != 'disconnect_window' or
            first['optimizer_steps'] != 1 or final['stage'] != 'cold_verified' or final['optimizer_steps'] != 3 or
            final['monotonic'] - first['monotonic'] < 75):
        raise RuntimeError('Before/after observations do not bind to one advancing invocation')
    hashes = read(job / 'sha256.json')
    if set(hashes) != {'check-1.pt', 'check-2.pt', 'check-3.pt', 'cold.json'}:
        raise RuntimeError('Archive does not contain the expected checkpoint manifest')
    if hashes['check-1.pt'] != first['checkpoint_sha256']:
        raise RuntimeError('Observed first checkpoint SHA differs from the returned archive')
    for name, expected in hashes.items():
        if sha(job / name) != expected:
            raise RuntimeError(f'Returned file SHA differs: {name}')
    cold = read(job / 'cold.json')
    if (cold != terminal['outcome']['cold'] or cold['original_worker_pid'] != first['worker_pid'] or
            cold['cold_worker_pid'] != final['worker_pid'] or cold['cold_worker_pid'] == cold['original_worker_pid'] or
            cold['restored_sha256'] != hashes['check-2.pt'] or cold['reference_next_sha256'] != hashes['check-3.pt']):
        raise RuntimeError('Cold recovery receipt does not bind both original workers and state bytes')
    return {'status': 'FUNCTION_PASS_LOCAL_ARCHIVE_VERIFIED', 'identity': identity,
            'cold': cold, 'scientific_updates': 0, 'formal_speed_test': False,
            'GPU_seconds_from_service_clock': terminal['GPU_seconds_from_service_clock']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    launch = sub.add_parser('start')
    for field in ('workspace', 'python', 'training-job'):
        launch.add_argument('--' + field, type=Path, required=True)
    launch.add_argument('--gpu', nargs=2, required=True)
    launch.add_argument('--training-gpu', required=True)
    launch.add_argument('--training-pid', type=int, required=True)
    launch.add_argument('--max-progress-age', type=int, required=True)
    launch.add_argument('--seconds', type=int, default=MAX_SECONDS)
    offline = sub.add_parser('verify')
    offline.add_argument('job', type=Path)
    offline.add_argument('--before', type=Path, required=True)
    offline.add_argument('--terminal', type=Path, required=True)
    for name in ('status', 'stop', '_supervise'):
        p = sub.add_parser(name)
        p.add_argument('job', type=Path)
        if name == '_supervise':
            p.add_argument('sha')
    args = parser.parse_args()
    if args.action == 'start':
        start(args)
        return
    job = args.job.resolve(strict=True)
    if args.action == 'verify':
        print(json.dumps(verify_return(job, read(args.before), read(args.terminal)), indent=2))
    elif args.action == '_supervise':
        supervise(job, args.sha)
    else:
        info = status(job)
        if args.action == 'stop' and not info['terminal_and_empty']:
            (job / 'STOP').touch(exist_ok=True)
        print(json.dumps(info, indent=2))


if __name__ == '__main__':
    main()
