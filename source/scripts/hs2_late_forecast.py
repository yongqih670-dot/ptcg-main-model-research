"""Frozen-head WDL inference for the prospectively registered late-game strata."""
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
from scripts.hs2_hand_outcome_fit import read_cache
from scripts.hs2_hand_outcome_revealed_fit import load_heads, predictions
from scripts.hs4_register import ref, verify

STRATA=('late_11_plus','nonlate_1_to_10','early_1_to_4','middle_5_to_10',
        'unknown_0_to_2','unknown_3_to_5','unknown_6_plus','late_and_unknown_6_plus')


def group(turn,unknown):
    late=turn>=11
    return np.array((late,not late,turn<=4,5<=turn<=10,unknown<=2,3<=unknown<=5,
                     unknown>=6,late and unknown>=6))


def group_totals(frames, brier, loss):
    values=np.zeros((len(STRATA),6),dtype=np.float64)
    for f,b,l in zip(frames,brier,loss,strict=True):
        unknown=f['public_hand_count']-f['public_revealed_count']
        idx=group(f['turn'],unknown)
        values[idx,:]+=f['weight']*np.array((b[0],b[1],l[0],l[1],1.,0.))
        values[idx,5]+=1
    return values


def retrospective_vectors(path):
    rows=[]
    with gzip.open(path,'rt',encoding='utf-8') as stream:
        for line in stream:
            row=json.loads(line)
            frames=row['frames']
            labels=np.array([f['relative_wdl'] for f in frames])
            probs=np.array([[f['WDL'][tag] for tag in ('off','truth')] for f in frames])
            wdl=np.eye(3)[labels]
            brier=np.square(probs-wdl[:,None,:]).sum(-1)
            loss=-np.log(np.take_along_axis(probs,labels[:,None,None],2)[:,:,0].clip(1e-12))
            rows.append(group_totals(frames,brier,loss))
    return np.stack(rows)


def bootstrap(block,days,seed):
    rng=np.random.default_rng(seed)
    count=20000
    boot=np.zeros((count,)+block.shape[1:])
    strata=defaultdict(list)
    for i,key in enumerate(days):
        strata[key].append(i)
    for ix in strata.values():
        for i in range(0,count,500):
            selection=rng.choice(ix,size=(min(500,count-i),len(ix)),replace=True)
            boot[i:i+len(selection)]+=block[selection].sum(axis=1)
    return boot


def values(block,days,seed):
    b=bootstrap(block,days,seed)
    total=block.sum(axis=0)
    out={}
    draws={}
    for j,tag in enumerate(STRATA):
        t=total[j]
        samples=b[:,j,:]
        samples=samples[samples[:,4]>0.]
        if not len(samples) or t[4]<=0:
            continue
        primary=(samples[:,0]-samples[:,1])/samples[:,4]
        secondary=(samples[:,2]-samples[:,3])/samples[:,4]
        interval=lambda sample:list(map(float,np.quantile(sample,[.025,.975])))
        out[tag]={'physical_frames':int(t[5]),'complete_source_BO3':int((block[:,j,4]>0).sum()),
                  'fraction_of_whole_BO3_weight':float(t[4]/len(block)),
                  'off_Brier':float(t[0]/t[4]),'truth_Brier':float(t[1]/t[4]),
                  'paired_Brier_gain':float((t[0]-t[1])/t[4]),
                  'paired_Brier_95':interval(primary),'off_log_loss':float(t[2]/t[4]),'truth_log_loss':float(t[3]/t[4]),
                  'paired_log_loss_gain':float((t[2]-t[3])/t[4]),'paired_log_loss_95':interval(secondary)}
        draws[tag]=primary
    a,c=STRATA[:2]
    more=draws[a]-draws[c]
    return out,{'late_minus_nonlate_Brier_gain':out[a]['paired_Brier_gain']-out[c]['paired_Brier_gain'],
                '95_interval':list(map(float,np.quantile(more,[.025,.975])))}


def run(parameters):
    torch.set_num_threads(2)
    cfg=read_json(parameters)
    protocol=read_json(verify(cfg['protocol']))
    inventory=read_json(verify(protocol['inventory']))
    models=load_heads(read_json(verify(protocol['endpoints'])))
    data=read_cache(cfg['fore_input'])
    if len(data)!=len(protocol['forecast_schedule']):
        raise ValueError('The forecast source roster does not match the frozen size')
    seen=set(inventory['protected_public_trajectories'])
    omitted=[]
    counters=Counter()
    scores=[]
    weights=[]
    days=[]
    group_sources=defaultdict(list)
    out=parameters.parent/'LATE_WDL_FRAME_PROBABILITIES.json.gz'
    with gzip.open(out,'xt',encoding='utf-8',compresslevel=3) as f:
        for source,z,h in data:
            if time.time()>=cfg['deadline']-20:
                raise TimeoutError('The frozen forecast readout exceeded its deadline')
            key=source.get('fingerprint')
            if source['status']!='scored_input' or key in seen:
                omitted.append({'id':source['episode_id'],'reason':source.get('reason','previous_complete_source_overlap')})
                continue
            seen.add(key)
            frames=source['frames']
            y=np.array([row['relative_wdl'] for row in frames])
            p=predictions(*models,z,h)[0][1:].transpose(1,0,2)
            brier=np.square(p-np.eye(3)[y][:,None,:]).sum(-1)
            loss=-np.log(np.take_along_axis(p,y[:,None,None],2)[:,:,0].clip(1e-12))
            weights.append(group_totals(frames,brier,loss))
            days.append(source['date'])
            counters.update(y.tolist())
            packed=[]
            for i,frame in enumerate(frames):
                record={**frame,'off_WDL':p[i,0].tolist(),'truth_WDL':p[i,1].tolist()}
                packed.append(record)
                group_sources['seat',frame['seat']].append((source['episode_id'],frame,brier[i],loss[i]))
                group_sources['opponent',frame['opponent']].append((source['episode_id'],frame,brier[i],loss[i]))
            f.write(json.dumps({'id':source['episode_id'],'date':source['date'],'fingerprint':key,
                                'frames':packed},ensure_ascii=False,separators=(',',':'))+'\n')
    if len(days)<2:
        raise ValueError('No independent forecast cohort could be scored')
    strata,contrast=values(np.stack(weights),days,202612062315)
    subgroups=[]
    for (kind,key),rows in sorted(group_sources.items()):
        n=len({a[0] for a in rows})
        if kind=='opponent' and n<20:
            continue
        total=group_totals([r[1] for r in rows],[r[2] for r in rows],[r[3] for r in rows])
        subgroups.append({'kind':kind,'value':key,'complete_sources':n,
                          'late_Brier_gain':float((total[0,0]-total[0,1])/total[0,4]) if total[0,4] else None,
                          'nonlate_Brier_gain':float((total[1,0]-total[1,1])/total[1,4]) if total[1,4] else None})
    report=parameters.parent/'LATE_FORECAST_READOUT.json'
    atomic_json(report,{'at':utcnow(),'protocol':cfg['protocol'],'frozen_heads':protocol['endpoints'],
      'prespecified_strata':strata,'late_minus_nonlate':contrast,'admitted_factual_BO3':len(weights),
      'assigned_factual_BO3':len(data),'dates':dict(Counter(days)),'label_counts_loss_draw_win':counters,
      'unavailable':omitted,'raw_paired_forecasts':ref(out),'exploratory_seat_and_opponent':subgroups})
    atomic_json(parameters.parent/'RESULT.json',{'attempted':1,'forecast_report':ref(report)})


if __name__=='__main__':
    run(Path(sys.argv[1]).resolve())
