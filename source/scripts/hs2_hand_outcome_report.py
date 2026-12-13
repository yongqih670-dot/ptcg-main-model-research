"""Open the frozen main comparison once and preserve paired source statistics."""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

import numpy as np
import torch

from ptcg_lab.io import atomic_json, read_json, utcnow
from scripts.hs2_hand_outcome_fit import load_heads, predictions, read_cache
from scripts.hs4_register import ref, verify

ARM_NAMES=('frozen_HS2','off','truth')


def intervals(source_values,dates,seed,n=20000):
    rng=np.random.default_rng(seed)
    arr=np.asarray(source_values,dtype=np.float64)
    boot=np.zeros((n,arr.shape[1]))
    slots=defaultdict(list)
    for i,day in enumerate(dates):
        slots[day].append(i)
    for group in slots.values():
        ix=np.asarray(group)
        for i in range(0,n,1000):
            indices=rng.choice(ix,size=(min(1000,n-i),len(ix)),replace=True)
            boot[i:i+len(indices)]+=arr[indices].sum(axis=1)/len(arr)
    return [{'point':float(m),'95_interval':list(map(float, np.quantile(boot[:,i],[.025,.975])))}
            for i,m in enumerate(arr.mean(0))]


def metrics(score,y):
    gold=np.eye(3)[y]
    return (np.square(score-gold).sum(-1),-np.log(np.take_along_axis(score,y[None,:,None],-1)[:,:,0].clip(1e-12)),
            (score.argmax(-1)==y).astype(np.float64))


def run(parameters):
    started=time.monotonic()
    torch.set_num_threads(2)
    cfg=read_json(parameters)
    p=read_json(verify(cfg['protocol']))
    blind=read_json(verify(cfg['blind_binding']))
    endpoints=read_json(verify(blind['endpoint_ref']))
    inv=read_json(verify(p['inventory']))
    model,heads,vocab=load_heads(endpoints)
    data=read_cache(cfg['blind'])
    omitted=[]
    seen=set(inv['protected_public_trajectories'])
    allowed=Counter()
    wins_by_opponent=Counter()
    records=[]
    aggregate=[]
    effects=[]
    frame_labels=Counter()
    seed_briers=[]
    pool_metrics=defaultdict(list)
    calibration=np.zeros((3,10,3))
    for row,x,h in data:
        if time.time()>=cfg['deadline']-40:
            raise TimeoutError('The fixed prediction readout exceeded its wall time')
        trace=row.get('fingerprint')
        if row['status']!='scored_input' or trace in seen:
            omitted.append({'episode_id':row['episode_id'],'date':row['date'],
                            'reason':row.get('reason','cross_lane_complete_fingerprint_duplicate')})
            continue
        seen.add(trace)
        allowed[row['date']]+=1
        frames=row['frames']
        for name in {f['opponent'] for f in frames}:
            wins_by_opponent[name]+=1
        score,seed=predictions(model,heads,vocab,x,h)
        y=np.array([f['relative_wdl'] for f in frames])
        weights=np.array([f['weight'] for f in frames])
        frame_labels.update(y.tolist())
        brier,loss,accuracy=metrics(score,y)
        aggregate.append(np.array([brier@weights,loss@weights,accuracy@weights]))
        effects.append([row['date'],(brier[1]-brier[2])@weights,(loss[1]-loss[2])@weights,
                        (accuracy[2]-accuracy[1])@weights])
        per_seed=[]
        for prob_off,prob_truth in zip(seed[0],seed[1],strict=True):
            a,b=metrics(np.stack((prob_off,prob_truth)),y)[0]@weights
            per_seed.append((a,b,a-b))
        seed_briers.append(per_seed)
        for arm in range(3):
            win=score[arm,:,2]
            bin_ix=np.minimum(9,(win*10).astype(int))
            for i in range(len(frames)):
                calibration[arm,bin_ix[i]]+=weights[i]*np.array([1,win[i],y[i]==2])
        records.append({'episode_id':row['episode_id'],'date':row['date'],'fingerprint':trace,
                        'complete_games':row['games'],'frames':[{**f,
                           'WDL':{name:score[k,i].tolist() for k,name in enumerate(ARM_NAMES)}}
                           for i,f in enumerate(frames)]})
        for i,f in enumerate(frames):
            n=f['public_hand_count']
            keys=[('stage',f['stage']),('physical_seat',f['seat']),('first_player',f['is_first_player']),
                  ('hand_size','0–2' if n<=2 else '3–5' if n<=5 else '6+'),
                  ('unknown_vocab_cards',int(bool(f['unknown_vocabulary']))),('opponent',f['opponent'])]
            for key in keys:
                pool_metrics[key].append((row['episode_id'],f['weight'],brier[1,i]-brier[2,i],
                                          loss[1,i]-loss[2,i]))
    plans=len(data)
    if plans!=len(blind['assignments']) or len(records)<2:
        raise ValueError('The forecast opening did not cover the frozen roster')
    aggregate=np.mean(aggregate,axis=0)
    stats=intervals([value[1:] for value in effects],[x[0] for x in effects],p['prediction']['bootstrap']['seed'])
    lower,upper=stats[0]['95_interval']
    useful=p['prediction']['precision_rule']['absolute_useful_Brier']
    coverage=len(records)/plans
    comparison=('coverage_below_fixed_floor' if coverage<p['prediction']['precision_rule']['min_eligible_fraction']
                else 'useful_improvement' if lower>=useful
                else 'predefined_useful_improvement_ruled_out' if upper<useful
                else 'inconclusive_about_useful_magnitude')
    subgroups=[]
    for (family,key),rows in sorted(pool_metrics.items()):
        if family=='opponent' and wins_by_opponent[key]<20:
            continue
        total=sum(r[1] for r in rows)
        subgroups.append({'family':family,'value':key,'frame_count':len(rows),'source_BO3':len({r[0] for r in rows}),
                          'Brier_gain':float(sum(r[1]*r[2] for r in rows)/total),
                          'log_loss_gain':float(sum(r[1]*r[3] for r in rows)/total)})
    raw=parameters.parent/'PAIRED_WDL_FRAMES.json.gz'
    with gzip.open(raw,'xt',encoding='utf-8',compresslevel=3) as file:
        for row in records:
            file.write(json.dumps(row,separators=(',',':'),ensure_ascii=False)+'\n')
    result=parameters.parent/'PREDICTION_READOUT.json'
    ece=np.abs(calibration[:,:,1]-calibration[:,:,2]).sum(1)/len(records)
    atomic_json(result,{'at':utcnow(),'binding':cfg['blind_binding'],'endpoints':blind['endpoint_ref'],
        'primary_Brier_gain':stats[0],'secondary_log_loss_gain':stats[1],'accuracy_gain':stats[2],
        'relative_Brier_decrease':float(stats[0]['point']/aggregate[0,1]),'decision':comparison,'useful_Brier':useful,
        'metrics':{arm:{'Brier':float(aggregate[0,k]),'log_loss':float(aggregate[1,k]),
                        'accuracy':float(aggregate[2,k]),'win_ECE_10_bins':float(ece[k])}
                   for k,arm in enumerate(ARM_NAMES)},
        'calibration_binned_source_weights':calibration.tolist(),'per_seed_Brier_off_truth_gain':np.mean(seed_briers,axis=0).tolist(),
        'off_and_truth_share_exact_same_frames':True,'planned_source_BO3':plans,'complete_scored_BO3':len(records),
        'actual_BO3_by_day':dict(allowed),'frames':sum(frame_labels.values()),'label_counts_loss_draw_win':frame_labels,
        'omitted':omitted,'raw_paired_frames':ref(raw),'exploratory_subgroups':subgroups,
        'actual_cpu_seconds':time.monotonic()-started})
    atomic_json(parameters.parent/'RESULT.json',{'attempted':1,'prediction_report':ref(result)})
    print(ref(result),comparison,stats[:2],flush=True)


if __name__=='__main__':
    run(Path(sys.argv[1]).resolve())
