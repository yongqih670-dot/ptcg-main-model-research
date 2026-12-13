import copy
from contextlib import contextmanager
import gzip
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch
import zipfile

import numpy as np
import torch

from ptcg_lab.fixed_cuda import check_capacity, gpu_plan
from ptcg_lab import fixed_cuda
from ptcg_lab.parallel_ppo import ParallelPPO, game_shards
from ptcg_lab.pf1_background import SERVER_SCHEMA, finish_local_return, validate_parallel_selection
from ptcg_lab.pf1_cpu_quota import PER_GPU_QUOTA, MEMORY_MAX_BYTES, cpu_allocation, verify_kernel_limits
from ptcg_lab.pf1_parallel_service import service_command
from ptcg_lab.pf1_policy import fresh_head, optimizer_for
from ptcg_lab.tr17_rl_core import evaluate_decisions, ppo_step


def digest(data):
    return hashlib.sha256(data).hexdigest()


def fixture(model):
    rng = np.random.default_rng(17)
    decisions = []
    for game, length in enumerate((2, 5, 3)):
        for index in range(length):
            row = rng.normal(0, .2, size=(1, model.width)).astype(np.float32)
            row[:, -64:] = 1
            mapping = np.full((1, 64), -1, dtype=np.int32)
            mapping[0, :3] = range(3)
            decisions.append({'series_id': game, 'round': 0, 'learner_seat': 0, 'policy_version': 8,
                              'sequence_start': index == 0, 'sequence_index': index, 'terminal': index == length - 1,
                              'steps': [{'rows': row, 'mapping': mapping, 'n': 3, 'target': index % 3}]})
    with torch.no_grad():
        logp, value, _ = evaluate_decisions(model, decisions, 63)
    for i, decision in enumerate(decisions):
        decision.update(old_logp=float(logp[i]), old_value=float(value[i]))
    return decisions, rng.normal(size=len(decisions)).astype(np.float32), rng.normal(size=len(decisions)).astype(np.float32)


class ParallelCandidateTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        torch.set_num_threads(1)

    def test_fixed_pool_is_registered_on_each_current_device_and_failure_is_bound(self):
        current = 0
        registrations, events = [], []
        bases = [1 << 36, 2 << 36]
        size = 4096 * fixed_cuda.MIB
        reserved = [0, 0]
        cards = [{'index': 4 + rank, 'uuid': f'fixture-{rank}', 'arena_mib': 4096} for rank in range(2)]

        @contextmanager
        def device(rank):
            nonlocal current
            last = current
            current = rank
            try:
                yield
            finally:
                current = last

        def backing(count, *, device):
            with context_device(device):  # PyTorch raw allocation also temporarily switches devices.
                reserved[device] += count
                return bases[current]

        context_device = device

        def pool(_):
            registrations.append(current)
            return SimpleNamespace(id=(0, len(registrations)), snapshot=lambda **_: [])

        memory = SimpleNamespace(caching_allocator_alloc=backing, MemPool=pool,
                                 CUDAPluggableAllocator=lambda *_: SimpleNamespace(allocator=lambda: None))
        cuda = SimpleNamespace(memory=memory, device=device, current_device=lambda: current, device_count=lambda: 2,
                               get_allocator_backend=lambda: 'native', memory_reserved=reserved.__getitem__)
        lib = MagicMock()
        lib.ptcg_arena_register.return_value = 1
        fake_os = SimpleNamespace(name='posix', environ={'CUDA_VISIBLE_DEVICES': 'fixture-0,fixture-1'}, fspath=str,
                                  getpid=lambda: 22)
        with (patch.object(fixed_cuda, 'os', fake_os), patch.object(fixed_cuda, 'torch', SimpleNamespace(cuda=cuda)),
              patch.object(fixed_cuda, 'probe', return_value=[]), patch.object(fixed_cuda.ctypes, 'CDLL', return_value=lib)):
            arena = fixed_cuda.FixedCUDA(cards, 'arena.so', diagnostics=events.append)
            self.assertEqual(registrations, [0, 1])
            self.assertEqual([(e['registration_device'], e['pool_id']) for e in events], [(0, [0, 1]), (1, [0, 2])])
            self.assertEqual(current, 0)
            arena.pools[1].snapshot = lambda **_: [{'device': 1, 'address': bases[1] + size, 'total_size': 512}]
            with self.assertRaisesRegex(RuntimeError, 'escaped'):
                arena.verify_allocations(phase='after_model_adam_load')
            self.assertEqual((events[-1]['gpu_index'], events[-1]['phase'], events[-1]['segment_start']),
                             (5, 'after_model_adam_load', bases[1] + size))

    def test_uneven_full_games_match_pinned_ppo_and_adam(self):
        reference = fresh_head('S4', 12)
        reference_opt = optimizer_for(reference)
        models = [copy.deepcopy(reference) for _ in range(2)]
        opt = optimizer_for(models[0])
        learner = ParallelPPO(models, opt)
        self.addCleanup(learner.close)
        decisions, adv, ret = fixture(reference)
        shards = game_shards(decisions, 2)
        self.assertEqual(sorted(sum(shards, [])), list(range(len(decisions))))
        self.assertTrue(all(len({rank for rank, shard in enumerate(shards) if any(
            decisions[i]['series_id'] == game for i in shard)}) == 1 for game in range(3)))
        poisoned = copy.deepcopy(decisions)
        poisoned[-1]['terminal'] = False
        with self.assertRaises(ValueError):
            game_shards(poisoned, 2)
        owner = threading.get_ident()
        def health():
            self.assertEqual(threading.get_ident(), owner)
        models[0]._checkpoint_safe_point = health
        for _ in range(2):
            want = ppo_step(reference, reference_opt, decisions, adv, ret, 63, target_kl=.02)
            actual = learner.step(decisions, adv, ret, 63, health)
            self.assertFalse(actual['skipped_for_kl'])
            self.assertEqual(len(actual['parallel_decisions_per_card']), 2)
            for key in want.keys() - {'skipped_for_kl'}:
                self.assertAlmostEqual(actual[key], want[key], places=6, msg=key)
            for p, q in zip(reference.parameters(), models[0].parameters()):
                torch.testing.assert_close(p, q, atol=5e-7, rtol=1e-5)
                for key, expected in reference_opt.state[p].items():
                    torch.testing.assert_close(expected, opt.state[q][key], atol=5e-7, rtol=1e-5)
        denied = [dict(d, old_logp=d['old_logp'] + 4) for d in decisions]
        before = [p.detach().clone() for p in models[0].parameters()]
        self.assertTrue(learner.step(denied, adv, ret, 63, health)['skipped_for_kl'])
        for p, saved in zip(models[0].parameters(), before):
            torch.testing.assert_close(p, saved, atol=0, rtol=0)
            self.assertEqual(opt.state[p]['step'].item(), 2)

    def test_service_requires_fixed_idle_bound_devices_and_detached_standard_streams(self):
        uuids = [f'GPU-00000000-0000-0000-0000-00000000000{i}' for i in (4, 5)]
        cards = [{'index': i, 'uuid': uuid, 'arena_mib': 4096} for i, uuid in zip((4, 5), uuids)]
        parameters = {'parallel_gpus': cards, 'gpu_uuid': uuids[0], 'project_root': '/srv/owned',
                      'job': '/srv/owned/jobs/pf1_test_abcdef', 'CPU_cores': 2, 'job_seconds_max': 900,
                      'deadline_unix': 1850, 'work_deadline_unix': 1450, 'engineering_only': True}
        unit, command = service_command(parameters, 1000)
        self.assertEqual(unit, 'ptcg-hybrid-prepare-cpu-abcdef.service')
        self.assertIn('--property=StandardInput=null', command)
        self.assertIn('--property=RuntimeMaxSec=790', command)
        self.assertIn('--property=KillMode=control-group', command)
        self.assertIn('--setenv=CUDA_VISIBLE_DEVICES=' + ','.join(uuids), command)
        self.assertNotIn('--wait', command)
        with self.assertRaises(ValueError):
            gpu_plan({**parameters, 'parallel_gpus': [cards[0], cards[0]]})
        host = {'available_RAM_bytes': 9 * 2**30}
        rows = [(4, uuids[0], 8000), (5, uuids[1], 8000)]
        check_capacity(cards, rows, [], host)
        with self.assertRaises(RuntimeError):
            check_capacity(cards, rows, [(uuids[1], 777, 100)], host)
        with self.assertRaises(RuntimeError):
            check_capacity(cards, [(4, uuids[0], 7000), (5, uuids[1], 1000)], [], host)
        check_capacity(cards, [(4, uuids[0], 3100), (5, uuids[1], 3100)],
                       [(uuid, 100, 4310) for uuid in uuids], host, pid=100)

    def test_no_speed_claim_requires_explicit_frozen_selection_with_measurements(self):
        actual = {'end_to_end_speed_passed': False, 'same_input_comparison': {
            'single': {'end_to_end_seconds': 24, 'GPU_device_seconds': 14},
            'dual': {'end_to_end_seconds': 25, 'GPU_device_seconds': 28}}}
        tradeoff = {'parallel_selection': 'explicit_cost_tradeoff'}
        with self.assertRaisesRegex(ValueError, 'speed-based'):
            validate_parallel_selection({}, tradeoff, actual)
        with self.assertRaisesRegex(ValueError, 'speed-based'):
            validate_parallel_selection(tradeoff, {}, actual)
        with self.assertRaisesRegex(ValueError, 'measured dual'):
            validate_parallel_selection(tradeoff, tradeoff, dict(actual, same_input_comparison={
                'single': actual['same_input_comparison']['single']}))
        validate_parallel_selection(tradeoff, tradeoff, actual)
        validate_parallel_selection({}, {}, {'end_to_end_speed_passed': True})

    def test_cpu_profiles_and_actual_cgroup_caps(self):
        self.assertEqual(cpu_allocation({'CPU_cores': 2}, 3), 2)
        high = {'parallel_cpu_profile': PER_GPU_QUOTA, 'CPU_cores': 8}
        self.assertEqual(cpu_allocation(high, 2), 8)
        self.assertEqual(cpu_allocation(dict(high, CPU_cores=12), 3), 12)
        for params, count in [({'CPU_cores': 8}, 2), (high, 3), (dict(high, CPU_cores=12), 2)]:
            with self.assertRaises(ValueError):
                cpu_allocation(params, count)
        with TemporaryDirectory() as temp:
            mount = Path(temp)
            service = mount / 'app.slice' / 'fixture.service'
            service.mkdir(parents=True)
            parent = service.parent / 'cpu.max'
            parent.write_text('max 100000\n')
            quota = service / 'cpu.max'
            quota.write_text('1200000 100000\n')
            (service/'memory.max').write_text(str(MEMORY_MAX_BYTES))
            (service/'memory.swap.max').write_text('0')
            self.assertEqual(verify_kernel_limits(service, 12, mount=mount, affinity=32)['cpu.max'], '1200000 100000')
            for limit, affinity in [('800000 100000', 32), ('max 100000', 8)]:
                parent.write_text(limit)
                with self.assertRaises(RuntimeError):
                    verify_kernel_limits(service, 12, mount=mount, affinity=affinity)

    def test_exact_terminal_return_keeps_server_and_local_receipts_distinct(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            binding = {'arm': 'S4', 'protocol': 'fixture'}
            identity = {'unit': 'fixture', 'invocation_id': 'a' * 32, 'boot_id': 'one'}
            for name in ('prediction-server-receipts', 'prediction-checkpoints', 'control'):
                (root / name).mkdir()
            for gen in (8, 9):
                payload = bytes([gen]) * 20
                descriptor = {'generation': gen, 'binding': binding, 'checkpoint_bytes': len(payload),
                              'checkpoint_sha256': digest(payload)}
                rel = f'prediction-checkpoints/{gen:06}.zip'
                with zipfile.ZipFile(root / rel, 'x') as archive:
                    archive.writestr('descriptor.json', json.dumps(descriptor))
                    archive.writestr('state.pt', payload)
                package = (root / rel).read_bytes()
                bundle = {'generation': gen, 'relative_path': rel, 'sha256': digest(package),
                          'bytes': len(package), 'descriptor': descriptor}
                receipt = {'schema': SERVER_SCHEMA, 'identity': identity, 'bundle': bundle,
                           'local_archive_pending': True, 'local_ACK_created': False}
                (root / 'prediction-server-receipts' / f'{gen:06}.json').write_text(json.dumps(receipt))
            encoded = gzip.compress(b'whole BO3')
            (root / 'control/one.gz').write_bytes(encoded)
            row = {'arm': 'S4', 'series_id': 0, 'relative_path': 'control/one.gz', 'encoded_bytes': len(encoded),
                   'encoded_sha256': digest(encoded), 'original_bytes': 9, 'original_sha256': digest(b'whole BO3')}
            terminal = {'terminal_and_empty': True, 'identity': identity}
            metrics = {'service_identity': identity, 'checkpoint_bundle': bundle, 'BO3_cursor': 1,
                       'rollout_objects': [row], 'recovery_mode': SERVER_SCHEMA, 'local_archive_pending': True}
            with self.assertRaises(ValueError):
                finish_local_return(root, dict(terminal, terminal_and_empty=False), metrics, identity, binding)
            self.assertFalse((root / 'LOCAL_FULL_RETURN.json').exists())
            result = finish_local_return(root, terminal, metrics, identity, binding)
            self.assertTrue(result['local_full_archive_verified'])
            self.assertEqual(finish_local_return(root, terminal, metrics, identity, binding), result)
            self.assertFalse(receipt['local_ACK_created'])
            (root / 'control/one.gz').write_bytes(encoded[:-1])
            with self.assertRaises(ValueError):
                finish_local_return(root, terminal, metrics, identity, binding)


if __name__ == '__main__':
    unittest.main()
