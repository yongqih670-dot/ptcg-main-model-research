"""Fit the C+ gate on frozen train BO3 and decide admission on untouched deck groups."""
from collections import defaultdict
import math
import os
import time

import numpy as np
import torch
from torch.nn import functional as F

from ptcg_lab.hs3_advantage_gate import AdvantageGate, advantage_head
from ptcg_lab.io import atomic_json, utcnow
from scripts.hs3_cplus_prepare import BASE, JOURNAL, PROTOCOL, read_paired_journal, ref


EPOCHS=24
BATCH=64


def durable_torch(path, value):
    tmp=path.with_name(path.name+'.partial')
    with tmp.open('wb') as f:
        torch.save(value,f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp,path)


def rows_by_split():
    split=defaultdict(list)
    bo3, decks = defaultdict(set), defaultdict(set)
    root_ids=set()
    for source in read_paired_journal():
        for row in source['labels']:
            identifier=(row['source_BO3'],row['step'])
            assert identifier not in root_ids and identifier[0]==source['source_BO3']
            root_ids.add(identifier)
            split[row['split']].append(row)
            bo3[row['split']].add(identifier[0]); decks[row['split']].add(row['deck_sha256'])
    assert len(set.union(*bo3.values()))==sum(map(len,bo3.values()))>=300
    assert len(set.union(*decks.values()))==sum(map(len,decks.values()))
    return split,bo3,decks


def terminal_reliable(row):
    if not row['eligible'] or sum(row['paired_terminal'])<4:
        return False
    return math.fsum(w for w,t in zip(row['world_weights'],row['paired_terminal']) if t)>=.4*math.fsum(row['world_weights'])


def admission_at_coverage(rows, scores, rng, trials):
    old=np.asarray([row['old_C_accept'] for row in rows],dtype=bool)
    truth=np.asarray([row['terminal_label'] for row in rows],dtype=float)
    pressure=np.asarray([row['high_pressure_Judge'] for row in rows],dtype=bool)
    count=int(old.sum())
    ordering=np.argsort(-np.asarray(scores),kind='stable')
    new=np.zeros(len(rows),dtype=bool); new[ordering[:count]]=True
    harm=pressure & (truth<=0)
    stats={'records':len(rows),'admitted_each':count,'pressure_Judge_rows':int(pressure.sum()),
           'harmful_pressure_Judge_rows':int(harm.sum()),'old_pressure_false_admits':int((old&harm).sum()),
           'new_pressure_false_admits':int((new&harm).sum())}
    grouped=defaultdict(lambda: np.zeros(4))
    for i,r in enumerate(rows):
        grouped[r['source_BO3']]+=np.asarray([truth[i]*new[i],int(new[i]),truth[i]*old[i],int(old[i])])
    groups=np.stack(list(grouped.values())) if grouped else np.empty((0,4))
    stats['BO3_groups']=len(groups)
    if count==0 or len(groups)<2:
        return {**stats,'point':None,'CI95':None,'passed':False}
    values=groups[rng.integers(0,len(groups),size=(trials,len(groups)))].sum(1)
    values=values[(values[:,1]>0)&(values[:,3]>0)]
    interval=(np.quantile(values[:,0]/values[:,1]-values[:,2]/values[:,3],[.025,.975]).tolist()
              if len(values)>.95*trials else [None,None])
    point=float(truth[new].mean()-truth[old].mean())
    supports=len(rows)>=60 and len(groups)>=30 and count>=10 and int(harm.sum())>=8
    passed=(supports and interval[0] is not None and interval[0]>0 and stats['new_pressure_false_admits']<stats['old_pressure_false_admits'])
    return {**stats,'point':point,'CI95':interval,'bootstrap_replicates':trials,'enough_heldout_stratum_support':supports,'passed':passed}


def fit_and_test(protocol, run):
    start=time.monotonic()
    data,bo3,decks=rows_by_split()
    assert {k:len(v) for k,v in data.items()}==protocol['split_targets']
    torch.manual_seed(protocol['training_seed']); rng=torch.Generator().manual_seed(protocol['training_seed'])
    torch.set_num_threads(1)
    x=torch.tensor([r['x'] for r in data['train']],dtype=torch.float32)
    y=torch.tensor([r['label'] for r in data['train']],dtype=torch.float32)
    w=torch.tensor([r['confidence_weight'] for r in data['train']],dtype=torch.float32)
    center=x.mean(0);scale=x.std(0,unbiased=False).clamp_min(.05);z=(x-center)/scale
    assert torch.isfinite(z).all() and torch.isfinite(y).all()
    model=advantage_head(x.shape[1]); optimizer=torch.optim.AdamW(model.parameters(),lr=.002)
    identity={'protocol':ref(PROTOCOL),'corpus':ref(JOURNAL),'ordered_epochs':EPOCHS,'batch_size':BATCH}
    points=BASE/'fit-checkpoints'; points.mkdir(exist_ok=True)
    prior=sorted(points.glob('epoch-*.pt'))
    first=0; steps=0
    if prior:
        saved=torch.load(prior[-1],weights_only=True,map_location='cpu')
        assert saved['identity']==identity and torch.equal(center,saved['center']) and torch.equal(scale,saved['scale'])
        model.load_state_dict(saved['model']); optimizer.load_state_dict(saved['optimizer'])
        rng.set_state(saved['batch_rng']); torch.set_rng_state(saved['torch_rng'])
        first=saved['epoch'];steps=saved['steps']
    for epoch in range(first+1,EPOCHS+1):
        for ix in torch.randperm(len(x),generator=rng).split(BATCH):
            optimizer.zero_grad(set_to_none=True)
            per_row=F.smooth_l1_loss(model(z[ix]).flatten(),y[ix],reduction='none',beta=.15)
            loss=(per_row*w[ix]).sum()/w[ix].sum()
            loss.backward(); optimizer.step(); steps+=1
        durable_torch(points/f'epoch-{epoch:03}.pt',{'identity':identity,'center':center,'scale':scale,
            'model':model.state_dict(),'optimizer':optimizer.state_dict(),'batch_rng':rng.get_state(),
            'torch_rng':torch.get_rng_state(),'epoch':epoch,'steps':steps})
        atomic_json(run/'fit-progress.json',{'at':utcnow(),'epoch':epoch,'epochs':EPOCHS,
            'optimizer_steps':steps,'train_examples':len(x),'last_batch_training_loss':float(loss.detach())})
    artifact={'schema':'HS3_CPLUS_paired_advantage_v1','model':model.state_dict(),'width':x.shape[1],
              'center':center,'scale':scale,'threshold':1.0,'protocol':identity['protocol'],'corpus':identity['corpus']}
    gate=AdvantageGate(artifact)
    calibration=[r for r in data['calibration'] if r['eligible']]
    sorted_scores=sorted((gate.score(r['x']) for r in calibration),reverse=True)
    k=sum(r['old_C_accept'] for r in calibration)
    if k:
        lo=sorted_scores[k] if k<len(sorted_scores) else -1.
        artifact['threshold']=float((sorted_scores[k-1]+lo)/2)
    frozen=BASE/'FROZEN_ADVANTAGE_GATE.pt'
    if frozen.exists():
        prev=torch.load(frozen,weights_only=True,map_location='cpu')
        assert prev['protocol']==artifact['protocol'] and prev['corpus']==artifact['corpus']
        assert prev['threshold']==artifact['threshold'] and all(torch.equal(v,prev['model'][k]) for k,v in artifact['model'].items())
    else:
        durable_torch(frozen,artifact)
    atomic_json(BASE/'CALIBRATION_FROZEN.json',{'at':utcnow(),'gate':ref(frozen),'eligible_roots':len(calibration),
         'old_C_admissions':k,'frozen_threshold':artifact['threshold'],'heldout_used_for_calibration':False})
    heldout=[r for r in data['test'] if terminal_reliable(r)]
    scores=[gate.score(r['x']) for r in heldout]
    stats=admission_at_coverage(heldout,scores,np.random.default_rng(protocol['bootstrap_seed']),protocol['bootstrap_replicates'])
    actual=[r for r,score in zip(heldout,scores) if score>artifact['threshold']]
    report={'at':utcnow(),'passed':bool(stats['passed'] and k>0),'status':'offline_holdout_complete',
           'gate':ref(frozen),'corpus':identity['corpus'],'constant_feature_contract':'short grid only at deployment',
           'deck_group_counts':{k:len(v) for k,v in decks.items()},'source_BO3_counts':{k:len(v) for k,v in bo3.items()},
           'roots_per_split':{k:len(v) for k,v in data.items()},'optimizer_steps':steps,'epochs':EPOCHS,
           'test_eligible_before_terminal_filter':sum(r['eligible'] for r in data['test']),
           'test_terminal_reliability_filter':'at least half the common worlds paired-terminal and >=40% posterior mass',
           'heldout_equal_coverage':stats,'heldout_frozen_threshold':{'admitted':len(actual),
                'mean_simulated_advantage':sum(r['terminal_label'] for r in actual)/len(actual) if actual else None},
           'labels_are_simulation_not_actual_BO3':True,'training_and_holdout_CPU_seconds':time.monotonic()-start}
    path=BASE/'OFFLINE_GATE_REPORT.json'
    assert not path.exists()
    atomic_json(path,report)
    print(report,flush=True)
    return report
