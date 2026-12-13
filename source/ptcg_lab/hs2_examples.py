"""Matched streamed BO3 examples for small and larger prediction models."""
from collections import Counter,defaultdict
from itertools import zip_longest
import gzip,json,torch
from .hand_belief import HandBelief,target_supported
from .learned_hand import PublicHistory,public_features
from .hs2_features import PublicEncoder
from .io import sha256


class IndexedHandBelief(HandBelief):
    """Prune impossible priors using the same already-public seen counts."""
    def __init__(self,decks):
        super().__init__(decks);self._all=self.decks;self._at_least=defaultdict(set)
        for i,deck in enumerate(self._all):
            for card,count in deck.items():
                for n in range(1,count+1):self._at_least[(card,n)].add(i)
        self._signature=None;self._eligible=self._all

    def proposal(self,observation,own_deck):
        observed=Counter(self.seen.values());signature=tuple(sorted(observed.items()))
        if signature!=self._signature:
            indices=set(range(len(self._all)))
            for card,n in signature:indices.intersection_update(self._at_least.get((card,n),()))
            self._eligible=tuple(self._all[i] for i in sorted(indices));self._signature=signature
        original=self.decks;self.decks=self._eligible
        try:return super().proposal(observation,own_deck)
        finally:self.decks=original


def read_bo3(root,row,decks,encoder):
    for key in ('public','targets'):
        path=root/row[key]['path'];assert path.is_relative_to(root) and sha256(path)==row[key]['sha256']
    beliefs=[IndexedHandBelief(decks),IndexedHandBelief(decks)];histories=[PublicHistory(),PublicHistory()];frames=[];count=0
    with gzip.open(root/row['public']['path'],'rt',encoding='utf-8') as a,gzip.open(root/row['targets']['path'],'rt',encoding='utf-8') as b:
        for left,right in zip_longest(a,b):
            assert left is not None and right is not None;actor,target=json.loads(left),json.loads(right);assert actor['id']==target['id'];count+=1
            seat=actor['seat'];obs=actor['observation'];belief=beliefs[seat];history=histories[seat];belief.update(obs);history.update(obs)
            assert actor['train_eligible']==(obs['current']['turn']>0)
            if not actor['train_eligible']:continue
            proposal=belief.proposal(obs,actor['own_deck']);unknown=obs['current']['players'][1-seat]['handCount']-len(belief.hand)
            frames.append({'id':actor['id'],'small_state':public_features(obs),'small_history':public_features(obs,history.events),
                'large_state':encoder.state(obs),'large_history':encoder.events(history.events,obs['current']['turn']),
                'proposal':proposal,'unknown_count':unknown,'hand_target':target['opponent_hand'],
                'supported':target_supported(proposal,target['opponent_hand']),'value_target':target['game_outcome']})
    assert count==row['summary']['aligned_decisions'] and len(frames)==row['summary']['training_frames']
    return frames
