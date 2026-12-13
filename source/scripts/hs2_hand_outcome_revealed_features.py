"""Attach only chronological actor-public revealed identities to the shared cache."""
from collections import Counter
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

import torch

from ptcg_lab.hand_belief import HandBelief
from ptcg_lab.hs2_hand_outcome import hand_counts
from scripts import hs2_hand_outcome_features as base

original=base.features


def revealed_at(episode, wanted):
    # Updating the public log tracker requires no submitted opposing deck, prior
    # candidate support, hidden fields or final result. Its deck table is unused.
    trackers=[HandBelief([[1]*60]),HandBelief([[1]*60])]
    known={}
    for i,frame in enumerate(episode['steps'][:max(s for s,_ in wanted)+1]):
        for seat,node in enumerate(frame):
            if node['status']!='ACTIVE':
                continue
            observation=node.get('observation')
            if not observation or not observation.get('select'):
                continue
            trackers[seat].update(observation)
            if (i,seat) in wanted:
                known[i,seat]=sorted(trackers[seat].hand.values())
    if set(known)!=wanted:
        raise ValueError('Public revealed hand requested at an unaligned actor frame')
    return known


def features(predictor, frames, episode):
    x,h,records=original(predictor,frames,episode)
    wanted={(a['step'],a['seat']) for a,_,_,_,_ in frames}
    known=revealed_at(episode,wanted)
    known_hands=[known[a['step'],a['seat']] for a,_,_,_,_ in frames]
    encoded,_,_=predictor.encoder.hands(known_hands)
    vectors=hand_counts(encoded,len(predictor.encoder.card_ids)+2,True)
    for frame, public, packed in zip(frames,known_hands,records,strict=True):
        actor,target,_,_,_=frame
        packed.update(public_revealed_count=len(public),public_revealed_mismatch=bool(Counter(public)-Counter(target['opponent_hand'])),
                      is_first_player=actor['seat']==actor['observation']['current']['firstPlayer'])
    return torch.cat((torch.from_numpy(x),vectors),-1).numpy(),h,records


if __name__=='__main__':
    base.features=features
    base.run(Path(sys.argv[1]).resolve())
