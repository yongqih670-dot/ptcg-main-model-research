"""Use common public opponent-hand knowledge at the audited one-step leaf."""
import gzip
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

import torch

from ptcg_lab.hs2_features import stacked
from ptcg_lab.hs2_hand_outcome import ensemble, hand_counts
from ptcg_lab.io import append_series, atomic_json, read_json, utcnow
from scripts import hs2_hand_outcome_sort as base
from scripts.hs2_hand_outcome_revealed_fit import load_heads
from scripts.hs4_register import ref, verify

load_components=base.components
public_known=()
archived_banks=None


class CurrentPublicHand:
    def __init__(self,prior):
        self.prior=prior

    def proposal(self,belief,origin,deck):
        global public_known
        public_known=tuple(sorted(belief.hand.values()))
        return self.prior.proposal(belief,origin,deck)


def components(calibration):
    runtime,engine,prior=load_components(calibration)
    return runtime,engine,CurrentPublicHand(prior)


@torch.inference_mode()
def utility(views,hands,models,tag):
    predictor,heads,vocabulary=models
    state=predictor.model.encode_state(*stacked([predictor.encoder.state(o) for o in views]))
    revealed,_,_=predictor.encoder.hands([public_known]*len(views))
    secret,_,_=predictor.encoder.hands(hands)
    features=torch.cat((state,hand_counts(revealed,vocabulary,True)),dim=-1)
    return (ensemble(heads[tag],features,secret,vocabulary,tag=='truth')@torch.tensor([0.,.5,1.])).tolist()


def reuse_terminal(engine,origin,token,actions,actor,task,binding,prefix,worlds,seeds,check):
    check()
    key=tuple(seeds)
    if key not in archived_banks:
        raise ValueError('A corrected terminal bank does not match the original independent RNG stream')
    return archived_banks.pop(key)


def frozen_leaf_roster(row):
    return [r['seed'] for r in row]


def rerank(path):
    global archived_banks
    cfg=read_json(path)
    p=read_json(verify(cfg['protocol']))
    plan=read_json(verify(cfg['sorting_binding']))
    for item in plan['runtime']:
        verify(item)
    panel=read_json(verify(p['official_sorting_panel']))
    runtime,engine,prior=components(read_json(verify(p['calibration'])))
    heads=load_heads(read_json(verify(plan['endpoints'])))
    output=path.parent/'JOURNAL.jsonl'
    finished=0
    def check():
        if time.time()>=cfg['deadline']-30:
            raise TimeoutError('The exact ranking bank reuse reached its deadline')
    for old in cfg['assignments']:
        check()
        source={k:old[k] for k in ('task','source','source_trace_sha256','result')}
        archived_banks={tuple(r['seed'] for r in bank):bank for item in old.get('conditions',{}).values()
                        for bank in item['terminal_banks']}
        with gzip.open(verify(source['source']),'rt',encoding='utf-8') as file:
            episode=json.load(file)
        if old['status']=='native_unavailable':
            # It had no qualifying model or terminal bank before adding the
            # shared input, which changes only logits after reconstruction.
            result={**source,'status':old['status'],'reason':old.get('reason')}
        else:
            result=base.score_root(source,episode,source,panel,runtime,engine,prior,heads,(4,4),check)
            for field in ('status','complete_public_trajectory','eligible_roots','step','actions',
                          'root_seat','root_turn','inclusion_probability'):
                if result.get(field)!=old.get(field):
                    raise ValueError(f'Re-ranking changes the frozen root field {field}')
            if set(result.get('conditions',{}))!=set(old.get('conditions',{})):
                raise ValueError('The independent ranking current-hand conditions changed')
            if frozen_leaf_roster(result.get('public_model_scores',[]))!=frozen_leaf_roster(old.get('public_model_scores',[])):
                raise ValueError('The blank model uses a different public-world RNG stream')
            for tag,item in result.get('conditions',{}).items():
                preceding=old['conditions'][tag]
                if (item['hand_sha256']!=preceding['hand_sha256']
                        or frozen_leaf_roster(item['model_scores'])!=frozen_leaf_roster(preceding['model_scores'])
                        or item['terminal_banks']!=preceding['terminal_banks']):
                    raise ValueError('Corrected re-ranking violates the frozen sample pairing')
        if archived_banks:
            raise ValueError('One or more archived condition-specific banks were not replayed')
        append_series(output,{**result,'original_independent_terminal_court_reused':True})
        finished+=1
        atomic_json(path.parent/'PROGRESS.json',{'completed':finished,'scheduled':len(cfg['assignments'])})
    atomic_json(path.parent/'RESULT.json',{'at':utcnow(),'attempted':finished,'journal':ref(output)})


if __name__=='__main__':
    base.components=components
    base.load_heads=load_heads
    base.utility=utility
    config=Path(sys.argv[1]).resolve()
    if read_json(config)['mode']=='sorting':
        base.finish_bank=reuse_terminal
        rerank(config)
    else:
        base.run(config)
