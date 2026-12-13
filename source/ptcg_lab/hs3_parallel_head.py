"""Branch-value head using the PF1 shared-rank executor and primary Adam."""
from collections import defaultdict
from random import Random

import torch
from torch import nn
from torch.nn import functional as F

from .parallel_ppo import ParallelPPO


def branch_head(width):
    return nn.Sequential(nn.Linear(width, 96), nn.LayerNorm(96), nn.GELU(), nn.Linear(96, 1))


def groups_by_bo3(rows):
    groups = defaultdict(list)
    ids = set()
    for row in rows:
        if row['id'] in ids:
            raise ValueError(f"Duplicate branch {row['id']}")
        ids.add(row['id'])
        groups[row['source_BO3']].append(row)
    return groups


def global_batches(rows, *, target, epoch, seed, ranks):
    """Freeze the global order independently of rank assignment or restarts."""
    groups = groups_by_bo3(rows)
    if len(groups) < ranks or target < ranks:
        raise ValueError('Insufficient independent BO3 for this topology')
    keys = sorted(groups)
    Random(seed + epoch).shuffle(keys)
    batches = []
    batch = []
    games = 0
    for key in keys:
        batch.extend(groups[key])
        games += 1
        if len(batch) >= target and games >= ranks:
            batches.append(batch)
            batch, games = [], 0
    if batch:
        if batches and games < ranks:
            batches[-1].extend(batch)
        else:
            batches.append(batch)
    return batches


def shard_complete_bo3(rows, ranks):
    groups = groups_by_bo3(rows)
    if len(groups) < ranks:
        raise ValueError('Every bound device must receive a complete BO3')
    shards = [[] for _ in range(ranks)]
    for key, group in sorted(groups.items(), key=lambda item: (-len(item[1]), item[0])):
        rank = min(range(ranks), key=lambda i: len(shards[i]))
        shards[rank].extend(group)
    return shards


class ParallelBranchHead(ParallelPPO):
    """Disjoint BO3 shards, global normalization, one update on device zero."""

    def _branch_gradient(self, rank, rows, global_count):
        self._refresh(rank)
        model = self.models[rank]
        model.zero_grad(set_to_none=True)
        device = self.devices[rank]
        features = torch.stack([row['x'] for row in rows]).to(device)
        targets = torch.tensor([row['y'] for row in rows], dtype=torch.float32, device=device)
        values = model(features).squeeze(-1)
        loss = F.binary_cross_entropy_with_logits(values, targets, reduction='sum')/global_count
        if not torch.isfinite(loss):
            raise ValueError('Nonfinite branch loss')
        loss.backward()
        if device.type == 'cuda':
            torch.cuda.synchronize(device)
        return float(loss.detach().cpu())

    def branch_step(self, rows, health, verify_memory=lambda: None):
        shards = shard_complete_bo3(rows, len(self.models))
        losses = self._run(self._branch_gradient, [(group, len(rows)) for group in shards], health)
        verify_memory()
        health()
        with self.scope(0), torch.no_grad():
            replicas = [list(model.parameters()) for model in self.models]
            for primary, *others in zip(*replicas):
                for other in others:
                    primary.grad.add_(other.grad.to(primary.device))
            norm = torch.nn.utils.clip_grad_norm_(replicas[0], 1., error_if_nonfinite=True)
            self.optimizer.step()
            if self.devices[0].type == 'cuda':
                torch.cuda.synchronize(self.devices[0])
        return {'loss':sum(losses), 'grad_norm':float(norm), 'global_rows':len(rows),
                'rows_per_device':[len(group) for group in shards],
                'complete_BO3_per_device':[len(groups_by_bo3(group)) for group in shards]}
