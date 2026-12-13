"""Fixed process-lifetime CUDA backing allocations and shared-host admission."""
from contextlib import contextmanager
import ctypes
import os
import re
import subprocess
import time

import torch

from .shared_capacity import PROFILE, host_snapshot

MIB = 2**20
RUNTIME_HEADROOM_MIB = 1024
GPU_UUID = re.compile(r'GPU-[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}')


def gpu_plan(parameters):
    cards = parameters['parallel_gpus']
    single_control = (parameters.get('engineering_only') is True and
                      parameters.get('comparison_mode') in ('single', 'native_e2e'))
    if not isinstance(cards, list) or not (len(cards) == 1 if single_control else 2 <= len(cards) <= 4):
        raise ValueError('A parallel ticket must bind two to four GPUs')
    uuids, indices = set(), set()
    for card in cards:
        index, uuid, mib = (card[k] for k in ('index', 'uuid', 'arena_mib'))
        if type(index) is not int or index not in (4, 5, 6, 7) or not GPU_UUID.fullmatch(uuid):
            raise ValueError('GPU index or UUID is outside the project scope')
        if index in indices or uuid.lower() in uuids:
            raise ValueError('GPU tickets cannot repeat devices')
        if (type(mib) is not int or mib % 2 or mib < PROFILE['GPU_minimum_budget_MiB']
                or mib + RUNTIME_HEADROOM_MIB > PROFILE['GPU_target_MiB']):
            raise ValueError('Fixed arenas must fit the existing per-device cap with runtime headroom')
        indices.add(index)
        uuids.add(uuid.lower())
    if parameters.get('gpu_uuid') != cards[0]['uuid']:
        raise ValueError('Primary GPU differs from the ordered plan')
    return cards


def _query(fields, kind):
    args = ['nvidia-smi', f'--query-{kind}={fields}', '--format=csv,noheader,nounits']
    return [list(map(str.strip, line.split(','))) for line in
            subprocess.run(args, capture_output=True, text=True, check=True, timeout=10).stdout.splitlines()
            if line.strip()]


def check_capacity(cards, gpu_rows, app_rows, host, *, pid=None):
    if host['available_RAM_bytes'] < PROFILE['host_available_RAM_minimum_bytes']:
        raise RuntimeError('Host memory is below the shared reserve')
    gpus = {uuid: (int(index), int(free)) for index, uuid, free in gpu_rows}
    reserve = PROFILE['GPU_free_reserve_MiB']
    observations = []
    for card in cards:
        uuid, mib = card['uuid'], card['arena_mib']
        index, free = gpus[uuid]
        if index != card['index']:
            raise RuntimeError('GPU topology differs from the bound ticket')
        own = 0
        for app_uuid, app_pid, used in app_rows:
            if app_uuid != uuid:
                continue
            if int(app_pid) != pid:
                raise RuntimeError('Foreign GPU compute detected on a selected card')
            own += int(used)
        if pid is None:
            if free < mib + RUNTIME_HEADROOM_MIB + reserve:
                raise RuntimeError('Insufficient VRAM for the fixed arena and shared reserve')
        elif free < reserve or not mib <= own <= mib + RUNTIME_HEADROOM_MIB:
            raise RuntimeError('Fixed arena residency or runtime headroom failed verification')
        observations.append({'index': index, 'arena_mib': mib, 'own_mib': own, 'free_mib': free})
    return observations


def probe(cards, *, pid=None):
    return check_capacity(cards, _query('index,uuid,memory.free', 'gpu'),
                          _query('gpu_uuid,pid,used_memory', 'compute-apps'), host_snapshot(), pid=pid)


class FixedCUDA:
    def __init__(self, cards, library, observer=None, diagnostics=None):
        if os.name != 'posix' or torch.cuda.get_allocator_backend() != 'native':
            raise RuntimeError('Fixed arenas require Linux and the native CUDA caching allocator')
        if os.environ.get('CUDA_VISIBLE_DEVICES') != ','.join(card['uuid'] for card in cards):
            raise RuntimeError('CUDA visibility differs from the fixed ticket order')
        probe(cards)
        if torch.cuda.device_count() != len(cards):
            raise RuntimeError('CUDA detected a different device count')
        self.cards = cards
        self.observer = observer
        self.diagnostics = diagnostics
        self.sizes = [card['arena_mib'] * MIB for card in cards]
        self.library = ctypes.CDLL(os.fspath(library))
        self.library.ptcg_arena_register.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_size_t]
        self.library.ptcg_arena_register.restype = ctypes.c_int
        memory = torch.cuda.memory
        self.allocator = memory.CUDAPluggableAllocator(os.fspath(library), 'ptcg_arena_alloc', 'ptcg_arena_free')
        self.backing = []
        self.pools = []
        for device, size in enumerate(self.sizes):
            try:
                # MemPool registers its custom allocator on the current CUDA device.
                with torch.cuda.device(device):
                    if torch.cuda.memory_reserved(device) != 0:
                        raise RuntimeError('Fixed backing must precede any PyTorch CUDA allocation')
                    address = memory.caching_allocator_alloc(size, device=device)
                    if self.library.ptcg_arena_register(device, address, size) != 1:
                        raise RuntimeError('Cannot bind CUDA backing allocation')
                    pool = memory.MemPool(self.allocator.allocator())
                    self.backing.append(address)  # Driver releases at process exit.
                    self.pools.append(pool)
                    self._record('pool_created', device, registration_device=torch.cuda.current_device())
            except Exception as exc:
                self._record('pool_creation_failed', device, error=str(exc))
                raise
        self.last_probe = 0.
        self.verify(force=True, phase='after_pool_creation')

    def _record(self, event, rank, **detail):
        record = {'event': event, 'cuda_device': rank, 'gpu_index': self.cards[rank]['index'],
                  'gpu_uuid': self.cards[rank]['uuid'], **detail}
        if rank < len(self.pools):
            record.update(pool_id=list(self.pools[rank].id), arena_start=self.backing[rank],
                          arena_end=self.backing[rank] + self.sizes[rank])
        if self.diagnostics is not None:
            self.diagnostics(record)
        return record

    @contextmanager
    def scope(self, rank):
        with torch.cuda.device(rank), torch.cuda.use_mem_pool(self.pools[rank], rank):
            yield

    def verify(self, *, force=False, phase='residency_poll'):
        if not force and time.monotonic() - self.last_probe < 5:
            return
        observations = probe(self.cards, pid=os.getpid())
        if force:
            self.verify_allocations(phase=phase)
        self.last_probe = time.monotonic()
        if self.observer is not None:
            self.observer(self.last_probe, observations)

    def verify_allocations(self, *, phase='PPO'):
        for rank, (base, size, pool) in enumerate(zip(self.backing, self.sizes, self.pools)):
            segments = pool.snapshot(include_traces=False)
            for segment in segments:
                start = segment['address']
                end = start + segment['total_size']
                if segment['device'] != rank or not base <= start < end <= base + size:
                    detail = self._record('segment_outside_arena', rank, phase=phase, segment_device=segment['device'],
                                          segment_start=start, segment_end=end)
                    raise RuntimeError(f'A tensor allocator segment escaped the fixed CUDA arena: {detail}')
            reserved = torch.cuda.memory_reserved(rank)
            expected = size + sum(segment['total_size'] for segment in segments)
            if reserved != expected:
                detail = self._record('unexpected_reserved_bytes', rank, phase=phase,
                                      actual_reserved=reserved, expected_reserved=expected)
                raise RuntimeError(f'Unexpected allocation outside the fixed CUDA arena: {detail}')

    def verify_probe_tensors(self):
        """Allocate and touch one tiny tensor on each card before model loading."""
        tensors = []
        for rank, base in enumerate(self.backing):
            with self.scope(rank):
                tensor = torch.full((256,), rank + 1, dtype=torch.uint8, device=f'cuda:{rank}')
                start = tensor.data_ptr()
                end = start + tensor.numel() * tensor.element_size()
                ok = (tensor.device.index == rank and base <= start < end <= base + self.sizes[rank]
                      and tensor[0].item() == rank + 1)
                detail = self._record('probe_tensor' if ok else 'probe_tensor_failed', rank,
                                      phase='small_tensor', tensor_device=tensor.device.index,
                                      tensor_start=start, tensor_end=end)
                if not ok:
                    raise RuntimeError(f'Fixed pool tensor probe failed: {detail}')
                tensors.append(tensor)
        self.verify(force=True, phase='small_tensor')
