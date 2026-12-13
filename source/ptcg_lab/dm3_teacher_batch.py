"""Pack stateless teacher-forced operations while retaining full-game GRU order."""
from contextlib import nullcontext

import numpy as np
import torch
from torch.nn.attention import SDPBackend, sdpa_kernel

from .tr17_fp32_norm import configure_gpu_path
from .tr17_policy_extensions import complete_sequences


def validate_game(game):
    if len(complete_sequences(game)) != 1 or any(
        item.get('source_role') != 'teacher_forced_current_learner_forward_only' for item in game
    ):
        raise ValueError('Teacher batching requires one complete public actor game')


def chunks(steps, maximum_rows=16):
    start, rows = 0, 0
    for index, (step, _) in enumerate(steps):
        size = len(step['rows'])
        if rows and rows + size > maximum_rows:
            yield steps[start:index]
            start, rows = index, 0
        rows += size
    if rows:
        yield steps[start:]


def run_game(model, game, stop, *, safe_point=None):
    validate_game(game)
    flattened = [(step, i == 0) for item in game for i, step in enumerate(item['steps'])]
    device = next(model.parameters()).device
    memory = None
    logp_parts, selected_parts, value_parts = [], [], []
    if device.type == 'cuda':
        configure_gpu_path()
    with sdpa_kernel(SDPBackend.MATH) if device.type == 'cuda' else nullcontext():
        for group in chunks(flattened):
            if safe_point is not None:
                safe_point()
            rows = torch.from_numpy(np.concatenate([step['rows'] for step, _ in group])).to(device)
            base, context = model._encode_step(rows)
            memories, widths = [], []
            index = 0
            for step, advance in group:
                if advance:
                    if memory is None:
                        memory = context.new_zeros(1, model.options['memory_size'])
                    memory = model.memory(context[index:index + 1], memory)
                width = len(step['rows'])
                memories.append(memory)
                widths.append(width)
                index += width
            projection = model.memory_projection(torch.cat(memories))
            if any(width != 1 for width in widths):
                projection = torch.repeat_interleave(
                    projection, torch.tensor(widths, device=device), dim=0, output_size=len(rows))
            scores, values = model._score_step(rows, base, context + projection)
            # STOP occupies n for each step. Remaining positions are padding.
            width = max(step['n'] + 1 for step, _ in group)
            gather = np.zeros((len(group), width), np.int64)
            valid = np.zeros_like(gather, dtype=bool)
            targets, first_rows, overflow = [], [], []
            offset = 0
            for i, (step, advance) in enumerate(group):
                mapped, n = step['mapping'], step['n']
                ri, ci = np.where((mapped >= 0) & (mapped < n))
                raw = mapped[ri, ci]
                if len(raw) != n or len(np.unique(raw)) != n:
                    raise ValueError('Missing or repeated teacher action candidate')
                gather[i, raw] = (offset + ri) * scores.shape[1] + ci
                gather[i, n] = offset * scores.shape[1] + stop
                valid[i, :n + 1] = True
                targets.append(step['target'])
                if advance:
                    first_rows.append(offset)
                if widths[i] > 1:
                    overflow.append((offset, widths[i]))
                offset += widths[i]
            for offset, length in overflow:
                section = scores[offset:offset + length, stop]
                if not torch.allclose(section, section[:1].expand_as(section), atol=1e-4, rtol=1e-4):
                    raise ValueError('Chunk STOP scores disagree')
            logits = scores.flatten()[torch.from_numpy(gather).to(device)]
            logits = logits.double().masked_fill(~torch.from_numpy(valid).to(device), -torch.inf)
            normal = torch.log_softmax(logits, dim=1)
            chosen = normal.gather(1, torch.tensor(targets, device=device)[:, None]).flatten()
            logp_parts.extend(normal[i, :step['n'] + 1] for i, (step, _) in enumerate(group))
            selected_parts.append(chosen)
            if first_rows:
                value_parts.append(values[first_rows, 0])
    selected = torch.cat(selected_parts)
    joint = torch.stack([part.sum() for part in selected.split([len(d['steps']) for d in game])])
    return logp_parts, joint, torch.cat(value_parts)


def check_game_pair(cpu, gpu, game):
    left, left_joint, left_value = cpu
    right, right_joint, right_value = gpu
    right_joint, right_value = right_joint.cpu(), right_value.cpu()
    left = torch.cat(left).cpu()
    right = torch.cat(right).cpu()
    if (left.shape != right.shape or not torch.isfinite(left).all() or not torch.isfinite(right).all()
            or not torch.equal(left < -1e8, right < -1e8)):
        raise ValueError('Teacher full action support differs')
    return {
        'all_action_probability_max_abs': float((left.exp() - right.exp()).abs().max()),
        'selected_logp_max_abs': float((left_joint.cpu() - right_joint).abs().max()),
        'value_max_abs': float((left_value.cpu() - right_value).abs().max()),
        'full_action_logp_max_abs': float((left - right).abs().max()),
        'real_decisions': len(game),
        'conditional_steps': sum(len(item['steps']) for item in game),
    }


def audit_batch(model, games, stop, output, revision):
    from .framework_v2_training import semantic_digest
    from .io import atomic_json, utcnow
    from .pb2_gpu_checks import validate_parity_metrics
    from .tr17_rl_core import rng_state
    from .tr17_sampling import cpu_replica

    before = semantic_digest(rng_state())
    replica = cpu_replica(model)
    fields = ('all_action_probability_max_abs', 'selected_logp_max_abs', 'value_max_abs', 'full_action_logp_max_abs')
    sums = ('real_decisions', 'conditional_steps')
    result = {key: 0 for key in (*fields, *sums)}
    output.mkdir(parents=True, exist_ok=True)
    with torch.no_grad():
        for game in games:
            observed = check_game_pair(run_game(replica, game, stop), run_game(model, game, stop), game)
            for key in fields:
                result[key] = max(result[key], observed[key])
            for key in sums:
                result[key] += observed[key]
    if semantic_digest(rng_state()) != before:
        raise ValueError('DM3 teacher parity consumed a training RNG stream')
    result.update(at=utcnow(), version=revision, tolerance=1e-4, complete=False, no_RNG_draws=True,
                  full_complete_game_hidden_replay=True, input_role='current_learner_teacher_forcing',
                  public_demonstrations_not_behavior_PPO_data=True, PPO_effective_unique_credit=0,
                  complete_actor_games=len(games), optimizer_steps_during_parity=0)
    try:
        validate_parity_metrics(result)
    except ValueError:
        atomic_json(output / 'PB2-real-input-parity-failed.json', result)
        raise
    result['complete'] = True
    atomic_json(output / 'PB2-real-input-parity.json', result)
    atomic_json(output / 'PB2-BC-input-parity.json', result)
    return result
