"""Optional PF1 per-card CPU caps and Linux enforcement evidence."""
import os
from pathlib import Path
import subprocess

from .shared_capacity import PROFILE, host_snapshot

PER_GPU_QUOTA = 'four_logical_cpus_per_gpu'
MEMORY_MAX_BYTES = 8 * 2**30


def cpu_allocation(parameters, card_count):
    cores = parameters['CPU_cores']
    profile = parameters.get('parallel_cpu_profile')
    if type(cores) is not int:
        raise ValueError('CPU quota must be a whole number of logical cores')
    if profile is None and cores in (1, 2):
        return cores
    if profile == PER_GPU_QUOTA and card_count in (2, 3) and cores == card_count * 4:
        return cores
    raise ValueError('Explicit CPU quota differs from the exact GPU topology')


def check_cpu_headroom(parameters):
    if parameters.get('parallel_cpu_profile') != PER_GPU_QUOTA:
        return
    card_count = len(parameters['parallel_gpus'])
    cores = cpu_allocation(parameters, card_count)
    host = host_snapshot()
    output = subprocess.run(['nvidia-smi', '--query-gpu=index', '--format=csv,noheader,nounits'],
                            capture_output=True, text=True, check=True, timeout=10).stdout
    gpu_count = len({int(x) for x in output.splitlines() if x.strip()})
    if (gpu_count < card_count or cores * gpu_count > card_count * host['logical_CPU'] or
            host['logical_CPU'] - host['load_average_1m'] < cores + 2 or
            host['available_RAM_bytes'] < PROFILE['host_available_RAM_minimum_bytes'] + MEMORY_MAX_BYTES):
        raise RuntimeError('Shared host headroom is insufficient for the fixed CPU profile')
    return host


def verify_kernel_limits(service_cgroup, cores, *, mount=Path('/sys/fs/cgroup'), affinity):
    path = service_cgroup.resolve(strict=True)
    mount = mount.resolve(strict=True)
    if mount not in path.parents or affinity < cores:
        raise RuntimeError('CPU affinity or cgroup mount does not support the requested quota')

    def read_quota(directory, required=False):
        file = directory / 'cpu.max'
        if not required and not file.is_file():
            return None
        quota, period = file.read_text(encoding='ascii').split()
        period = int(period)
        if period < 1 or (quota != 'max' and int(quota) < 1):
            raise RuntimeError('Invalid cpu.max in the owned service hierarchy')
        return quota, period

    quota, period = read_quota(path, required=True)
    if quota == 'max' or int(quota) != cores * period:
        raise RuntimeError(f'Kernel CPU quota does not match {cores} cores: {quota} {period}')
    ancestors = []
    for parent in path.parents:
        value = read_quota(parent)
        if value:
            ceiling, interval = value
            ancestors.append({'slice': parent.name, 'cpu.max': f'{ceiling} {interval}'})
            if ceiling != 'max' and int(ceiling) < cores * interval:
                raise RuntimeError('An ancestor cgroup caps CPU below the admitted total')
        if parent == mount:
            break
    memory = int((path / 'memory.max').read_text(encoding='ascii'))
    swap = int((path / 'memory.swap.max').read_text(encoding='ascii'))
    if memory != MEMORY_MAX_BYTES or swap:
        raise RuntimeError('Kernel memory cap or swap protection differs')
    return {'cpu.max': f'{quota} {period}', 'effective_quota_cores': cores, 'affinity': affinity,
            'memory.max': memory, 'memory.swap.max': swap, 'ancestors': ancestors}


def worker_cpu_receipt(parameters, identity):
    relative = next(line[3:] for line in Path('/proc/self/cgroup').read_text().splitlines() if line.startswith('0::'))
    path = Path(relative)
    if not path.is_absolute() or '..' in path.parts or path.name != identity['unit']:
        raise RuntimeError('CPU quota receipt requires the exact owned service cgroup')
    cores = cpu_allocation(parameters, len(parameters['parallel_gpus']))
    return {'identity': identity, **verify_kernel_limits(Path('/sys/fs/cgroup') / path.relative_to('/'), cores,
                                                         affinity=len(os.sched_getaffinity(0)))}
