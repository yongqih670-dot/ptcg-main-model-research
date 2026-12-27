"""Lossless local evaluation output, bounded CPU parallelism and the per-host policy."""
from __future__ import annotations

import gzip
import json
import time
from types import SimpleNamespace

GIB = 1 << 30


def dump_episode(episode, stream, **options):
    # C encoder replaces the many small writes of json.dump. Keep separators and UTF-8 unchanged.
    stream.write(json.dumps(episode, **options))


def open_replay(*args, **kwargs):
    kwargs["compresslevel"] = 1
    return gzip.open(*args, **kwargs)


def configure_worker(evaluator):
    """Substitute only the two replay serialization calls in a dedicated spawned worker."""
    evaluator.json = SimpleNamespace(dump=dump_episode, dumps=json.dumps, loads=json.loads, load=json.load)
    evaluator.gzip = SimpleNamespace(open=open_replay)


def worker_limit(available, cap, *, resident=0, private_bytes=0):
    """Keep at least 3 GiB for the OS, controller and other applications, including game bursts."""
    if cap < 1 or resident < 0 or private_bytes < 0:
        raise ValueError("Invalid CPU limits")
    reserve = 3 * GIB
    if not resident:
        return max(1, min(cap, 6, int((available - reserve) / (1.05 * GIB))))
    # Reserve at least 0.85 GiB for each new worker even if the sampled data was light.
    estimate = max(.85 * GIB, 1.3 * private_bytes / resident)
    add = min(2, max(0, int((available - reserve - .65 * GIB) / estimate)))
    if available < reserve:
        return max(1, min(cap, resident - 2))
    return min(cap, resident + add)


def host_sample():
    import psutil
    children = psutil.Process().children()
    total_private = 0
    resident = 0
    for child in children:
        try:
            info = child.memory_info()
        except psutil.NoSuchProcess:
            continue
        total_private += getattr(info, "private", info.rss)
        resident += 1
    return dict(at=time.time(), available=psutil.virtual_memory().available,
                resident=resident, private_bytes=total_private, cpu_percent=psutil.cpu_percent())


def same_order(tasks, opponent_order):
    """Group adjacent work for cache locality, retaining each original job id and public seed."""
    groups = {opponent: [] for opponent in opponent_order}
    if len(groups) != len(opponent_order):
        raise ValueError("Duplicate opponent")
    for task in tasks:
        groups[task["opponent"]].append(task)
    schedule = [t for key in opponent_order for t in groups[key]]
    if sorted(t["id"] for t in schedule) != list(range(len(tasks))):
        raise ValueError("Missing or repeated trial")
    return schedule
