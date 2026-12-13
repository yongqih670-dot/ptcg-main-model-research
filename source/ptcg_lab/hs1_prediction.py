"""BO3-streamed HS1 prediction; targets never construct the public proposal."""
from collections import Counter
from itertools import zip_longest
from pathlib import Path
import gzip,hashlib,json,math,random,zlib
import numpy as np
import torch
import torch.nn.functional as F
from .hand_belief import HandBelief,sample_proposal_hands,target_supported
from .learned_hand import PublicHistory,public_features,WIDTH
from .io import sha256


def seed_for(*values):
    return int.from_bytes(hashlib.sha256('|'.join(map(str,values)).encode()).digest()[:8],'big')


def hand_tensor(hands):
    """Same commutative hashed counts as hand_features, in a dense minibatch."""
    result=torch.zeros((len(hands),WIDTH),dtype=torch.float32)
    if not hands:return result
    # Public hand count is fixed within one decision's candidate set, while
    # independent decisions in the same minibatch can have different counts.
    locations=[(i,zlib.crc32(str(('hand-card',c)).encode('ascii'))%WIDTH)
               for i,hand in enumerate(hands) for c in hand]
    if locations:
        indices=torch.tensor(locations,dtype=torch.long)
        result.index_put_((indices[:,0],indices[:,1]),torch.ones(len(locations)),accumulate=True)
    return result


def read_bo3(root,row,decks):
    """Read one complete source, keeping each physical seat's public history."""
    public=root/row['public']['path'];targets=root/row['targets']['path']
    for path,ref in ((public,row['public']),(targets,row['targets'])):
        if sha256(path)!=ref['sha256']:raise ValueError('Frozen aligned shard differs')
    beliefs=[HandBelief(decks),HandBelief(decks)];histories=[PublicHistory(),PublicHistory()]
    frames=[];count=0
    with gzip.open(public,'rt',encoding='utf-8') as a,gzip.open(targets,'rt',encoding='utf-8') as b:
        for left,right in zip_longest(a,b):
            if left is None or right is None:raise ValueError('Public/target row count differs')
            actor,target=json.loads(left),json.loads(right)
            if actor['id']!=target['id']:raise ValueError('Public/target identity differs')
            count+=1;seat=actor['seat'];obs=actor['observation'];belief=beliefs[seat];history=histories[seat]
            # Includes every turn0/setup choice; their labels have no loss.
            belief.update(obs);history.update(obs)
            if actor['train_eligible']!=(obs['current']['turn']>0):raise ValueError('Public eligibility mask differs')
            if not actor['train_eligible']:continue
            q=belief.proposal(obs,actor['own_deck'])
            unknown=obs['current']['players'][1-seat]['handCount']-len(belief.hand)
            frames.append({'id':actor['id'],'state':public_features(obs),'history':public_features(obs,history.events),
                'proposal':q,'unknown_count':unknown,'hand_target':target['opponent_hand'],
                'supported':target_supported(q,target['opponent_hand']),'value_target':target['game_outcome']})
    if count!=row['summary']['aligned_decisions'] or len(frames)!=row['summary']['training_frames']:
        raise ValueError('Full chronological source counts differ')
    return frames


def batches(frames,variant,seed,epoch,chunk=64):
    for offset in range(0,len(frames),chunk):
        part=frames[offset:offset+chunk]
        state=torch.stack([f['state'] for f in part]);context=torch.stack([f[variant] for f in part])
        values=torch.tensor([f['value_target'] for f in part],dtype=torch.long)
        valid=[i for i,f in enumerate(part) if f['proposal'] is not None and f['unknown_count']>0]
        hands=[]
        for i in valid:
            f=part[i];noise=sample_proposal_hands(f['proposal'],random.Random(seed_for(seed,epoch,f['id'])),15)
            if any(len(h)!=len(f['hand_target']) for h in noise):
                raise ValueError('Proposal cardinality differs within a single public decision')
            hands.extend([f['hand_target'],*noise])
        candidates=hand_tensor(hands).reshape(len(valid),16,WIDTH)
        yield state,context,values,torch.tensor(valid,dtype=torch.long),candidates


def train_bo3(model,optimizer,frames,variant,seed,epoch):
    model.train();optimizer.zero_grad(set_to_none=True)
    hand_count=sum(f['proposal'] is not None and f['unknown_count']>0 for f in frames)
    totals={'hand_loss_sum':0.,'value_loss_sum':0.,'hand_frames':hand_count,'value_frames':len(frames)}
    for state,context,values,valid,hands in batches(frames,variant,seed,epoch):
        vloss=F.cross_entropy(model.outcome(model.context(state)),values,reduction='sum')
        loss=vloss/len(frames);totals['value_loss_sum']+=float(vloss.detach())
        if len(valid):
            logits=model.hand_scores(context[valid],hands)
            hloss=F.cross_entropy(logits,torch.zeros(len(valid),dtype=torch.long),reduction='sum')
            loss=loss+hloss/hand_count;totals['hand_loss_sum']+=float(hloss.detach())
        if not torch.isfinite(loss):raise FloatingPointError('Nonfinite supervised BO3 loss')
        loss.backward()
    if any(p.grad is not None and not torch.isfinite(p.grad).all() for p in model.parameters()):
        raise FloatingPointError('Nonfinite supervised gradient')
    optimizer.step()
    return totals


@torch.inference_mode()
def evaluate_bo3(model,frames,variant,seed):
    model.eval();hand_sum=0.;value_sum=0.;value_brier=0.
    calibration=[{'count':[0]*10,'prediction_sum':[0.]*10,'target_sum':[0.]*10} for _ in range(3)]
    labels=Counter(f['value_target'] for f in frames)
    for state,context,values,valid,hands in batches(frames,variant,seed,0):
        logits=model.outcome(model.context(state));value_sum+=float(F.cross_entropy(logits,values,reduction='sum'))
        value_brier+=float(((logits.softmax(-1)-F.one_hot(values,3))**2).sum())
        probabilities=logits.softmax(-1)
        for outcome in range(3):
            predictions=probabilities[:,outcome];bins=(predictions*10).long().clamp(max=9)
            counts=torch.bincount(bins,minlength=10)
            ps=torch.zeros(10,dtype=torch.float64).scatter_add_(0,bins,predictions.double())
            ys=torch.zeros(10,dtype=torch.float64).scatter_add_(0,bins,(values==outcome).double())
            for b in range(10):
                calibration[outcome]['count'][b]+=int(counts[b]);calibration[outcome]['prediction_sum'][b]+=float(ps[b]);calibration[outcome]['target_sum'][b]+=float(ys[b])
        if len(valid):
            hand_sum+=float(F.cross_entropy(model.hand_scores(context[valid],hands),torch.zeros(len(valid),dtype=torch.long),reduction='sum'))
    hand_count=sum(f['proposal'] is not None and f['unknown_count']>0 for f in frames)
    return {'frames':len(frames),'hand_frames':hand_count,'compatible':sum(f['proposal'] is not None for f in frames),
        'supported':sum(f['supported'] for f in frames),'hand_nll':hand_sum/hand_count if hand_count else None,
        'value_nll':value_sum/len(frames),'value_brier':value_brier/len(frames),
        'value_class_fraction':[labels[i]/len(frames) for i in range(3)],'value_calibration_loss_draw_win':calibration}


def frozen_diagnostics(decks):
    """Vocabulary and64 combinations depend only on frozen training priors."""
    pairs=Counter();vocabulary=sorted({c for d in decks for c in d})
    for deck in decks:
        cards=sorted(set(deck))
        for i,a in enumerate(cards):
            for b in cards[i+1:]:pairs[(a,b)]+=1
    combos=sorted(pairs,key=lambda pair:(-pairs[pair],pair))[:64]
    return {'vocabulary':vocabulary,'combinations':[list(pair) for pair in combos],
        'frame_selection':'Lowest32 SHA256(public decision identity) per wholeBO3, before targets/models',
        'frames_per_BO3_max':32,'proposal_worlds_per_frame':128,'calibration_bins':10}


@torch.inference_mode()
def hand_calibration_bo3(model,frames,variant,seed,diagnostics):
    # Select by public identity first. Failed proposal frames are counted and
    # retained; targets cannot influence which positions are sampled.
    candidates=[f for f in frames if f['unknown_count']>0]
    chosen=sorted(candidates,key=lambda f:seed_for('HS1-calibration',f['id']))[:32]
    cards=diagnostics['vocabulary'];pairs=diagnostics['combinations'];card_index={c:i for i,c in enumerate(cards)}
    totals={m:{'card_squared_sum':0.,'combination_squared_sum':0.,'card_trials':0,'combination_trials':0,
        'calibration_count':[0]*10,'calibration_prediction_sum':[0.]*10,'calibration_target_sum':[0.]*10,
        'combination_calibration_count':[0]*10,'combination_calibration_prediction_sum':[0.]*10,'combination_calibration_target_sum':[0.]*10} for m in ('rule','model')}
    covered=0;unsupported=0
    for f in chosen:
        q=f['proposal']
        if q is None:continue
        worlds=sample_proposal_hands(q,random.Random(seed_for(seed,'calibration',f['id'])),128)
        known=Counter(q['known_hand']);sets=[set((Counter(w)-known).elements()) for w in worlds]
        actual=set((Counter(f['hand_target'])-known).elements());unsupported+=not f['supported'];covered+=1
        presence=np.array([[c in s for c in cards] for s in sets],dtype=np.float64)
        combination=np.array([[a in s and b in s for a,b in pairs] for s in sets],dtype=np.float64)
        target=np.array([c in actual for c in cards],dtype=np.float64)
        combination_target=np.array([a in actual and b in actual for a,b in pairs],dtype=np.float64)
        weights=model.hand_scores(f[variant].unsqueeze(0),hand_tensor(worlds).unsqueeze(0))[0].softmax(0).numpy().astype(np.float64)
        weights/=weights.sum()
        for name,w in (('rule',np.full(128,1/128)),('model',weights)):
            pred=w@presence;pair_pred=w@combination;t=totals[name]
            t['card_squared_sum']+=float(((pred-target)**2).sum());t['card_trials']+=len(cards)
            t['combination_squared_sum']+=float(((pair_pred-combination_target)**2).sum());t['combination_trials']+=len(pairs)
            for probability,truth in zip(pred,target):
                bucket=min(9,int(probability*10));t['calibration_count'][bucket]+=1
                t['calibration_prediction_sum'][bucket]+=float(probability);t['calibration_target_sum'][bucket]+=float(truth)
            for probability,truth in zip(pair_pred,combination_target):
                bucket=min(9,int(probability*10));t['combination_calibration_count'][bucket]+=1
                t['combination_calibration_prediction_sum'][bucket]+=float(probability);t['combination_calibration_target_sum'][bucket]+=float(truth)
    for t in totals.values():
        t['card_brier']=t['card_squared_sum']/t['card_trials'] if t['card_trials'] else None
        t['combination_brier']=t['combination_squared_sum']/t['combination_trials'] if t['combination_trials'] else None
    return {'selected_public_frames':len(chosen),'covered_frames':covered,'unsupported_actual_frames':unsupported,'metrics':totals}


def mean_metric(rows,key):
    values=[r[key] for r in rows if r.get(key) is not None]
    return float(np.mean(values)) if values else None


def paired_bo3_interval(values,seed,replicates=20000):
    values=np.asarray(values,dtype=np.float64);rng=np.random.default_rng(seed);means=[]
    if not len(values):return None
    for _ in range((replicates+499)//500):
        count=min(500,replicates-len(means));means.extend(values[rng.integers(0,len(values),(count,len(values)))].mean(1).tolist())
    return {'BO3':len(values),'mean':float(values.mean()),'CI95':np.quantile(means,[.025,.975]).tolist(),
        'replicates':replicates,'paired_same_source_BO3':True,'seed':seed}
