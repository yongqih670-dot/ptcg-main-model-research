"""Use real frozen whole games to compare scalar and packed BC computations."""
import os
import time

from dm3_common import BC_MODEL, BC_ORIGIN, ROOT, STAGE, load, ref, save, utcnow

import torch
from ptcg_lab.dm3_teacher_batch import check_game_pair, run_game
from ptcg_lab.pb2_bc_checks import teacher_reference
from ptcg_lab.pb2_bc_data import load_teacher_game
from ptcg_lab.pb2_gpu_checks import validate_parity_metrics
from ptcg_lab.tr17_rl_core import evaluate_sequences, load_full_actor


def main():
    started = time.monotonic()
    torch.set_num_threads(4)
    options = dict(zone_readout=True, memory_size=128, heads=4)
    model, features, _ = load_full_actor(BC_ORIGIN, BC_MODEL, reset_value=False, model_extensions=options)
    stop = features.b.STOP
    supervision = STAGE / 'supervision'
    inputs = {row['sha256']: row for row in load(supervision / 'SOURCES.json')}
    dataset = load(supervision / 'DATASET.json')
    available = [game for group in dataset['train_groups'] for game in group['games']]
    available.sort(key=lambda row: (row['metadata']['nonforced'], row['arrays']['sha256']))
    positions = (0, len(available)//8, len(available)//4, len(available)//2, len(available)*3//4, -1)
    details = []
    for index in positions:
        entry = available[index]
        obj = entry['arrays']
        decisions = load_teacher_game(ROOT / inputs[obj['sha256']]['local_path'], entry['metadata'],
                                      learner_revision=0, expected_sha256=obj['sha256'],
                                      expected_logical_sha256=obj['logical_array_sha256'])
        with torch.no_grad():
            wall = time.monotonic()
            scalar = teacher_reference(model, [decisions], stop)[0]
            scalar_time = time.monotonic() - wall
            scalar_values = ([torch.from_numpy(step['old_full_logp']) for d in scalar for step in d['steps']],
                             torch.tensor([d['old_logp'] for d in scalar], dtype=torch.double),
                             torch.tensor([d['old_value'] for d in scalar]))
            wall = time.monotonic()
            batched = run_game(model, decisions, stop)
            packed_time = time.monotonic() - wall
            check = check_game_pair(scalar_values, batched, decisions)
            validate_parity_metrics(check)
        row = dict(check, input_sha256=obj['sha256'], game=entry['metadata']['group_id'],
                   scalar_wall_seconds=scalar_time, packed_wall_seconds=packed_time)
        details.append(row)
        print(row, flush=True)
        if index == len(available)//8:
            first = -evaluate_sequences(model, decisions, stop)[0].mean()
            first.backward()
            gradients = {name: p.grad.detach().clone() for name, p in model.named_parameters() if p.grad is not None}
            model.zero_grad(set_to_none=True)
            second = -run_game(model, decisions, stop)[1].mean()
            second.backward()
            result = {name: p.grad for name, p in model.named_parameters() if p.grad is not None}
            if set(result) != set(gradients):
                raise ValueError('Teacher batching changed trainable actor gradient coverage')
            errors = {name: float((p - gradients[name]).abs().max()) for name, p in result.items()}
            maximum = max(errors.values())
            if not all(any(name.startswith(prefix) and torch.count_nonzero(gradients[name])
                           for name in gradients) for prefix in ('base.', 'zone_attention.', 'memory.', 'policy_residual.')):
                raise ValueError('Original teacher game did not exercise all actor components')
            if maximum > 5e-5:
                raise ValueError(f'Packed actor gradient changed by {maximum}')
            model.zero_grad(set_to_none=True)
    save(STAGE / 'PACKED_TEACHER_CPU_ACCEPTANCE.json', {
        'at': utcnow(), 'complete': True, 'games': details, 'max_abs_gradient_error': maximum,
        'gradient_tensor_count': len(gradients), 'fresh_optimizer_steps': 0, 'ppo_credit': 0,
        'scalar_and_packed_actor_model': ref(BC_ORIGIN / 'model.pt'),
        'source_code': ref(ROOT / 'ptcg_lab/dm3_teacher_batch.py'),
        'wall_seconds': time.monotonic() - started, 'process_id': os.getpid(),
    })


if __name__ == '__main__':
    main()
