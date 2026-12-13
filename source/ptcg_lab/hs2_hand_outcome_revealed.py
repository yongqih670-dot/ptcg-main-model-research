"""Matched heads with a common public opponent-hand feature path."""
import torch
from torch import nn

from .hs2_hand_outcome import OutcomeHead, hand_counts


class RevealedOutcomeHead(OutcomeHead):
    def __init__(self, base, vocabulary):
        super().__init__(base,vocabulary)
        self.revealed=nn.Linear(vocabulary,48,bias=False)

    def forward(self, public, secret):
        state=public[:,:256]
        known=public[:,256:].contiguous()
        return self.public(state)+self.fusion(torch.cat((state,self.revealed(known)+self.hand(secret)),dim=-1))


def fixture(base,vocab):
    torch.manual_seed(810324)
    model=RevealedOutcomeHead(base,vocab)
    trunk=torch.randn(1,256)
    reveal=torch.tensor([[2,0]],dtype=torch.long)
    alt_reveal=torch.tensor([[3,0]],dtype=torch.long)
    obs=lambda cards:torch.cat((trunk, hand_counts(cards,vocab,True)),dim=-1)
    secret=torch.tensor([[2,2,3,0]],dtype=torch.long)
    alt_secret=torch.tensor([[2,3,3,0]],dtype=torch.long)
    off=model(obs(reveal),hand_counts(secret,vocab,False))
    off_swap=model(obs(reveal),hand_counts(alt_secret,vocab,False))
    on=model(obs(reveal),hand_counts(secret,vocab,True))
    on_swap=model(obs(reveal),hand_counts(alt_secret,vocab,True))
    other_known=model(obs(alt_reveal),hand_counts(secret,vocab,False))
    if not torch.equal(off,off_swap) or torch.equal(on,on_swap) or torch.equal(off,other_known):
        raise ValueError('The common public path or private masking invariant failed')
    on.sum().backward()
    if any(p.grad is None or not torch.count_nonzero(p.grad) for p in model.parameters()):
        raise ValueError('Expected gradients in the common and true-hand branches')
    return {'masked_private_substitution_bitwise_invariant':True,'common_revealed_channel_changes_prediction':True,
            'true_multiset_changes_prediction':True,'both_hand_feature_paths_receive_gradients':True,
            'trainable_parameters_each_arm':sum(p.numel() for p in model.parameters())}
