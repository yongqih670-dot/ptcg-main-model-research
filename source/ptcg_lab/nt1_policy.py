"""Equal-capacity tactical additions; every inherited B tensor keeps its name."""
import torch
from torch import nn
from .nt1_policy_extensions import ZoneMemoryPolicy,validate_options as inherited_options
from .nt1_tactics import GLOBAL_WIDTH,WIDTH,VERSION

def validate_options(options):
 options=dict(options or {})
 if set(options)!={'zone_readout','memory_size','heads','tactical_mode','hidden_width'}:raise ValueError('NT1 requires full B and tactical schema')
 inherited=inherited_options({k:options[k] for k in ('zone_readout','memory_size','heads')})
 if inherited!={'zone_readout':True,'memory_size':128,'heads':4} or options['tactical_mode'] not in ('zero','public') or options['hidden_width']!=128:raise ValueError('NT1 frozen dimensions differ')
 return options

class TacticalPolicy(ZoneMemoryPolicy):
 def __init__(self,base,buffers,options):
  options=validate_options(options)
  super().__init__(base,buffers,{k:options[k] for k in ('zone_readout','memory_size','heads')})
  self.options=options;self.observation_size=buffers.OBS_SIZE;self.stop=buffers.STOP
  self.b.OBS_SIZE=buffers.OBS_SIZE;self.b.STOP=buffers.STOP
  self.register_buffer('_tactical_schema',torch.tensor([1,GLOBAL_WIDTH,WIDTH,128],dtype=torch.int64))
  self.tactical_state_projection=nn.Sequential(nn.Linear(base.d+GLOBAL_WIDTH,128),nn.GELU())
  width=2*base.d+base.opt_type_emb.embedding_dim+base.d_c+base.attack_id_emb.embedding_dim+buffers.OPT_F+WIDTH
  self.tactical_option_projection=nn.Sequential(nn.Linear(width,128),nn.GELU())
  self.tactical_policy_residual=nn.Sequential(nn.Linear(256,128),nn.GELU(),nn.Linear(128,1))
  self.tactical_value_residual=nn.Sequential(nn.Linear(128,128),nn.GELU(),nn.Linear(128,1))
  for output in (self.tactical_policy_residual[-1],self.tactical_value_residual[-1]):
   nn.init.zeros_(output.weight);nn.init.zeros_(output.bias)
 def metadata(self):
  return {**super().metadata(),'version':'NT1-zone-gru-v2-additive-tactical-v1','tactics':VERSION,'inherited_B_unchanged':True,'new_channel_layout':[GLOBAL_WIDTH,self.b.MAX_OPTIONS,WIDTH],'new_branch_CPU_reference_differentiable':True}
 def _forward_step(self,rows,memory=None,*,advance=True):
  if rows.shape[1]!=self.observation_size+GLOBAL_WIDTH+self.b.MAX_OPTIONS*WIDTH:raise ValueError('NT1 appended shape differs')
  if self.options['tactical_mode']=='zero' and torch.count_nonzero(rows[:,self.observation_size:]):raise ValueError('D0 values and masks must be zero')
  self.__dict__['_nt1_extra_rows']=rows[:,self.observation_size:]
  try:return super()._forward_step(rows[:,:self.observation_size],memory,advance=advance)
  finally:self.__dict__.pop('_nt1_extra_rows',None)
 def _tactical_delta(self,old,c,context):
  extra=self.__dict__['_nt1_extra_rows']
  oi=old[:,slice(*self.b.OFFSETS['opt_int'])].reshape(-1,self.b.MAX_OPTIONS,self.b.OPT_INT).long()
  of=old[:,slice(*self.b.OFFSETS['opt_float'])].reshape(-1,self.b.MAX_OPTIONS,self.b.OPT_F)
  bank=c['h'].new_zeros(old.shape[0],self.b.MAX_TOKENS+1,self.base.d);bank[:,1:c['h'].shape[1]]=c['h'][:,1:]
  refs=[bank.gather(1,oi[:,:,j].clamp(0,self.b.MAX_TOKENS).unsqueeze(-1).expand(-1,-1,self.base.d)) for j in (1,2)]
  inputs=(context,extra,*refs,self.base.opt_type_emb(oi[:,:,0].clamp(0,self.base.opt_type_emb.num_embeddings-1)),c['card_vec'][oi[:,:,3].clamp(0,c['card_vec'].shape[0]-1)],self.base.attack_id_emb(oi[:,:,4].clamp(0,self.base.attack_id_emb.num_embeddings-1)),of)
  if not old.is_cuda:return self._tactical(*inputs)
  if old.dtype!=torch.float32 or torch.is_autocast_enabled('cpu') or torch.is_autocast_enabled('cuda'):raise ValueError('NT1 FP32 required')
  params={'policy.'+k:v.to('cpu',copy=True) for k,v in self.named_parameters() if k.startswith('tactical_')}
  outputs=torch.func.functional_call(TacticalView(self),params,tuple(v.cpu() for v in inputs),strict=False)
  return tuple(v.to(old.device) for v in outputs)
 def _tactical(self,context,extra,source,target,opt_type,card,attack,old_float):
  state=self.tactical_state_projection(torch.cat([context,extra[:,:GLOBAL_WIDTH]],-1))
  option=self.tactical_option_projection(torch.cat([source,target,opt_type,card,attack,old_float,extra[:,GLOBAL_WIDTH:].reshape(-1,self.b.MAX_OPTIONS,WIDTH)],-1))
  policy=self.tactical_policy_residual(torch.cat([state[:,None].expand(-1,self.b.MAX_OPTIONS,-1),option],-1)).squeeze(-1)
  return policy,self.tactical_value_residual(state)

class TacticalView(nn.Module):
 def __init__(self,policy):super().__init__();self.policy=policy
 def forward(self,*inputs):return self.policy._tactical(*inputs)
