"""Inactive, fail-closed interpretation of complete native process samples.

NVML documents that its complete successful process-utilization table omits
processes with no nonzero utilization. Absence alone is not a zero sample.
This module requires a fresh, homogeneous active frame, an identified owned
process, and unchanged resident-process inventories around the native call.
No GPU work is authorized by importing this module.
"""
import math

GPU_UUID = 'GPU-00000000-0000-0000-0000-12b9377cbe7e'
SOURCE = 'https://docs.nvidia.com/deploy/nvml-api/latest/api/group__nvmlDeviceQueries.html'


class Unobserved(RuntimeError):
    pass


def integer(value, minimum, maximum):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError('Invalid typed native integer')
    return value


def inventory(rows, unit, allowed):
    result = {}
    for row in rows:
        pid = str(integer(row['pid'], 1, 2**31-1))
        if pid in result or row['GPU_uuid'] != GPU_UUID:
            raise ValueError('Duplicate process or wrong physical GPU')
        integer(row['framebuffer_MiB'], 0, 49140)
        identity = row['identity']
        integer(identity['uid'], 0, 2**32-1)
        integer(identity['start_ticks'], 1, 2**64-1)
        owned = unit in identity['cgroup'].strip().split('/')
        if owned:
            if identity['uid'] != 1005:
                raise ValueError('Owned cgroup process UID differs')
        elif pid not in allowed or {k: identity[k] for k in ('uid', 'start_ticks')} != allowed[pid]:
            raise ValueError('New foreign process or changed birth identity')
        result[pid] = {'owned': owned, **row}
    if {pid for pid, row in result.items() if not row['owned']} != set(allowed):
        raise ValueError('Frozen resident foreign process set changed')
    if sum(row['framebuffer_MiB'] for row in result.values() if row['owned']) > 10240:
        raise ValueError('Owned GPU memory cap exceeded')
    if sum(row['framebuffer_MiB'] for row in result.values() if not row['owned']) > 3072:
        raise ValueError('Foreign GPU memory cap exceeded')
    return result


def interpret(evidence, pid, start_unix, end_unix, unit, allowed):
    """Return observed numeric data or an explicitly certified idle omission.

    The latter is disabled unless a separate real-CUDA acceptance has passed
    at the integration boundary. Synthetic fixtures exercise this predicate;
    they never establish actual hardware acceptance.
    """
    if not unit.startswith('ptcg-framework-v8-') or not unit.endswith('.service'):
        raise ValueError('Exact prospective owned unit namespace required')
    if not all(isinstance(x, (int, float)) and math.isfinite(x) for x in (start_unix, end_unix)) or not 0 < end_unix-start_unix <= 5:
        raise ValueError('Invalid five-second observation window')
    if evidence['GPU_uuid'] != GPU_UUID or evidence['read_returncode'] != 0 or evidence['size_returncode'] != 7:
        raise Unobserved('No complete successful native table')
    records = evidence['records']
    if type(evidence['returned_count']) is not int or evidence['returned_count'] != len(records) or not 0 < len(records) <= 4096:
        raise Unobserved('Native table empty or truncated')
    lower, upper = int(start_unix*1e6), int(end_unix*1e6)
    if evidence['last_seen_us'] != lower:
        raise ValueError('Native cursor differs from requested window')
    if not start_unix <= evidence['call_started_unix'] <= evidence['call_ended_unix'] <= end_unix + 1.5:
        raise ValueError('Native call time is outside the bounded acquisition')
    before = inventory(evidence['inventory_before'], unit, allowed)
    after = inventory(evidence['inventory_after'], unit, allowed)
    if set(before) != set(after):
        raise Unobserved('Resident process set changed during native call')
    for key in before:
        if before[key]['identity'] != after[key]['identity']:
            raise Unobserved('Process birth or ownership changed during native call')
    pid = str(integer(pid, 1, 2**31-1))
    if pid not in allowed:
        raise ValueError('Only frozen foreign PID may be interpreted')
    seen = set()
    for row in records:
        record_pid = str(integer(row['pid'], 1, 2**31-1))
        stamp = integer(row['timestamp_us'], 1, 2**63-1)
        if record_pid not in before or not lower < stamp <= upper:
            raise Unobserved('Stale, future or nonresident native process record')
        if (record_pid, stamp) in seen:
            raise ValueError('Duplicate native sample')
        seen.add((record_pid, stamp))
        for key in ('SM', 'memory', 'encoder', 'decoder'):
            integer(row[key], 0, 100)
    direct = [row for row in records if str(row['pid']) == pid]
    if direct:
        return {'pid': int(pid), 'SM': max(row['SM'] for row in direct),
                'memory': max(row['memory'] for row in direct),
                'kind': 'EXPLICIT_NUMERIC_NATIVE_RECORDS', 'samples': direct}
    # A nonempty complete table alone is insufficient: require one fresh common
    # driver frame and actual positive activity of a process in our exact unit.
    stamps = {row['timestamp_us'] for row in records}
    active_owned = [row for row in records if before[str(row['pid'])]['owned'] and
                    (row['SM'] > 0 or row['memory'] > 0)]
    if len(stamps) != 1 or not active_owned:
        raise Unobserved('No homogeneous active owned frame proving idle omission')
    stamp = next(iter(stamps))
    if end_unix-stamp/1e6 > 1.25:
        raise Unobserved('Native frame too old to certify idle omission')
    return {'pid': int(pid), 'SM': 0, 'memory': 0,
            'kind': 'ZERO_DERIVED_FROM_COMPLETE_ACTIVE_NATIVE_FRAME',
            'samples': [], 'frame_timestamp_us': stamp,
            'active_owned_PIDs': sorted(row['pid'] for row in active_owned),
            'documented_nonzero_only_table': SOURCE,
            'resident_identity_before_and_after': allowed[pid]}
