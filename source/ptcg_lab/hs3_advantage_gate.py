"""Compact public-state features for a paired-action advantage gate."""
import math

import torch
from torch import nn

from .hs3_hand_reset import JUDGE, UNFAIR_STAMP


def features(public, actions, legal, original, proposed, grid, teacher, head, posterior):
    current = public['current']
    seat = current['yourIndex']
    own, other = current['players'][seat], current['players'][1-seat]
    weights = [w / sum(posterior) for w in posterior]
    a, b = actions.index(tuple(original)), actions.index(tuple(proposed))
    board = []
    for player in (own, other):
        active = next((p for p in player['active'] if p is not None), {})
        board.extend((len(player['prize'])/6, player['handCount']/12, len(player['bench'])/5,
                      active.get('hp', 0)/400, len(active.get('energies', []))/6))
    action_flags = []
    for action in (original, proposed):
        index = action[0]
        kind = public['select']['option'][index]['type']
        action_flags.extend(float(legal.get(index) == card) for card in (JUDGE, UNFAIR_STAMP))
        action_flags.extend(float(kind in keys) for keys in ((7,'Play'), (8,'Attach'), (9,'Evolve'),
                                                          (10,'Ability'), (12,'Retreat'), (13,'Attack'), (14,'End')))
    differences = [r-l for l,r in zip(teacher[a],teacher[b])]
    head_delta = [r-l for l,r in zip(head[a],head[b])]
    mean = math.fsum(w*d for w,d in zip(weights,differences))
    leaf_features = [mean, math.sqrt(math.fsum(w*(d-mean)**2 for w,d in zip(weights,differences))),
                     math.fsum(w*(d>0) for w,d in zip(weights,differences)),
                     math.fsum(w*d for w,d in zip(weights,head_delta)),
                     math.fsum(w*v for w,v in zip(weights,teacher[a])),
                     math.fsum(w*v for w,v in zip(weights,teacher[b])),
                     1 / (len(weights) * math.fsum(w*w for w in weights))]
    for branch in (a,b):
        leaf_features.extend(math.fsum(w*(len(current['players'][p]['prize']) -
            len(leaf['current']['players'][p]['prize']))/6 for w,leaf in zip(weights, grid[branch]))
                             for p in (seat, 1-seat))
        leaf_features.append(math.fsum(w*(leaf['current']['result']>=0) for w,leaf in zip(weights,grid[branch])))
    return [current['turn']/20, current['turnActionCount']/30, *board, *action_flags, *leaf_features]


def advantage_head(width):
    return nn.Sequential(nn.Linear(width,48), nn.LayerNorm(48), nn.GELU(), nn.Linear(48,1), nn.Tanh())


class AdvantageGate:
    def __init__(self, artifact):
        if artifact['schema']!='HS3_CPLUS_paired_advantage_v1':
            raise ValueError('Unexpected advantage gate format')
        self.model = advantage_head(artifact['width']).eval()
        self.model.load_state_dict(artifact['model'],strict=True)
        self.center = artifact['center']
        self.scale = artifact['scale']
        self.threshold = artifact['threshold']

    @torch.inference_mode()
    def score(self, values):
        x=torch.tensor(values,dtype=self.center.dtype)
        return float(self.model((x-self.center)/self.scale).item())
