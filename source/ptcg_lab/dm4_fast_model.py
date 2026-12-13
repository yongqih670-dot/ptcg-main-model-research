"""The same blind zone/GRU state schema with the unwrapped native core."""
from pathlib import Path
from types import SimpleNamespace

import torch
from torch import nn

from .dm4_io import sha256
from .tr17_policy_extensions import ZONE_GROUPS, ZoneMemoryPolicy, validate_options
from .tr17_rl_core import RLFeatures, UNUSED


class CUDAZoneMemoryPolicy(ZoneMemoryPolicy):
    def __init__(self, base, buffers, options):
        # The legacy constructor installs a CPU reference trampoline. Define
        # its exact state schema here, and inherit its unchanged computations.
        nn.Module.__init__(self)
        self.base = base
        self.b = SimpleNamespace(**{name:getattr(buffers, name) for name in
                                   ('OFFSETS','MAX_OPTIONS','OPT_INT','OPT_F','MAX_TOKENS')})
        self.options = validate_options(options)
        self.recurrent = bool(self.options['memory_size'])
        width, heads = base.d, self.options['heads']
        if base.critic_mode != 'blind' or width % heads:
            raise ValueError('Exact DM4 blind zone architecture required')
        self.register_buffer('_extension_schema',torch.tensor(
            [2,int(self.options['zone_readout']),self.options['memory_size'],heads],dtype=torch.int64))
        self.zone_attention=nn.ModuleList()
        if self.options['zone_readout']:
            self.zone_attention.extend(nn.MultiheadAttention(width,heads,dropout=0,batch_first=True) for _ in ZONE_GROUPS)
            self.zone_projection=nn.Linear(len(ZONE_GROUPS)*width,width,bias=False)
        if self.recurrent:
            self.memory=nn.GRUCell(width,self.options['memory_size'])
            self.memory_projection=nn.Linear(self.options['memory_size'],width,bias=False)
        self.option_projection=nn.Linear(base.opt_type_emb.embedding_dim+base.d_c+base.attack_id_emb.embedding_dim+self.b.OPT_F,width)
        self.policy_residual=nn.Sequential(nn.Linear(3*width,width),nn.GELU(),nn.Linear(width,1))
        self.value_residual=nn.Linear(width,1)

    def forward_step(self,rows,memory=None,*,advance=True):
        return self._forward_step(rows,memory,advance=advance)


def load_actor(bundle, expected_sha256, options, device):
    bundle=Path(bundle)
    features=RLFeatures(bundle)
    from ptcg.rl.model import PTCGTransformer, arch_from_state_dict

    path=bundle/'model.pt'
    if sha256(path)!=expected_sha256:
        raise ValueError('The unwrapped learner input differs from the frozen endpoint')
    weights=torch.load(path,map_location='cpu',weights_only=True)
    base_state={name.removeprefix('base.'):value for name,value in weights.items() if name.startswith('base.')}
    architecture=arch_from_state_dict(base_state,heads=8)
    base=PTCGTransformer(**architecture,critic='blind')
    for name,param in base.named_parameters():
        if name.startswith(UNUSED):
            param.requires_grad_(False)
    model=CUDAZoneMemoryPolicy(base,features.b,options)
    model.load_state_dict(weights,strict=True)
    model.to(device).eval()
    if '_core' in vars(base) or any(p.is_floating_point() and p.dtype!=torch.float32 for p in model.parameters()):
        raise RuntimeError('DM4 core is not the original native FP32 method')
    return model,features
