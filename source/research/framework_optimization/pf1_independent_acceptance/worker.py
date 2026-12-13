"""Two disposable GPU workers, with a real process-exit/cold-restore boundary."""
import os
from pathlib import Path
import random
import sys
import time

# An isolated interpreter (-I) only imports from the frozen per-run copy.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from accept import checked_plan, put, read, sha, test_identity, verified_limits


def smoke(job, phase, digest):
    plan = checked_plan(job, digest)
    identity, cgroup = test_identity(job)
    verified_limits(cgroup, plan['disk']['number'])
    build = read(job / 'build.json')
    if (build['source_sha256'] != plan['hashes']['ptcg_lab/fixed_cuda_arena.cpp'] or
            build['library_sha256'] != sha(job / 'arena.so')):
        raise ValueError('Built arena does not match the independent service receipt')
    import numpy as np
    import torch
    from ptcg_lab.fixed_cuda import FixedCUDA
    from ptcg_lab.parallel_ppo import ParallelPPO
    from ptcg_lab.pf1_policy import fresh_head, optimizer_for
    from ptcg_lab.tensor_io import atomic_torch_save
    from ptcg_lab.tr17_rl_core import evaluate_decisions, ppo_step

    torch.set_num_threads(1)
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.use_deterministic_algorithms(True)
    random.seed(11)
    np.random.seed(19)
    torch.manual_seed(23)
    memory = FixedCUDA(plan['cards'], job / 'arena.so')
    torch.cuda.manual_seed_all(29)

    def publish_progress(stage, step, **extra):
        put(job / 'progress.json', {'stage': stage, 'optimizer_steps': step, 'worker_pid': os.getpid(),
                                  'identity': identity, 'time_unix': time.time(), 'monotonic': time.monotonic(), **extra})

    def setup_fixture(model):
        generator = np.random.default_rng(17)
        games = []
        # Three full rounds of a synthetic BO3, with unequal replay lengths.
        for round_index, length in enumerate((2, 5, 3)):
            for index in range(length):
                row = generator.normal(0, .2, (1, model.width)).astype(np.float32)
                row[:, -64:] = 1
                mapping = np.full((1, 64), -1, dtype=np.int32)
                mapping[0, :3] = range(3)
                games.append({'series_id': 0, 'round': round_index, 'learner_seat': 0, 'policy_version': 0,
                              'sequence_start': index == 0, 'sequence_index': index,
                              'terminal': index == length - 1,
                              'steps': [{'rows': torch.from_numpy(row), 'mapping': torch.from_numpy(mapping),
                                         'n': 3, 'target': index % 3}]})
        with torch.no_grad():
            logp, value, _ = evaluate_decisions(model, decode(games), 63)
        for i, decision in enumerate(games):
            decision.update(old_logp=float(logp[i]), old_value=float(value[i]))
        return {'decisions': games, 'advantages': torch.from_numpy(generator.normal(size=len(games)).astype('float32')),
                'returns': torch.from_numpy(generator.normal(size=len(games)).astype('float32'))}

    def decode(games):
        return [dict(d, steps=[dict(s, rows=s['rows'].numpy(), mapping=s['mapping'].numpy()) for s in d['steps']])
                for d in games]

    def cpu_copy(value):
        if torch.is_tensor(value):
            return value.detach().cpu().clone()
        if isinstance(value, dict):
            return {key: cpu_copy(v) for key, v in value.items()}
        if isinstance(value, list):
            return [cpu_copy(v) for v in value]
        if isinstance(value, tuple):
            return tuple(cpu_copy(v) for v in value)
        return value

    def rng_state():
        name, keys, index, has_gauss, cached = np.random.get_state()
        return {'python': random.getstate(), 'numpy': (name, keys.tolist(), index, has_gauss, cached),
                'torch': torch.get_rng_state(), 'cuda': torch.cuda.get_rng_state_all()}

    def restore_rng(state):
        random.setstate(state['python'])
        name, keys, index, has_gauss, cached = state['numpy']
        np.random.set_state((name, np.asarray(keys, dtype=np.uint32), index, has_gauss, cached))
        torch.set_rng_state(state['torch'])
        if len(state['cuda']) != 2:
            raise ValueError('Expected both original CUDA RNG states')
        torch.cuda.set_rng_state_all(state['cuda'])

    def check_rng(state):
        actual = rng_state()
        if actual['python'] != state['python'] or actual['numpy'] != state['numpy']:
            raise ValueError('Python or NumPy RNG restore differs')
        close_matches(actual['torch'], state['torch'], tolerance=0.)
        close_matches(actual['cuda'], state['cuda'], tolerance=0.)

    def write_state(name, step, inputs):
        path = job / name
        atomic_torch_save(path, {'plan_sha256': digest, 'identity': identity, 'writer_pid': os.getpid(),
                                'step': step, 'inputs': inputs, 'model': cpu_copy(models[0].state_dict()),
                                'optimizer': cpu_copy(opt.state_dict()), 'rng': rng_state()}, replace=False)
        return sha(path)

    def load_state(name, expected, expected_step):
        path = job / name
        if sha(path) != expected:
            raise ValueError(f'Checkpoint SHA differs: {name}')
        state = torch.load(path, weights_only=True, map_location='cpu')
        if (state['identity'] != identity or state['plan_sha256'] != digest or
                state['step'] != expected_step or state['writer_pid'] == os.getpid()):
            raise ValueError('Cold restore does not bind the original process and checkpoint')
        return state

    def update(inputs):
        decisions = decode(inputs['decisions'])
        data = decisions, inputs['advantages'].numpy(), inputs['returns'].numpy()
        result = parallel.step(*data, 63, memory.verify, memory.verify_allocations)
        if result['skipped_for_kl'] or len(result['parallel_decisions_per_card']) != 2:
            raise RuntimeError('No positive complete-game PPO update on both cards')
        memory.verify(force=True)
        return data, result

    def close_matches(left, right, tolerance=5e-6):
        torch.testing.assert_close(left, right, atol=tolerance, rtol=0.)

    models = []
    for rank in range(2):
        with memory.scope(rank):
            models.append(fresh_head('S4', 12).to(f'cuda:{rank}'))
    opt = optimizer_for(models[0])
    parallel = ParallelPPO(models, opt, memory.scope)
    try:
        if phase == 'warm':
            reference = fresh_head('S4', 12)
            reference_opt = optimizer_for(reference)
            inputs = setup_fixture(reference)
            hashes = {}
            for step in (1, 2, 3):
                data, result = update(inputs)
                expected = ppo_step(reference, reference_opt, *data, 63, target_kl=.02)
                if expected['skipped_for_kl']:
                    raise RuntimeError('The CPU reference did not apply the same update')
                close_matches({key: result[key] for key in expected}, expected)
                close_matches(cpu_copy(models[0].state_dict()), reference.state_dict())
                close_matches(cpu_copy(opt.state_dict()), reference_opt.state_dict())
                name = f'check-{step}.pt'
                hashes[name] = write_state(name, step, inputs)
                publish_progress('disconnect_window' if step == 1 else 'continued', step,
                                 checkpoint_sha256=hashes[name], per_gpu=result['parallel_decisions_per_card'])
                if step == 1:
                    deadline = time.monotonic() + 75
                    while time.monotonic() < deadline:
                        memory.verify()
                        time.sleep(1)
            put(job / 'warm-hashes.json', hashes)
        else:
            hashes = read(job / 'warm-hashes.json')
            checkpoint = load_state('check-2.pt', hashes['check-2.pt'], 2)
            expected = load_state('check-3.pt', hashes['check-3.pt'], 3)
            with memory.scope(0):
                models[0].load_state_dict(checkpoint['model'])
                opt.load_state_dict(checkpoint['optimizer'])
            restore_rng(checkpoint['rng'])
            check_rng(checkpoint['rng'])
            close_matches(cpu_copy(models[0].state_dict()), checkpoint['model'], tolerance=0.)
            close_matches(cpu_copy(opt.state_dict()), checkpoint['optimizer'], tolerance=0.)
            _, result = update(checkpoint['inputs'])
            close_matches(cpu_copy(models[0].state_dict()), expected['model'])
            close_matches(cpu_copy(opt.state_dict()), expected['optimizer'])
            check_rng(expected['rng'])
            put(job / 'cold.json', {'restored_sha256': hashes['check-2.pt'], 'reference_next_sha256': hashes['check-3.pt'],
                'original_worker_pid': checkpoint['writer_pid'], 'cold_worker_pid': os.getpid(),
                'next_update_max_absolute_tolerance': 5e-6, 'optimizer_steps': 3, 'per_gpu': result['parallel_decisions_per_card']})
            hashes['cold.json'] = sha(job / 'cold.json')
            put(job / 'sha256.json', hashes)
            publish_progress('cold_verified', 3)
    finally:
        parallel.close()


if __name__ == '__main__':
    if len(sys.argv) != 4 or sys.argv[1] not in ('warm', 'cold'):
        raise SystemExit('Worker only runs under the independent service')
    smoke(Path(sys.argv[2]), sys.argv[1], sys.argv[3])
