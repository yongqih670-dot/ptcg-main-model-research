"""Explicit card/zone encoding and ordered public-event hand prediction."""
import torch
from torch import nn


class OrderedHandOutcomeModel(nn.Module):
    def __init__(self, card_vocabulary_size):
        super().__init__()
        self.card = nn.Embedding(card_vocabulary_size, 96, padding_idx=0)
        self.zone = nn.Embedding(16, 24)
        self.count = nn.Embedding(65, 16)
        self.event_kind = nn.Embedding(64, 32)
        self.area = nn.Embedding(32, 16)
        self.tokens = nn.Sequential(nn.Linear(96+24+8, 192), nn.LayerNorm(192), nn.SiLU(),
                                    nn.Linear(192, 192), nn.SiLU())
        self.state = nn.Sequential(nn.Linear(192*2+32, 384), nn.LayerNorm(384), nn.SiLU(),
                                   nn.Linear(384, 256), nn.SiLU())
        self.events = nn.GRU(96+32+16*2+4, 192, num_layers=2, batch_first=True)
        self.history_context = nn.Sequential(nn.Linear(256+192, 384), nn.LayerNorm(384), nn.SiLU(),
                                             nn.Linear(384, 256), nn.SiLU())
        self.hand = nn.Sequential(nn.Linear(96*2+16, 256), nn.SiLU(), nn.Linear(256, 256), nn.SiLU())
        self.likelihood = nn.Sequential(nn.Linear(256*3, 384), nn.SiLU(), nn.Linear(384, 128),
                                        nn.SiLU(), nn.Linear(128, 1))
        self.outcome = nn.Sequential(nn.Linear(256, 128), nn.SiLU(), nn.Linear(128, 3))

    def encode_state(self, cards, zones, scalars, mask, global_scalars):
        tokens=self.tokens(torch.cat((self.card(cards), self.zone(zones), scalars), -1))
        mean=(tokens*mask.unsqueeze(-1)).sum(1)/mask.sum(1,keepdim=True).clamp_min(1)
        maximum=tokens.masked_fill(~mask.unsqueeze(-1),torch.finfo(tokens.dtype).min).amax(1)
        maximum=torch.where(mask.any(1,keepdim=True),maximum,torch.zeros_like(maximum))
        return self.state(torch.cat((mean,maximum,global_scalars),-1))

    def encode_events(self, cards, kinds, origins, destinations, scalars, lengths):
        features=torch.cat((self.card(cards),self.event_kind(kinds),self.area(origins),
                            self.area(destinations),scalars),-1)
        packed=nn.utils.rnn.pack_padded_sequence(features,lengths.clamp_min(1).cpu(),
                                               batch_first=True,enforce_sorted=False)
        _,hidden=self.events(packed)
        return hidden[-1]*(lengths>0).unsqueeze(-1)

    def hand_scores(self, state, history, cards, mask, counts):
        embeddings=self.card(cards)
        mean=(embeddings*mask.unsqueeze(-1)).sum(-2)/mask.sum(-1,keepdim=True).clamp_min(1)
        maximum=embeddings.masked_fill(~mask.unsqueeze(-1),torch.finfo(embeddings.dtype).min).amax(-2)
        maximum=torch.where(mask.any(-1,keepdim=True),maximum,torch.zeros_like(maximum))
        hand=self.hand(torch.cat((mean,maximum,self.count(counts.clamp(0,64))),-1))
        context=self.history_context(torch.cat((state,history),-1)).unsqueeze(1).expand_as(hand)
        return self.likelihood(torch.cat((context,hand,context*hand),-1)).squeeze(-1)
