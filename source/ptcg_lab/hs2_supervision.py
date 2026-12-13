"""Matched complete-BO3 losses and deterministic candidates for both models."""
from pathlib import Path
import gzip,hashlib,json,os,random,time
import torch
import torch.nn.functional as F
from .io import sha256,atomic_json,read_json,utcnow
from .hs1_prediction import seed_for,hand_tensor
from .hs2_examples import read_bo3
from .hand_belief import sample_proposal_hands


def packed_examples(frames):
    return {'ids':[f['id'] for f in frames],
        'small_state':torch.stack([f['small_state'] for f in frames]),
        'small_history':torch.stack([f['small_history'] for f in frames]),
        'large_state':tuple(torch.stack([f['large_state'][i] for f in frames]) for i in range(5)),
        'large_history':tuple(torch.stack([f['large_history'][i] for f in frames]) for i in range(6)),
        'proposals':[f['proposal'] for f in frames],
        'hand_targets':[f['hand_target'] for f in frames],
        'value_targets':torch.tensor([f['value_target'] for f in frames],dtype=torch.long),
        'unknown_counts':torch.tensor([f['unknown_count'] for f in frames],dtype=torch.long),
        'supported':torch.tensor([f['supported'] for f in frames],dtype=torch.bool)}


def examples(root,row,decks,encoder,cache_folder,binding):
    signature=hashlib.sha256(json.dumps({'public':row['public'],'targets':row['targets'],
            'binding':binding},sort_keys=True,separators=(',',':')).encode()).hexdigest()
    path=Path(cache_folder)/(row['episode_id']+'-'+signature[:16]+'.pt.gz');receipt=path.with_suffix('.json')
    if path.exists():
        expected=read_json(receipt);assert expected['binding']==signature and sha256(path)==expected['sha256']
        with gzip.open(path,'rb') as stream:value=torch.load(stream,map_location='cpu',weights_only=False)
        assert value['binding']==signature;return value['examples']
    frames=read_bo3(root,row,decks,encoder);value=packed_examples(frames);path.parent.mkdir(parents=True,exist_ok=True);temporary=path.with_suffix('.partial')
    with temporary.open('xb') as raw:
        with gzip.GzipFile(filename='',fileobj=raw,mode='wb',compresslevel=1,mtime=0) as stream:torch.save({'binding':signature,'examples':value},stream)
        raw.flush();os.fsync(raw.fileno())
    temporary.replace(path);atomic_json(receipt,{'at':utcnow(),'binding':signature,'sha256':sha256(path),'bytes':path.stat().st_size,'complete_BO3':row['episode_id']});return value


def valid_indices(data):return [i for i,q in enumerate(data['proposals']) if q is not None and data['unknown_counts'][i]>0]


def batches(data,encoder,seed,epoch,device,chunk=64):
    valid=set(valid_indices(data));n=len(data['ids'])
    for offset in range(0,n,chunk):
        end=min(n,offset+chunk);chosen=[i for i in range(offset,end) if i in valid]
        hands=[]
        for i in chosen:
            negative=sample_proposal_hands(data['proposals'][i],random.Random(seed_for(seed,epoch,data['ids'][i])),15)
            assert all(len(h)==len(data['hand_targets'][i]) for h in negative)
            hands.extend([data['hand_targets'][i],*negative])
        yield {'small_state':data['small_state'][offset:end].to(device),
            'small_history':data['small_history'][offset:end].to(device),
            'large_state':tuple(t[offset:end].to(device) for t in data['large_state']),
            'large_history':tuple(t[offset:end].to(device) for t in data['large_history']),
            'values':data['value_targets'][offset:end].to(device),
            'valid':torch.tensor([i-offset for i in chosen],dtype=torch.long,device=device),
            'hands':hands,'hand_frames':len(chosen)}


def forward(model,kind,batch,encoder):
    valid=batch['valid'];device=next(model.parameters()).device
    if kind=='small':
        value=model.outcome(model.context(batch['small_state']))
        hand=model.hand_scores(batch['small_history'][valid],hand_tensor(batch['hands']).reshape(len(valid),16,512).to(device)) if len(valid) else None
    else:
        assert kind=='large';state=model.encode_state(*batch['large_state']);value=model.outcome(state)
        if len(valid):
            history=model.encode_events(*(t[valid] for t in batch['large_history']));cards,mask,counts=encoder.hands(batch['hands'])
            hand=model.hand_scores(state[valid],history,cards.reshape(len(valid),16,60).to(device),
                mask.reshape(len(valid),16,60).to(device),counts.reshape(len(valid),16).to(device))
        else:hand=None
    return value,hand


def train_bo3(model,opt,data,kind,encoder,seed,epoch):
    model.train();opt.zero_grad(set_to_none=True);n=len(data['ids']);hand_frames=len(valid_indices(data));device=next(model.parameters()).device
    totals={'value_loss_sum':0.,'hand_loss_sum':0.,'frames':n,'hand_frames':hand_frames}
    for batch in batches(data,encoder,seed,epoch,device):
        value,hand=forward(model,kind,batch,encoder);v=F.cross_entropy(value,batch['values'],reduction='sum');loss=v/n;totals['value_loss_sum']+=float(v.detach())
        if hand is not None:
            h=F.cross_entropy(hand,torch.zeros(len(hand),dtype=torch.long,device=device),reduction='sum');loss=loss+h/hand_frames;totals['hand_loss_sum']+=float(h.detach())
        if not torch.isfinite(loss):raise FloatingPointError('Nonfinite complete-BO3 supervised loss')
        loss.backward()
    if any(p.grad is not None and not torch.isfinite(p.grad).all() for p in model.parameters()):raise FloatingPointError('Nonfinite supervised gradient')
    totals['hand_gradient_nonzero']=bool(hand_frames and any(p.grad is not None and torch.count_nonzero(p.grad).item()>0 for p in model.likelihood.parameters()))
    totals['value_gradient_nonzero']=any(p.grad is not None and torch.count_nonzero(p.grad).item()>0 for p in model.outcome.parameters())
    opt.step();return totals


@torch.inference_mode()
def evaluate_bo3(model,data,kind,encoder,seed):
    model.eval();n=len(data['ids']);hand_frames=len(valid_indices(data));device=next(model.parameters()).device;value_sum=hand_sum=brier=0.;calibration=[{'count':[0]*10,'prediction_sum':[0.]*10,'target_sum':[0.]*10} for _ in range(3)]
    for batch in batches(data,encoder,seed,0,device):
        value,hand=forward(model,kind,batch,encoder);value_sum+=float(F.cross_entropy(value,batch['values'],reduction='sum'));p=value.softmax(-1);brier+=float(((p-F.one_hot(batch['values'],3))**2).sum())
        if hand is not None:hand_sum+=float(F.cross_entropy(hand,torch.zeros(len(hand),dtype=torch.long,device=device),reduction='sum'))
        p=p.cpu();labels=batch['values'].cpu()
        for outcome in range(3):
            prediction=p[:,outcome];bins=(prediction*10).long().clamp(max=9)
            count=torch.bincount(bins,minlength=10);ps=torch.zeros(10,dtype=torch.float64).scatter_add_(0,bins,prediction.double());ys=torch.zeros(10,dtype=torch.float64).scatter_add_(0,bins,(labels==outcome).double())
            for i in range(10):calibration[outcome]['count'][i]+=int(count[i]);calibration[outcome]['prediction_sum'][i]+=float(ps[i]);calibration[outcome]['target_sum'][i]+=float(ys[i])
    return {'frames':n,'hand_frames':hand_frames,'hand_nll':hand_sum/hand_frames if hand_frames else None,'value_nll':value_sum/n,'value_brier':brier/n,
        'compatible':sum(q is not None for q in data['proposals']),'supported':int(data['supported'].sum()),
        'value_class_fraction':[int((data['value_targets']==i).sum())/n for i in range(3)],'value_calibration_loss_draw_win':calibration}
