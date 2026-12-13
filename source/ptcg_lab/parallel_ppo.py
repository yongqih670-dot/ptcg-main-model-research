"""Complete-game data parallel PPO with one authoritative model and Adam."""
from concurrent.futures import ThreadPoolExecutor, wait
from contextlib import nullcontext

import torch

from .tr17_policy_extensions import complete_sequences
from .tr17_rl_core import UNUSED, evaluate_decisions


def game_shards(decisions, count):
    """Balance conditional forwards while retaining all decisions of each game."""
    games = complete_sequences(decisions)
    shards = [[] for _ in range(min(count, len(games)))]
    loads = [0] * len(shards)
    costs = [sum(len(decisions[i]['steps']) for i in game) for game in games]
    assignments = [0] * len(games)
    for i in sorted(range(len(games)), key=lambda i: -costs[i]):
        rank = min(range(len(shards)), key=loads.__getitem__)
        assignments[i] = rank
        loads[rank] += costs[i]
    for rank, game in zip(assignments, games):
        shards[rank].extend(game)
    return shards


class ParallelPPO:
    """Each replica owns its forward/backward graph. Only the primary steps Adam."""

    def __init__(self, models, optimizer, scope=None):
        if not models:
            raise ValueError('At least one learner is required')
        self.models = models
        self.optimizer = optimizer
        self.scope = scope or (lambda rank: nullcontext())
        self.devices = [next(model.parameters()).device for model in models]
        self.pool = ThreadPoolExecutor(max_workers=len(models))

    def close(self):
        self.pool.shutdown(wait=True, cancel_futures=True)

    def _rank(self, rank, fn, *args):
        with self.scope(rank), torch.autograd.set_multithreading_enabled(False):
            return fn(rank, *args)

    def _run(self, fn, arguments, health):
        pending = [self.pool.submit(self._rank, i, fn, *args) for i, args in enumerate(arguments)]
        try:
            remaining = set(pending)
            while remaining:
                done, remaining = wait(remaining, timeout=.5)
                for future in done:
                    future.result()
                if remaining:
                    health()
            return [future.result() for future in pending]
        finally:
            # Leave no graph/thread running if a rank or the health guard fails.
            for future in pending:
                future.cancel()
            wait(pending)

    @torch.no_grad()
    def _refresh(self, rank):
        if rank:
            self.models[rank].load_state_dict(self.models[0].state_dict(), strict=True)

    def _forward(self, rank, decisions, advantage, returns, stop, scale_mean, scale_std):
        model = self.models[rank]
        self._refresh(rank)
        model.zero_grad(set_to_none=True)
        if getattr(model, '_frozen_tables', None) is not None:
            raise ValueError('Learner has stale frozen tables')
        device = self.devices[rank]
        old = torch.tensor([d['old_logp'] for d in decisions], device=device, dtype=torch.float64)
        adv = (torch.as_tensor(advantage, device=device) - scale_mean) / (scale_std + 1e-8)
        ret = torch.as_tensor(returns, device=device)
        logp, values, entropy = evaluate_decisions(model, decisions, stop)
        delta = logp - old
        ratio = delta.exp()
        policy = -torch.minimum(ratio * adv, ratio.clamp(.8, 1.2) * adv).sum()
        value = (values - ret).square().sum()
        h = entropy.sum()
        loss = policy + .5 * value - .01 * h
        metrics = torch.stack((loss.detach(), policy.detach(), value.detach(), h.detach(),
                               ((ratio - 1) - delta).detach().sum(), ((ratio - 1).abs() > .2).sum()))
        if not torch.isfinite(metrics).all():
            raise ValueError('Nonfinite PPO shard metrics')
        return loss, metrics.cpu().tolist()

    def _backward(self, rank, loss, count):
        (loss / count).backward()
        model = self.models[rank]
        if any(p.grad is not None for name, p in model.named_parameters()
               if name.removeprefix('base.').startswith(UNUSED)):
            raise ValueError('Hidden/auxiliary branch received a gradient')
        if self.devices[rank].type == 'cuda':
            torch.cuda.synchronize(self.devices[rank])

    def step(self, decisions, advantages, returns, stop, health, verify_memory=lambda: None):
        shards = game_shards(decisions, len(self.models))
        size = len(decisions)
        # The legacy normalization is over the complete original minibatch.
        with self.scope(0):
            adv = torch.as_tensor(advantages, device=self.devices[0])
            mean, std = float(adv.mean()), float(adv.std(unbiased=False))
            del adv
        arguments = [([decisions[i] for i in indices], advantages[indices], returns[indices], stop, mean, std)
                     for indices in shards]
        # The sampler/single-card audit installs a main-thread checkpoint hook.
        # The rank threads leave checkpoint ownership with the waiting caller.
        primary = self.models[0]
        hook = getattr(primary, '_checkpoint_safe_point', None)
        if hook is not None:
            primary._checkpoint_safe_point = None
        try:
            results = self._run(self._forward, arguments, health)
        finally:
            if hook is not None:
                primary._checkpoint_safe_point = hook
        # Only inspect/publish recovery state while model and optimizer are immutable.
        health()
        verify_memory()
        totals = [sum(values) / size for values in zip(*(row[1] for row in results))]
        loss, policy, value, entropy, kl, clipped = totals
        if kl > .02:
            return {'skipped_for_kl': True, 'approx_kl': kl, 'entropy': entropy,
                    'parallel_decisions_per_card': [len(shard) for shard in shards]}
        self._run(self._backward, [(row[0], size) for row in results], health)
        verify_memory()
        health()
        with self.scope(0), torch.no_grad():
            replicas = [list(model.parameters()) for model in self.models[:len(shards)]]
            for parameters in zip(*replicas):
                primary, *others = parameters
                for other in others:
                    if other.grad is None:
                        continue
                    gradient = other.grad.to(primary.device, copy=True)
                    if primary.grad is None:
                        primary.grad = gradient
                    else:
                        primary.grad.add_(gradient)
            norm = torch.nn.utils.clip_grad_norm_([p for p in replicas[0] if p.requires_grad],
                                                  .5, error_if_nonfinite=True)
            self.optimizer.step()
            if self.devices[0].type == 'cuda':
                torch.cuda.synchronize(self.devices[0])
        # Caller advances the original cursor before any further checkpoint.
        return {'loss': loss, 'policy_loss': policy, 'value_loss': value, 'entropy': entropy,
                'approx_kl': kl, 'clip_fraction': clipped, 'grad_norm': float(norm),
                'skipped_for_kl': False, 'parallel_decisions_per_card': [len(shard) for shard in shards]}
