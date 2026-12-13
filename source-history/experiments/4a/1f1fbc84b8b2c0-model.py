"""Zero-output residual action head; blind critic and base optimizer inherited."""
from pathlib import Path
import torch
from ptcg_lab.rl_core import optimizer_for,UNUSED
from .features import Features,DIM,SCHEMA


class Actor(torch.nn.Module):
    def __init__(self,base,features,arm):
        super().__init__();self.base=base;self.arm=arm;self.base_width=features.b.OBS_SIZE
        self.stop=features.b.STOP;self.options=features.b.MAX_OPTIONS
        with torch.random.fork_rng(devices=[]):
            torch.manual_seed(2026102901)
            self.residual=torch.nn.Sequential(torch.nn.Linear(2*DIM,32),torch.nn.Tanh(),torch.nn.Linear(32,1))
            torch.nn.init.zeros_(self.residual[-1].weight);torch.nn.init.zeros_(self.residual[-1].bias)
    def forward_eval(self,rows):
        scores,values=self.base.forward_eval(rows[:,:self.base_width])
        extra=rows[:,self.base_width:].reshape(-1,self.options,2*DIM)
        if self.arm!='B0':scores=scores+self.residual(extra).squeeze(-1)*extra[:,:,0]
        return scores,values


def build(parent,bundle,arm,device='cpu'):
    features=Features(bundle,arm)
    from ptcg.rl.model import PTCGTransformer,arch_from_state_dict
    with torch.random.fork_rng(devices=[]):
        base=PTCGTransformer(**arch_from_state_dict(parent['model'],heads=8),critic='blind')
    base.load_state_dict(parent['model'],strict=True);base.eval()
    for name,p in base.named_parameters():
        if name.startswith(UNUSED):p.requires_grad_(False)
    opt=optimizer_for(base,actor_lr=1e-5,value_lr=1e-4);opt.load_state_dict(parent['optimizer'])
    actor=Actor(base,features,arm);opt.add_param_group({'params':list(actor.residual.parameters()),'lr':opt.param_groups[0]['lr']})
    actor.to(device);actor.eval()
    # Optimizer was loaded on CPU. Move moments after model placement.
    for state in opt.state.values():
        for key,value in state.items():
            if torch.is_tensor(value) and key!='step':state[key]=value.to(device)
    return actor,features,opt
