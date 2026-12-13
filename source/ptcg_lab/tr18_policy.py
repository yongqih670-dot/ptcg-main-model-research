"""Equal-capacity nonrecurrent tactical residuals with zero initial outputs."""
from types import SimpleNamespace
import torch
from torch import nn
from .tr18_tactics import GLOBAL_WIDTH,WIDTH,VERSION

def validate_options(options):
 if options not in ({'tactical_mode':'zero','hidden_width':128},{'tactical_mode':'public','hidden_width':128}):
  raise ValueError('TR18 frozen tactical schema differs')
 return dict(options)

class TacticalPolicy(nn.Module):
 def __init__(self,base,buffers,options):
  super().__init__();self.base=base;self.options=validate_options(options);self.recurrent=False
  self.b=SimpleNamespace(**{k:getattr(buffers,k) for k in ['OBS_SIZE','OFFSETS','MAX_OPTIONS','OPT_INT','OPT_F','MAX_TOKENS','STOP']})
  self.register_buffer('_tactical_schema',torch.tensor([1,GLOBAL_WIDTH,WIDTH,128],dtype=torch.int64))
  self.state_projection=nn.Sequential(nn.Linear(base.d+GLOBAL_WIDTH,128),nn.GELU())
  n=2*base.d+base.opt_type_emb.embedding_dim+base.d_c+base.attack_id_emb.embedding_dim+self.b.OPT_F+WIDTH
  self.option_projection=nn.Sequential(nn.Linear(n,128),nn.GELU())
  self.policy_residual=nn.Sequential(nn.Linear(256,128),nn.GELU(),nn.Linear(128,1))
  self.value_residual=nn.Sequential(nn.Linear(128,128),nn.GELU(),nn.Linear(128,1))
  for layer in (self.policy_residual[-1],self.value_residual[-1]):
   nn.init.zeros_(layer.weight);nn.init.zeros_(layer.bias)
 @property
 def _frozen_tables(self):return getattr(self.base,'_frozen_tables',None)
 def freeze_tables(self):self.base.freeze_tables()
 def metadata(self):return {'version':VERSION,'options':dict(self.options),'recurrent':False,'critic':'blind',
  'new_channel_layout':[GLOBAL_WIDTH,self.b.MAX_OPTIONS,WIDTH],'routing':'canonical_FP32_CPU_forward_differentiably_linked_to_CUDA_leaves_and_Adam'}
 def _forward(self,rows):
  size=self.b.OBS_SIZE
  if rows.shape[1]!=size+GLOBAL_WIDTH+self.b.MAX_OPTIONS*WIDTH:raise ValueError('Tactical row schema differs')
  if self.options['tactical_mode']=='zero' and torch.count_nonzero(rows[:,size:]):raise ValueError('D0 tactical values and masks must be zero')
  old=rows[:,:size];lo,hi=self.b.OFFSETS['oracle']
  if torch.count_nonzero(old[:,lo:hi]):raise ValueError('Hidden oracle forbidden')
  c=self.base._core(old);r=c['r'];t=rows[:,size:size+GLOBAL_WIDTH]
  context=self.state_projection(torch.cat([r,t],-1))
  oi=old[:,slice(*self.b.OFFSETS['opt_int'])].reshape(-1,self.b.MAX_OPTIONS,self.b.OPT_INT).long()
  of=old[:,slice(*self.b.OFFSETS['opt_float'])].reshape(-1,self.b.MAX_OPTIONS,self.b.OPT_F)
  bank=c['h'].new_zeros(rows.shape[0],self.b.MAX_TOKENS+1,self.base.d);bank[:,1:c['h'].shape[1]]=c['h'][:,1:]
  refs=[bank.gather(1,oi[:,:,j].clamp(0,self.b.MAX_TOKENS).unsqueeze(-1).expand(-1,-1,self.base.d)) for j in (1,2)]
  tactical=rows[:,size+GLOBAL_WIDTH:].reshape(-1,self.b.MAX_OPTIONS,WIDTH)
  option=self.option_projection(torch.cat([*refs,self.base.opt_type_emb(oi[:,:,0].clamp(0,self.base.opt_type_emb.num_embeddings-1)),
   c['card_vec'][oi[:,:,3].clamp(0,c['card_vec'].shape[0]-1)],self.base.attack_id_emb(oi[:,:,4].clamp(0,self.base.attack_id_emb.num_embeddings-1)),of,tactical],-1))
  residual=self.policy_residual(torch.cat([context[:,None].expand(-1,self.b.MAX_OPTIONS,-1),option],-1)).squeeze(-1)
  mask=old[:,slice(*self.b.OFFSETS['opt_mask'])]!=0
  return (c['logits']+residual).masked_fill(~mask,-1e9),self.base.value_mlp(torch.cat([r,c['g']],-1))+self.value_residual(context)
 def forward_eval(self,rows,state=None):
  if not rows.is_cuda:return self._forward(rows)
  if rows.dtype!=torch.float32 or torch.is_autocast_enabled('cuda') or torch.is_autocast_enabled('cpu'):raise ValueError('FP32 only')
  # Use the previously accepted canonical arithmetic pattern for the new
  # route. Copies retain CopyBackward into original CUDA leaves, never detach.
  params={k:p.to('cpu',copy=True) for k,p in self.named_parameters()}
  buffers={k:b.detach().to('cpu',copy=True) for k,b in self.named_buffers()}
  outputs=torch.func.functional_call(ForwardView(self),(params_for_view(params),params_for_view(buffers)),(rows.cpu(),),strict=True)
  return tuple(x.to(rows.device) for x in outputs)

def params_for_view(values):return {'policy.'+k:v for k,v in values.items()}
class ForwardView(nn.Module):
 def __init__(self,policy):super().__init__();self.policy=policy
 def forward(self,rows):return self.policy._forward(rows)
