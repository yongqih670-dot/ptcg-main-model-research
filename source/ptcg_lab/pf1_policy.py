"""Small trainable residual over compact, immutable frozen-D readouts."""
from types import SimpleNamespace
import math
import torch
from torch import nn
from .tr17_rl_core import load_full_actor as original_actor

VERSION='PF1-frozen-D-prediction-action-v1'
PARENT_SHA='3b83bc378406a7bcb62be19e04c28e8a5a48905a7a20d8e1109ac637f41bb0e3'

class PredictionHead(nn.Module):
    recurrent=True  # Complete-game PPO ordering; inherited recurrent state is frozen/read out separately.
    def __init__(self,options,prediction_width,max_options=64):
        super().__init__();assert options in ('S3','S4');self.arm=options;self.prediction_width=prediction_width;self.max_options=max_options
        self.policy_head=nn.Sequential(nn.Linear(64+32+prediction_width,128),nn.GELU(),nn.Linear(128,1))
        self.value_head=nn.Sequential(nn.Linear(64,64),nn.GELU(),nn.Linear(64,1))
        for module in (self.policy_head[-1],self.value_head[-1]):nn.init.zeros_(module.weight);nn.init.zeros_(module.bias)
        self.width=1+max_options+64+max_options*32+prediction_width+max_options
        self.register_buffer('_pf1_schema',torch.tensor([1,prediction_width,max_options,64,32],dtype=torch.int64))
    def forward_step(self,rows,memory=None,*,advance=True):
        assert rows.dtype==torch.float32 and rows.shape[1]==self.width
        n=self.max_options;offset=0;value=rows[:,:1];offset=1
        logits=rows[:,offset:offset+n];offset+=n;state=rows[:,offset:offset+64];offset+=64
        actions=rows[:,offset:offset+n*32].reshape(-1,n,32);offset+=n*32
        prediction=rows[:,offset:offset+self.prediction_width];offset+=self.prediction_width
        mask=rows[:,offset:]!=0
        if self.arm=='S3' and torch.count_nonzero(prediction):raise ValueError('S3 predictor values and availability must be zero')
        inputs=torch.cat([state[:,None].expand(-1,n,-1),actions,prediction[:,None].expand(-1,n,-1)],-1)
        scores=(logits+self.policy_head(inputs).squeeze(-1)).masked_fill(~mask,-1e9)
        values=value+self.value_head(state)
        # No additional trainable recurrence. This token preserves inherited
        # full-game ordering in the unchanged recurrent PPO replay routines.
        return scores,values,rows.new_zeros(1,1)
    def metadata(self):return {'version':VERSION,'arm':self.arm,'prediction_width':self.prediction_width,'max_options':self.max_options,'frozen_D_GRU':True,'new_trainable_recurrence':False,'critic_predictor_channels':False}

def fresh_head(arm,width,seed=2026111804):
    with torch.random.fork_rng(devices=[]):torch.manual_seed(seed);model=PredictionHead(arm,width)
    return model.eval()

def optimizer_for(model):
    return torch.optim.Adam([{'params':model.policy_head.parameters(),'lr':1e-4},{'params':model.value_head.parameters(),'lr':1e-4}],eps=1e-5)

def frozen_D(bundle):
    model,features,inheritance=original_actor(bundle,PARENT_SHA,'cpu',reset_value=False,model_extensions={'zone_readout':True,'memory_size':128,'heads':4})
    for p in model.parameters():p.requires_grad_(False)
    return model.eval(),features,inheritance

def projections(d=256):
    generator=torch.Generator(device='cpu');generator.manual_seed(2026111806)
    return torch.randn(d,64,generator=generator)/math.sqrt(d),torch.randn(3*d,32,generator=generator)/math.sqrt(3*d)

def cpu_replica(model):
    before=torch.get_rng_state().clone()
    replica=fresh_head(model.arm,model.prediction_width);replica.load_state_dict({k:v.detach().cpu() for k,v in model.state_dict().items()},strict=True)
    assert torch.equal(before,torch.get_rng_state());replica.eval()
    for p in replica.parameters():p.requires_grad_(False)
    return replica
