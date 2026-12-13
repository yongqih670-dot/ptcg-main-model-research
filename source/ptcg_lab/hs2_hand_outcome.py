"""Matched WDL heads over the frozen HS2 public state and optional hand counts."""
from copy import deepcopy

import torch
from torch import nn


class OutcomeHead(nn.Module):
    def __init__(self, original, vocabulary):
        super().__init__()
        self.public = deepcopy(original)
        self.hand = nn.Sequential(nn.Linear(vocabulary, 80, bias=False), nn.SiLU(), nn.Linear(80, 48, bias=False))
        self.fusion = nn.Sequential(nn.Linear(256+48, 128), nn.SiLU(), nn.Linear(128, 3))

    def forward(self, state, hand):
        return self.public(state)+self.fusion(torch.cat((state,self.hand(hand)),dim=-1))


def hand_counts(indices, vocabulary, enabled):
    """Keep multiplicity and the unknown-card bucket, with input carrying no serials."""
    out = torch.zeros((indices.shape[0], vocabulary), dtype=torch.float32, device=indices.device)
    if enabled:
        out.scatter_add_(1,indices,(indices!=0).to(out.dtype))
        out.log1p_()
    return out


@torch.inference_mode()
def ensemble(heads, state, hands, vocabulary, enabled):
    inputs = hand_counts(hands, vocabulary, enabled)
    return torch.stack([model(state, inputs).softmax(-1) for model in heads]).mean(0)


def fixture(base, vocab):
    torch.manual_seed(810324)
    head = OutcomeHead(base, vocab)
    features = torch.randn(1,256)
    h = torch.tensor([[2,2,3,0]],dtype=torch.long)
    swapped = torch.tensor([[2,3,3,0]],dtype=torch.long)
    off = head(features,hand_counts(h,vocab,False))
    off_swapped = head(features,hand_counts(swapped,vocab,False))
    on = head(features,hand_counts(h,vocab,True))
    on_swapped = head(features,hand_counts(swapped,vocab,True))
    if not torch.equal(off,off_swapped) or torch.equal(on,on_swapped):
        raise ValueError('No-hand invariance or true-hand distinction failed')
    on.sum().backward()
    if not all(p.grad is not None and torch.count_nonzero(p.grad)>0 for p in head.hand.parameters()):
        raise ValueError('The true-hand branch did not receive a nonzero gradient')
    repeated = hand_counts(torch.tensor([[2,2,1,0]]),vocab,True)[0]
    if not torch.isclose(repeated[2],torch.log(torch.tensor(3.))) or repeated[1]<=0 or repeated[0]!=0:
        raise ValueError('Repeated or unknown cards were not preserved')
    return {'mask_logits_bitwise_equal':True,'different_multisets_distinguished':True,
            'hand_gradients_nonzero':True,'duplicate_unknown_and_padding_checked':True,
            'trainable_parameters_each_arm':sum(p.numel() for p in head.parameters())}
