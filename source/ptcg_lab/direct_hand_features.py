"""One common current-hand count channel over frozen PF1 public features."""
from collections import Counter
import hashlib
from pathlib import Path
import random

import numpy as np
import torch

from .hand_belief import sample_proposal_hands
from .hs2_features import stacked
from .io import read_json, sha256
from .pf1_features import PredictionFeatures

MODES = ('off', 'prediction', 'truth')


def vocabulary(metadata):
    return tuple(sorted(set(card['cardId'] for card in metadata['cards'] if card['cardId'] > 0)))


def encode_hand(lookup, hand_size, counts=None, *, enabled):
    """Known current multiset or expected multiplicities, normalized by 60."""
    if not 0 <= hand_size <= 60 or (not enabled and counts is not None):
        raise ValueError('Illegal hand-channel availability')
    features = np.zeros(len(lookup)+4, dtype=np.float32)
    if counts is not None:
        for card, amount in counts.items():
            if not np.isfinite(amount) or amount < 0:
                raise ValueError('Hand multiplicity must be nonnegative and finite')
            features[lookup.get(card,len(lookup))] += amount/60
        if abs(float(features[:-3].sum())*60-hand_size)>1e-4:
            raise ValueError('Hand count vector does not account for the public hand size')
    features[-3:] = (hand_size/60, float(enabled), float(counts is not None))
    return features


class DirectHandFeatures(PredictionFeatures):
    """Same predictors, public state and legal candidates in all three modes."""
    def __init__(self, root, protocol):
        super().__init__(root,protocol,'S4',seed=2026112904)
        file = Path(root)/protocol['card_metadata']['path']
        if sha256(file)!=protocol['card_metadata']['sha256']:
            raise ValueError('Frozen card catalog changed')
        self.hand_cards = vocabulary(read_json(file))
        self.hand_lookup = {card:index for index,card in enumerate(self.hand_cards)}
        self.prediction_width = len(self.hand_cards)+4
        projection = Path(root)/protocol['fixed_projections']['path']
        if sha256(projection)!=protocol['fixed_projections']['sha256']:
            raise ValueError('Original frozen A projection changed')
        projections = torch.load(projection,map_location='cpu',weights_only=True)
        self.state_projection,self.action_projection=projections['state'],projections['candidate']
        self.mode = None
        self.hand_stats = Counter()
        self._prepared = None

    def begin_series(self, series_id, mode):
        if mode not in MODES or type(series_id) is not int:
            raise ValueError('Invalid whole-series information assignment')
        self.series_id,self.mode=series_id,mode
        self.hand_stats=Counter()
        self._prepared=None

    def prepare_actor(self, public, live_hand):
        cur=public['current']; actor=cur['yourIndex']
        if self.mode not in MODES or any(cur['players'][1-actor].get('hand') or ()):
            raise ValueError('Failed public actor boundary')
        self.hand_stats['actor_prompts']+=1
        stamp=(cur['round'],cur['turn'],cur['turnActionCount'],actor)
        size=cur['players'][1-actor]['handCount']
        if self.mode=='truth':
            if live_hand is None or len(live_hand)!=size or any(type(card) is not int or card<=0 for card in live_hand):
                raise ValueError('Truth mode did not receive a validated current hand')
            self.hand_stats['true_reads']+=1
            self.hand_stats['true_multiset_with_duplicates']+=len(set(live_hand))!=len(live_hand)
            counts=Counter(live_hand)
        else:
            if live_hand is not None:
                raise ValueError('A mode without truth received hidden cards')
            counts=None
        self._prepared=(stamp,size,counts)

    @torch.no_grad()
    def forecast(self, public, tracker):
        cur=public['current']; actor=cur['yourIndex']
        stamp=(cur['round'],cur['turn'],cur['turnActionCount'],actor)
        if self._prepared is None or self._prepared[0]!=stamp:
            raise ValueError('The hand input must be consumed at its validated current prompt')
        _,size,counts=self._prepared
        mode=self.mode
        if mode=='off':
            self.hand_stats['off_features']+=1
        elif mode=='truth':
            self.hand_stats['true_features']+=1
        else:
            self.hand_stats['prediction_features']+=1
            if not size:
                counts={}
            else:
                belief=tracker._pf1_belief
                proposal=belief.proposal(public,tracker._pf1_deck)
                if proposal is not None:
                    material=f'DH1:{self.seed}:{self.series_id}:{cur["round"]}:{tracker._pf1_seen}'
                    rng=random.Random(int.from_bytes(hashlib.sha256(material.encode()).digest()[:8],'big'))
                    hands=sample_proposal_hands(proposal,rng,32)
                    if hands:
                        state=self.predictor.model.encode_state(*stacked([self.predictor.encoder.state(public)]))
                        events=self.predictor.encoder.events(tracker._pf1_history.events,cur['turn'])
                        history=self.predictor.model.encode_events(*stacked([events]))
                        cards,mask,lengths=self.predictor.encoder.hands(hands)
                        logits=self.predictor.model.hand_scores(state,history,cards.unsqueeze(0),mask.unsqueeze(0),lengths.unsqueeze(0))[0]
                        weights=logits.softmax(-1).numpy().astype(np.float64)
                        weights/=weights.sum()
                        counts=Counter()
                        for hand,weight in zip(hands,weights,strict=True):
                            for card in hand:
                                counts[card]+=weight
            self.hand_stats['prediction_available']+=counts is not None
        return encode_hand(self.hand_lookup,size,counts,enabled=mode!='off')
