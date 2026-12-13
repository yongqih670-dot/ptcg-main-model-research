"""Fit paired WDL heads and freeze the one-time official remainder holdout."""
from collections import Counter, defaultdict
from copy import deepcopy
import gzip
import json
import math
import os
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

import numpy as np
import torch
import torch.nn.functional as F

from ptcg_lab.hs2_hand_outcome import OutcomeHead, ensemble, fixture, hand_counts
from ptcg_lab.hs2_predictor import load
from ptcg_lab.io import append_series, atomic_json, read_json, utcnow
from scripts.hs2_hand_outcome_data import order
from scripts.hs4_register import ref, verify


def read_cache(reference):
    receipt=read_json(verify(reference))
    sources=[]
    for item in receipt['lanes']:
        lane=read_json(verify(item))
        with gzip.open(verify(lane['source_rows']),'rt',encoding='utf-8') as stream:
            rows=json.load(stream)
        if lane['cache']:
            with np.load(verify(lane['cache'])) as array:
                states=array['state']
                hands=array['hands']
        for row in rows:
            if row['status']=='scored_input':
                start=row['frame_offset']
                stop=start+row['frame_count']
                sources.append((row,states[start:stop],hands[start:stop]))
            else:
                sources.append((row,None,None))
    if len(sources)!=receipt['assigned']:
        raise ValueError('The common cache does not include the complete roster')
    return sorted(sources,key=lambda x:x[0]['scheduled_order'])


def batch(sources):
    x=torch.from_numpy(np.concatenate([item[1] for item in sources]))
    h=torch.from_numpy(np.concatenate([item[2] for item in sources]).astype(np.int64))
    frames=[frame for row,_,_ in sources for frame in row['frames']]
    y=torch.tensor([f['relative_wdl'] for f in frames])
    w=torch.tensor([f['weight'] for f in frames])
    return x,h,y,w


def write_checkpoint(path,obj):
    pending=path.with_suffix('.partial')
    with pending.open('xb') as stream:
        torch.save(obj,stream)
        stream.flush()
        os.fsync(stream.fileno())
    pending.replace(path)
    return ref(path)


def load_heads(endpoint):
    model=load(verify(endpoint['parent']))
    vocab=len(model.encoder.card_ids)+2
    heads={name:[] for name in ('off','truth')}
    for row in endpoint['paired_seeds']:
        saved=torch.load(verify(row['endpoint']),map_location='cpu',weights_only=True)
        for tag,value in heads.items():
            head=OutcomeHead(model.model.outcome,vocab)
            head.load_state_dict(saved['heads'][tag],strict=True)
            value.append(head.eval().requires_grad_(False))
    return model,heads,vocab


@torch.inference_mode()
def predictions(base, models, vocabulary, states, hands):
    z=torch.from_numpy(states)
    h=torch.from_numpy(hands.astype(np.int64))
    results=[base.model.outcome(z).softmax(-1),
             ensemble(models['off'],z,h,vocabulary,False),ensemble(models['truth'],z,h,vocabulary,True)]
    seed_values=[torch.stack([m(z,hand_counts(h,vocabulary,tag=='truth')).softmax(-1)
                               for m in models[tag]]) for tag in ('off','truth')]
    return torch.stack(results).numpy(), [v.numpy() for v in seed_values]


def source_brier(predictions_array, frames):
    labels=np.array([r['relative_wdl'] for r in frames])
    weights=np.array([r['weight'] for r in frames])
    brier=np.square(predictions_array-np.eye(3)[labels]).sum(-1)
    return brier@weights


def build_blind(proposal,inventory,endpoints,development):
    settings=proposal['prediction']['precision_rule']
    floor=settings['min_qualified_target']
    cap=settings['max_qualified_target']
    values=np.array([r['brier'][1]-r['brier'][2] for r in development])
    sd=float(values.std(ddof=1))
    needed=math.ceil((1.96*sd/settings['target_95_halfwidth'])**2)
    fixed=min(cap,max(floor,needed))
    per_day=math.ceil(fixed/3)
    attempts_per_day=math.ceil(per_day*(1+settings['pre_fixed_attempt_reserve_pct']/100))
    cohorts=defaultdict(list)
    for row in inventory['pre_alignment_untouched_zip_member_pool']:
        if row['date'] in ('2026-11-13','2026-11-14','2026-11-15'):
            cohorts[row['date']].append(row)
    assignments=[]
    for day,pool in sorted(cohorts.items()):
        if len(pool)<attempts_per_day:
            raise ValueError('Insufficient untouched archive members for frozen schedule')
        picks=sorted(pool,key=lambda x:order('official-blind',day,x['episode_id']))[:attempts_per_day]
        assignments.extend({'part':'blind','source':r,'order':len(assignments)} for r in picks)
    return {'at':utcnow(),'endpoint_ref':endpoints,'attempts_per_day':attempts_per_day,'minimum_target':per_day*3,
           'paired_dev_sd':sd,'uncapped_needed_for_halfwidth':needed,'target_halfwidth':settings['target_95_halfwidth'],
           'development_source_count':len(development),'assignments':assignments,
           'unblinded_sources':0,'stopping':'Fixed attempts, including technical rejections. No replacement using observed labels.'}


def run(path):
    cfg=read_json(path)
    p=read_json(verify(cfg['protocol']))
    inventory=read_json(verify(p['inventory']))
    model=p['prediction']
    parent=inventory['historical_selected_large']
    predictor=load(verify(parent))
    torch.set_num_threads(4)
    vocab=len(predictor.encoder.card_ids)+2
    check=fixture(predictor.model.outcome,vocab)
    data=read_cache(cfg['features'])
    if len({r['fingerprint'] for r,_,_ in data})!=len(data):
        raise ValueError('Train and development complete-source fingerprints overlap')
    training=[p for p in data if p[0]['partition']=='train']
    dev=[p for p in data if p[0]['partition']=='validation']
    if len(training)<model['floor_training_series'] or len(dev)<model['floor_development_series']:
        raise ValueError('Available matched source volumes below the preregistration floors')
    out=path.parent
    seeds=[]
    heads={'off':[],'truth':[]}
    train_frames=sum(r['frame_count'] for r,_,_ in training)
    started=time.monotonic()
    for seed in model['seeds']:
        torch.manual_seed(seed)
        initial=OutcomeHead(predictor.model.outcome,vocab)
        pair={tag:deepcopy(initial) for tag in heads}
        optimizers={tag:torch.optim.AdamW(m.parameters(),lr=model['adamw_lr'],weight_decay=model['weight_decay'])
                    for tag,m in pair.items()}
        all_steps=0
        for epoch in range(model['epochs']):
            rng=np.random.default_rng(seed+epoch)
            positions=rng.permutation(len(training))
            order_hash=order(seed,epoch,*positions)
            for start in range(0,len(positions),model['complete_BO3_per_batch']):
                if time.time()>=cfg['deadline']-45:
                    raise TimeoutError('Matched WDL training approached its hard deadline')
                ids=positions[start:start+model['complete_BO3_per_batch']]
                x,h,y,w=batch([training[i] for i in ids])
                for tag, predictor_head in pair.items():
                    opt=optimizers[tag]
                    opt.zero_grad(set_to_none=True)
                    logits=predictor_head(x,hand_counts(h,vocab,tag=='truth'))
                    loss=(w*F.cross_entropy(logits,y,reduction='none')).sum()/len(ids)
                    if not torch.isfinite(loss):
                        raise FloatingPointError('Nonfinite matched WDL loss')
                    loss.backward()
                    opt.step()
                all_steps+=1
            endpoint=write_checkpoint(out/f'PAIRED_{seed}_{epoch+1}.pt',
                {'schema':'HS2-current-hand-paired-v1','epoch':epoch+1,'seed':seed,'source_order_sha':order_hash,
                 'parent':parent,'matched_cache':cfg['features'],'updates_each_arm':all_steps,
                 'heads':{tag:x.state_dict() for tag,x in pair.items()},
                 'optimizers':{tag:o.state_dict() for tag,o in optimizers.items()},'torch_rng':torch.get_rng_state()})
            append_series(out/'UPDATES.jsonl',{'seed':seed,'epoch':epoch+1,'updates_each_arm':all_steps,
                                             'fixed_unique_B03':len(training),'frames_this_epoch_per_arm':train_frames,
                                             'within_epoch_order':order_hash,'resume_checkpoint':endpoint})
            print('paired epoch',seed,epoch+1,all_steps,flush=True)
        seeds.append({'seed':seed,'endpoint':endpoint,'updates_per_arm':all_steps})
        for tag,h in pair.items():
            heads[tag].append(h.eval().requires_grad_(False))
    endpoint=out/'MATCHED_ENDPOINTS.json'
    atomic_json(endpoint,{'at':utcnow(),'parent':parent,'protocol':cfg['protocol'],'base_frozen':True,
                        'paired_seeds':seeds,'feature_cache':cfg['features'],'training_BO3_each_arm':len(training),
                        'training_frames_each_arm':train_frames,'cpu_fit_seconds':time.monotonic()-started,
                        'capability_fixture':check})
    estimates=[]
    for row,x,h in dev:
        probabilities,_=predictions(predictor,heads,vocab,x,h)
        estimates.append({'source':row['episode_id'],'brier':source_brier(probabilities,row['frames']).tolist()})
    dev_file=out/'DEVELOPMENT_BRIER.json'
    atomic_json(dev_file,estimates)
    blind=out/'BLIND_BINDING.json'
    binding=build_blind(p,inventory,ref(endpoint),estimates)
    binding.update(development=ref(dev_file),protocol=cfg['protocol'],metrics_runtime=cfg['metrics_runtime'])
    atomic_json(blind,binding)
    atomic_json(out/'RESULT.json',{'attempted':1,'endpoints':ref(endpoint),'development':ref(dev_file),
                                 'blind_binding':ref(blind),'blind_source_attempts':len(binding['assignments'])})


if __name__=='__main__':
    run(Path(sys.argv[1]).resolve())
