"""Local contract tests. CUDA/systemd are intentionally not launched here."""
from contextlib import nullcontext
from datetime import datetime, timezone
from itertools import count
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import torch

import accept
import worker
import ptcg_lab.fixed_cuda as fixed_cuda


def write(path, value):
    path.write_text(json.dumps(value), encoding='utf-8')


def uuid(number):
    return f'GPU-00000000-0000-0000-0000-{number:012d}'


class IndependentAcceptance(unittest.TestCase):
    def test_selected_cards_must_be_distinct_authorized_idle_and_not_training(self):
        g4, g5, g6 = (uuid(i) for i in (4, 5, 6))
        inventory = [(i, uuid(i), 9000, 0) for i in range(4, 7)]
        apps = [(g6, '12')]
        cards = accept.select_cards([g5, g4], g6, inventory, apps)
        self.assertEqual([x['index'] for x in cards], [5, 4])
        self.assertEqual([x['arena_mib'] for x in cards], [4096, 4096])
        with self.assertRaises(ValueError):
            accept.select_cards([g5, g6], g6, inventory, apps)
        with self.assertRaises(RuntimeError):
            accept.select_cards([g5, g4], g6, inventory, apps + [(g4, '55')])

    def test_resource_gate_uses_actual_kernel_io_entry(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            for name, value in {'cpu.max': '100000 100000', 'memory.max': str(accept.RAM),
                                'memory.swap.max': '0'}.items():
                (root / name).write_text(value)
            actual = ' '.join(f'{key}={value}' for key, value in accept.IO.items())
            (root / 'io.max').write_text('8:0 ' + actual + '\n')
            self.assertEqual(accept.verified_limits(root, '8:0')['disk'], '8:0')
            with self.assertRaises(RuntimeError):
                accept.verified_limits(root, '8:16')
            (root / 'io.max').write_text('8:0 ' + actual.replace('wiops=32', 'wiops=max') + '\n')
            with self.assertRaises(RuntimeError):
                accept.verified_limits(root, '8:0')

    def test_protected_pid_and_checkpoint_age_stop_acceptance(self):
        with TemporaryDirectory() as temporary:
            training = Path(temporary)
            acks = training / 'prediction-acks'
            acks.mkdir()
            bundle = {'generation': 18, 'sha256': 'unchanged'}
            watch = {'pid': 123, 'gpu': uuid(6), 'job': str(training), 'max_progress_age': 180, 'start_ticks': 10}
            write(training / 'progress.json', {'checkpoint_bundle': bundle, 'at': datetime.now(timezone.utc).isoformat()})
            ack = acks / '000018.json'
            write(ack, {'checkpoint_bundle': bundle, 'server_committed_monotonic': time.monotonic() - 2})
            apps = [(uuid(6), '123')]
            with patch.object(accept, 'pid_start', return_value=10):
                self.assertEqual(accept.protected_sample({'training': watch}, apps)['ack_generation'], 18)
                write(ack, {'checkpoint_bundle': bundle, 'server_committed_monotonic': time.monotonic() - 601})
                with self.assertRaisesRegex(RuntimeError, 'checkpoint age'):
                    accept.protected_sample({'training': watch}, apps)
            with patch.object(accept, 'pid_start', return_value=11):
                with self.assertRaisesRegex(RuntimeError, 'identity changed'):
                    accept.protected_sample({'training': watch}, apps)
            with self.assertRaisesRegex(RuntimeError, 'progress age'):
                accept.health_limits(181, 10, 180)

    def test_guard_terminates_only_the_acceptance_process_group(self):
        with TemporaryDirectory() as temporary:
            job = Path(temporary)
            training = {'pid': 123, 'gpu': uuid(6)}
            cards = [{'uuid': uuid(i), 'index': i, 'arena_mib': 4096} for i in (4, 5)]
            healthy = {'progress_at': 1, 'ack_generation': 3, 'ack_monotonic': 1}
            plan = {'max_seconds': 480, 'training': training, 'cards': cards, 'baseline': healthy,
                    'disk': {'number': '8:0'}, 'python': 'own-python'}
            child = Mock(pid=991)
            child.poll.return_value = None
            identity = {'unit': 'independent', 'invocation_id': 'one', 'boot_id': 'boot'}
            with patch.object(accept, 'checked_plan', return_value=plan), \
                    patch.object(accept, 'test_identity', return_value=(identity, job)), \
                    patch.object(accept, 'verified_limits', return_value={}), \
                    patch.object(accept, 'reserves'), patch.object(accept, 'gpu_rows', return_value=([], [])), \
                    patch.object(accept, 'select_cards', return_value=cards), \
                    patch.object(accept, 'protected_sample', side_effect=[healthy, RuntimeError('protected training stalled')]), \
                    patch.object(accept, 'put', side_effect=write), patch.object(accept.signal, 'signal'), \
                    patch.object(accept.subprocess, 'Popen', return_value=child), \
                    patch.object(accept.os, 'killpg', create=True) as kill, \
                    patch.dict(accept.os.environ, {key: 'value' for key in (
                        'INVOCATION_ID', 'CUDA_VISIBLE_DEVICES', 'CUBLAS_WORKSPACE_CONFIG', 'PYTORCH_ALLOC_CONF',
                        'OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'HOME', 'TMPDIR',
                        'XDG_CACHE_HOME', 'CUDA_CACHE_PATH')}):
                with self.assertRaisesRegex(RuntimeError, 'protected training stalled'):
                    accept.supervise(job, 'plan')
            kill.assert_called_once_with(991, accept.signal.SIGTERM)
            self.assertEqual(accept.read(job / 'outcome.json')['status'], 'FAIL')

    def test_isolated_checkpoint_cold_next_step_and_local_return_on_cpu_surrogate(self):
        class CPUArena:
            def __init__(self, _cards, _path):
                pass

            def scope(self, _rank):
                return nullcontext()

            def verify(self, **_kwargs):
                pass

            def verify_allocations(self):
                pass

        with TemporaryDirectory() as temporary:
            job = Path(temporary)
            (job / 'arena.so').write_bytes(b'not a CUDA library, CPU test surrogate only')
            write(job / 'build.json', {'source_sha256': 'source', 'library_sha256': accept.sha(job / 'arena.so')})
            plan = {'cards': [uuid(4), uuid(5)], 'disk': {'number': '8:0'},
                    'hashes': {'ptcg_lab/fixed_cuda_arena.cpp': 'source'}}
            identity = {'unit': 'isolated', 'invocation_id': 'one', 'boot_id': 'boot'}
            plain_to = torch.nn.Module.to

            def cpu_to(model, device, *args, **kwargs):
                return plain_to(model, 'cpu' if str(device).startswith('cuda:') else device, *args, **kwargs)

            captured = []

            def capture(path, value):
                write(path, value)
                if value.get('stage') == 'disconnect_window':
                    captured.append(value)

            with patch.object(worker, 'checked_plan', return_value=plan), \
                    patch.object(worker, 'test_identity', return_value=(identity, job)), \
                    patch.object(worker, 'verified_limits'), patch.object(worker, 'put', side_effect=capture), \
                    patch.object(worker, 'time', SimpleNamespace(monotonic=lambda: next(clock), time=lambda: next(wall))), \
                    patch.object(worker, 'os', SimpleNamespace(getpid=lambda: next_pid[0])), \
                    patch.object(fixed_cuda, 'FixedCUDA', CPUArena), patch.object(torch.nn.Module, 'to', cpu_to), \
                    patch.object(torch.cuda, 'get_rng_state_all', return_value=[torch.zeros(3), torch.ones(3)]), \
                    patch.object(torch.cuda, 'set_rng_state_all'):
                clock, wall, next_pid = count(step=80), count(step=80), [10]
                worker.smoke(job, 'warm', 'plan')
                next_pid[0] = 11
                worker.smoke(job, 'cold', 'plan')

            cold = accept.read(job / 'cold.json')
            terminal = {'terminal_and_empty': True, 'systemd': {'Result': 'success', 'ExecMainStatus': '0'},
                        'identity': identity, 'progress': accept.read(job / 'progress.json'),
                        'GPU_seconds_from_service_clock': 0,
                        'outcome': {'status': 'FUNCTION_PASS_SERVER_ONLY', 'identity': identity,
                                    'conservative_GPU_seconds': 0, 'cold': cold}}
            before = {'identity': identity, 'progress': captured[0]}
            self.assertEqual(accept.verify_return(job, before, terminal)['status'], 'FUNCTION_PASS_LOCAL_ARCHIVE_VERIFIED')
            with self.assertRaisesRegex(RuntimeError, 'advancing invocation'):
                accept.verify_return(job, dict(before, identity={'different': True}), terminal)
            (job / 'check-2.pt').write_bytes(b'corrupt')
            with self.assertRaisesRegex(RuntimeError, 'file SHA differs'):
                accept.verify_return(job, before, terminal)


if __name__ == '__main__':
    unittest.main()
