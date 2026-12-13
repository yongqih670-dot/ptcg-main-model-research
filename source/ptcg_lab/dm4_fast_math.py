"""FP32 CUDA recurrent replay with complete-game PPO credit."""
from contextlib import nullcontext
from dataclasses import dataclass

import numpy as np
import torch
from torch.nn.attention import SDPBackend, sdpa_kernel

from .dm3_teacher_batch import chunks
from .tr17_policy_extensions import complete_sequences, value_parameter
from .tr17_rl_core import UNUSED


def strict_cuda():
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    torch.use_deterministic_algorithms(True)


@dataclass
class Replay:
    logp: torch.Tensor
    value: torch.Tensor
    entropy: torch.Tensor


def replay(model, decisions, stop, safe_point=None):
    groups = complete_sequences(decisions)
    device = next(model.parameters()).device
    outputs = []
    for game in groups:
        active = [decisions[i] for i in game]
        steps = [(step, j == 0) for decision in active for j, step in enumerate(decision['steps'])]
        hidden = None
        actions, values, entropies = [], [], []
        with sdpa_kernel(SDPBackend.MATH) if device.type == 'cuda' else nullcontext():
            for group in chunks(steps, maximum_rows=16):
                if safe_point:
                    safe_point()
                rows = torch.from_numpy(np.concatenate([step['rows'] for step, _ in group])).to(device)
                base, features = model._encode_step(rows)
                width = max(step['n'] + 1 for step, _ in group)
                gather = np.zeros((len(group), width), np.int64)
                valid = np.zeros_like(gather, dtype=bool)
                targets, first, carry, counts = [], [], [], []
                offset = 0
                for i, (step, advance) in enumerate(group):
                    if advance:
                        if hidden is None:
                            hidden = features.new_zeros((1, model.options['memory_size']))
                        hidden = model.memory(features[offset:offset + 1], hidden)
                        first.append(offset)
                    n, mapping = step['n'], step['mapping']
                    r, c = np.where((mapping >= 0) & (mapping < n))
                    choices = mapping[r, c]
                    if len(choices) != n or len(np.unique(choices)) != n:
                        raise ValueError('Raw action support is incomplete during DM4 recurrent replay')
                    gather[i, choices] = (offset + r) * mapping.shape[1] + c
                    gather[i, n] = offset * mapping.shape[1] + stop
                    valid[i, :n + 1] = True
                    targets.append(step['target'])
                    carry.append(hidden)
                    counts.append(len(step['rows']))
                    offset += counts[-1]
                projection = model.memory_projection(torch.cat(carry))
                if any(n != 1 for n in counts):
                    projection = torch.repeat_interleave(projection, torch.tensor(counts, device=device),
                                                         dim=0, output_size=len(rows))
                scores, headings = model._score_step(rows, base, features + projection)
                pos = 0
                for size in counts:
                    if size > 1:
                        stop_scores = scores[pos:pos + size, stop]
                        if not torch.allclose(stop_scores, stop_scores[:1].expand_as(stop_scores), atol=1e-4, rtol=1e-4):
                            raise ValueError('Legal STOP differs across option chunks')
                    pos += size
                if first:
                    values.append(headings[first, 0])
                mask = torch.from_numpy(valid).to(device)
                logits = scores.flatten()[torch.from_numpy(gather).to(device)].double().masked_fill(~mask, -torch.inf)
                logp = logits.log_softmax(dim=1)
                actions.append(logp.gather(1, torch.tensor(targets, device=device)[:, None]).flatten())
                entropies.append(-(logp.exp() * torch.where(mask & torch.isfinite(logp), logp, 0)).sum(dim=1))
        widths = [len(d['steps']) for d in active]
        outputs.append(Replay(torch.stack([x.sum() for x in torch.cat(actions).split(widths)]),
                              torch.cat(values), torch.stack([x.sum() for x in torch.cat(entropies).split(widths)])))
    return Replay(*(torch.cat([getattr(item, name) for item in outputs]) for name in ('logp','value','entropy')))


def behavior_logp(model, decisions, stop, safe_point=None):
    with torch.no_grad():
        old = replay(model, decisions, stop, safe_point).logp.cpu().numpy()
    difference = np.abs(old - np.asarray([x['old_logp'] for x in decisions]))
    if not np.isfinite(difference).all():
        raise ValueError('Nonfinite CPU sampler or CUDA learner behavior logp')
    return old, {'decisions':len(decisions),'max_abs':float(difference.max()),
                 'p99_abs':float(np.quantile(difference,.99)), 'mean_abs':float(difference.mean())}


def ppo_step(model, optimizer, decisions, old, advantages, returns, stop, settings, *, first=False, safe_point=None):
    scores = replay(model, decisions, stop, safe_point)
    device = scores.logp.device
    behavior = torch.as_tensor(old,device=device,dtype=torch.float64)
    advantage = torch.as_tensor(advantages,device=device)
    expected = torch.as_tensor(returns,device=device)
    log_ratio = scores.logp - behavior
    ratio = log_ratio.exp()
    ratio_error = float((ratio - 1).abs().detach().max())
    if first and (not np.isfinite(ratio_error) or ratio_error > 1e-6):
        raise ValueError(f'Initial importance ratio differs from one by {ratio_error:.9g}')
    clip = settings['clip']
    policy_loss = -torch.minimum(ratio * advantage, ratio.clamp(1 - clip, 1 + clip) * advantage).mean()
    value_loss = (scores.value - expected).square().mean()
    entropy = scores.entropy.mean()
    loss = policy_loss + settings['value_loss_coefficient'] * value_loss - settings['entropy_coefficient'] * entropy
    if not torch.isfinite(loss):
        raise ValueError('Nonfinite DM4 PPO loss')
    kl = float(((ratio - 1) - log_ratio).mean().detach())
    metrics = {'approx_kl':kl,'entropy':float(entropy.detach()),'value_loss':float(value_loss.detach()),
               'policy_loss':float(policy_loss.detach()),'first_batch_ratio_max_abs':ratio_error if first else None,
               'skipped_for_kl':kl > settings['target_kl']}
    if metrics['skipped_for_kl']:
        return metrics
    optimizer.zero_grad(set_to_none=True)
    if settings.get('critic_updates_shared_trunk',True):
        loss.backward()
    else:
        head = [p for name,p in model.named_parameters() if p.requires_grad and value_parameter(name)]
        weighted_value = value_loss * settings['value_loss_coefficient']
        head_gradients = torch.autograd.grad(weighted_value, head, retain_graph=True, allow_unused=True)
        (policy_loss - settings['entropy_coefficient'] * entropy).backward()
        for parameter, gradient in zip(head, head_gradients, strict=True):
            if parameter.grad is not None and torch.count_nonzero(parameter.grad):
                raise ValueError('Policy gradient reached the blind value head')
            parameter.grad = gradient.detach() if gradient is not None else None
    if any(p.grad is not None for name,p in model.named_parameters() if name.removeprefix('base.').startswith(UNUSED)):
        raise ValueError('A private or auxiliary parameter received a gradient')
    norm = torch.nn.utils.clip_grad_norm_([p for p in model.parameters() if p.requires_grad],
                                        settings['max_grad_norm'],error_if_nonfinite=True)
    optimizer.step()
    metrics.update(loss=float(loss.detach()),grad_norm=float(norm),
                   clip_fraction=float(((ratio-1).abs() > clip).float().mean().detach()))
    return metrics
