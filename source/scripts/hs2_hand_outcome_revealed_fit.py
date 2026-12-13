"""Fit and load the matched heads that share chronological public hand hints."""
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

import numpy as np
import torch

from ptcg_lab.hs2_hand_outcome import ensemble, hand_counts
from ptcg_lab.hs2_hand_outcome_revealed import RevealedOutcomeHead, fixture
from ptcg_lab.hs2_predictor import load
from scripts import hs2_hand_outcome_fit as base
from scripts.hs4_register import verify


@torch.inference_mode()
def predictions(original, models, vocabulary, states, hands):
    state=torch.from_numpy(states)
    cards=torch.from_numpy(hands.astype(np.int64))
    results=[original.model.outcome(state[:,:256].contiguous()).softmax(-1)]
    separate=[]
    for tag in ('off','truth'):
        needed=tag=='truth'
        results.append(ensemble(models[tag],state,cards,vocabulary,needed))
        inputs=hand_counts(cards,vocabulary,needed)
        separate.append(torch.stack([m(state,inputs).softmax(-1) for m in models[tag]]).numpy())
    return torch.stack(results).numpy(),separate


def load_heads(endpoints):
    model=load(verify(endpoints['parent']))
    vocab=len(model.encoder.card_ids)+2
    heads={name:[] for name in ('off','truth')}
    for row in endpoints['paired_seeds']:
        stored=torch.load(verify(row['endpoint']),map_location='cpu',weights_only=True)
        for tag,items in heads.items():
            head=RevealedOutcomeHead(model.model.outcome,vocab)
            head.load_state_dict(stored['heads'][tag],strict=True)
            items.append(head.eval().requires_grad_(False))
    return model,heads,vocab


original_binding=base.build_blind


def build_blind(p,inventory,endpoints,development):
    from ptcg_lab.io import read_json

    previous=read_json(verify(p['preliminary_blind_binding']))
    old={a['source']['episode_id'] for a in previous['assignments']}
    revised={**inventory,'pre_alignment_untouched_zip_member_pool':[
       r for r in inventory['pre_alignment_untouched_zip_member_pool'] if r['episode_id'] not in old]}
    result=original_binding(p,revised,endpoints,development)
    result['preliminary_sources_quarantined']=p['preliminary_blind_binding']
    return result


if __name__=='__main__':
    base.OutcomeHead=RevealedOutcomeHead
    base.fixture=fixture
    base.predictions=predictions
    base.build_blind=build_blind
    base.run(Path(sys.argv[1]).resolve())
