"""Tiny synthetic rows and actual A/B replay APIs; no scientific files."""
import copy
from types import SimpleNamespace
import numpy as np
import torch
from torch import nn

B = SimpleNamespace(STOP=3, MAX_OPTIONS=4, MAX_TOKENS=2, OPT_INT=5, OPT_F=1,
    OFFSETS={'oracle':(0,1),'tok_int':(1,5),'opt_int':(5,25),
             'opt_float':(25,29),'opt_mask':(29,33)})


class TinyBase(nn.Module):
    """Small differentiable trunk fixture, NOT the real inherited Transformer."""
    d=4;d_c=2;critic_mode='blind';recurrent=False
    def __init__(self):
        super().__init__()
        self.trunk=nn.Linear(4,4)
        self.tokens=nn.Embedding(8,4)
        self.card_vec=nn.Parameter(torch.randn(12,2)*.1)
        self.opt_type_emb=nn.Embedding(4,2)
        self.attack_id_emb=nn.Embedding(4,2)
        self.scorer=nn.Linear(4,4)
        self.value_mlp=nn.Sequential(nn.Linear(8,4),nn.Tanh(),nn.Linear(4,1))
    def _core(self,rows):
        r=torch.tanh(self.trunk(rows[:,33:37]));g=rows[:,37:41]
        ti=rows[:,1:5].reshape(-1,2,2).long()
        tokens=self.tokens(ti[:,:,0]);h=torch.cat([r[:,None],tokens],1)
        logits=self.scorer(r).masked_fill(rows[:,29:33]==0,-1e9)
        return dict(r=r,g=g,h=h,tok_i=ti,card_vec=self.card_vec,logits=logits)
    def forward_eval(self,rows):
        c=self._core(rows)
        return c['logits'],self.value_mlp(torch.cat([c['r'],c['g']],-1))


def model(package,arm):
    torch.manual_seed(913)
    base=TinyBase()
    if arm=='A':return base.eval()
    import importlib
    ext=importlib.import_module(package+'.tr17_policy_extensions')
    result=ext.ZoneMemoryPolicy(base,B,dict(zone_readout=True,memory_size=4,heads=1)).eval()
    with torch.no_grad():
        result.policy_residual[-1].weight.fill_(.07)
        result.value_residual.weight.fill_(.03)
    return result


class Features:
    b=B
    def make(self,obs,tracker,forced,picked):
        n=len(obs['select']['option']);rows=[];maps=[]
        for start in range(0,n,B.STOP):
            row=np.zeros(41,np.float32);row[1:5]=[1,1,2,3]
            row[33:37]=[.1,.2,.3,obs.get('tick',.4)];row[37:41]=[.2,.1,.4,.3]
            oi=row[5:25].reshape(4,5);count=min(3,n-start)
            oi[:count,0]=1;oi[:count,1]=1;oi[:count,2]=2
            oi[:count,3]=np.arange(start+1,start+count+1)%12
            mask=row[29:33];mask[:count]=[start+j not in picked for j in range(count)]
            mask[3]=len(picked)>=obs['select']['minCount']
            mapping=np.full(4,-1,np.int32);mapping[:count]=range(start,start+count);mapping[3]=n
            rows.append(row);maps.append(mapping)
        return np.stack(rows),np.stack(maps)


def rollout(core,net,arm):
    decisions=[]
    for game in range(4):
        tracker=SimpleNamespace()
        for i in range(3):
            obs={'select':{'option':list(range(5)),'minCount':1,'maxCount':2},'tick':.4+i*.05}
            _,d=core.choose_decision(net,Features(),obs,tracker,0,greedy=True)
            d.update(terminal=i==2,reward=float(i==2),series_id=game//2,round=1,
                     learner_seat=game%2,policy_version=115,decision_namespace='synthetic-'+arm)
            decisions.append(d)
    return decisions


def equal_tree(a,b):
    if torch.is_tensor(a):return torch.equal(a,b)
    if isinstance(a,np.ndarray):return np.array_equal(a,b)
    if isinstance(a,dict):return a.keys()==b.keys() and all(equal_tree(a[k],b[k]) for k in a)
    if isinstance(a,(tuple,list)):return type(a)==type(b) and len(a)==len(b) and all(equal_tree(x,y) for x,y in zip(a,b))
    return a==b
