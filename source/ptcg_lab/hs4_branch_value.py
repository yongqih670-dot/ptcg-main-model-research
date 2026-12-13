"""Bounded residual values for paired high-pressure Judge search."""
from pathlib import Path

import torch
from torch import nn

from .hs3_hand_reset import JUDGE, branch_features, legal_hand_resets
from .io import sha256
from .learned_hand import WIDTH

SCHEMA = 'HS4_pressure_paired_branch_value_v1'


def pressure_judge(observation, legal=None):
    legal = legal_hand_resets(observation) if legal is None else legal
    current = observation['current']
    seat = current['yourIndex']
    own, other = (len(current['players'][idx]['prize']) for idx in (seat, 1-seat))
    return JUDGE in legal.values() and 1 <= other <= 2 and own > other


class BranchValue(nn.Module):
    def __init__(self):
        super().__init__()
        self.context = nn.Sequential(nn.Linear(2 * WIDTH + 9, 32), nn.LayerNorm(32), nn.SiLU())
        self.adjust = nn.Linear(32, 1)
        nn.init.zeros_(self.adjust.weight)
        nn.init.zeros_(self.adjust.bias)

    def forward(self, features):
        return .35 * self.adjust(self.context(features)).squeeze(-1).tanh()


def branch_input(observation, actions, grid, teacher):
    """Features come from simulated short leaves and the acting seat's observation."""
    legal = legal_hand_resets(observation)
    rows, mask = [], []
    for action, leaves, values in zip(actions, grid, teacher, strict=True):
        rows.append(torch.stack([
            torch.cat((branch_features(observation, action, legal, leaf), torch.tensor([value])))
            for leaf, value in zip(leaves, values, strict=True)]))
        mask.append([leaf['current']['result'] < 0 for leaf in leaves])
    return torch.stack(rows), torch.tensor(mask, dtype=torch.bool)


def load_branch_value(root, checkpoint, protocol):
    path = Path(root) / checkpoint['path']
    if sha256(path) != checkpoint['sha256']:
        raise ValueError('Frozen branch value checkpoint hash differs')
    saved = torch.load(path, weights_only=True, map_location='cpu')
    if saved['schema'] != SCHEMA or saved['protocol'] != protocol or not saved['steps']:
        raise ValueError('Frozen branch value checkpoint identity differs')
    model = BranchValue()
    model.load_state_dict(saved['model'], strict=True)
    return model.eval()


@torch.inference_mode()
def revised_values(model, features, mask, teacher):
    result = [list(row) for row in teacher]
    predictions = model(features[mask]).tolist()
    for (action, world), delta in zip(mask.nonzero().tolist(), predictions, strict=True):
        result[action][world] = max(0., min(1., teacher[action][world] + delta))
    return result
