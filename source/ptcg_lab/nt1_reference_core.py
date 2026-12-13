"""Differentiable FP32 CPU reference trunk; B extensions and Adam stay CUDA."""
import types
import torch
from torch import nn
from torch.nn.attention import sdpa_kernel,SDPBackend

def reference_backends():
 # CPU rollouts use the original default backend set. The CUDA B wrapper
 # selects MATH outside this scope; do not accidentally force that CPU path.
 return [SDPBackend.MATH,SDPBackend.FLASH_ATTENTION,SDPBackend.EFFICIENT_ATTENTION,SDPBackend.CUDNN_ATTENTION]

def move(value,device):
 if torch.is_tensor(value):return value.to(device)
 if isinstance(value,dict):return {k:move(v,device) for k,v in value.items()}
 if isinstance(value,tuple):return tuple(move(v,device) for v in value)
 if isinstance(value,list):return [move(v,device) for v in value]
 return value

def CPU_buffers(base):
 buffers=list(base.named_buffers())
 signature=tuple((name,value.data_ptr(),value._version,tuple(value.shape),value.dtype,value.device) for name,value in buffers)
 cached=base.__dict__.get('_reference_CPU_buffers')
 if cached is None or cached[0]!=signature:
  result={'base.'+name:value.detach().to('cpu',copy=True) for name,value in buffers}
  base.__dict__['_reference_CPU_buffers']=(signature,result)
 return base.__dict__['_reference_CPU_buffers'][1]

class CoreView(nn.Module):
 def __init__(self,base):super().__init__();self.base=base
 def forward(self,rows):
  # Frozen caches are plain attributes, not functional_call buffers. Rebuild
  # the original table from the current functional parameters in this scope.
  sentinel=object();cached=self.base.__dict__.pop('_frozen_tables',sentinel)
  try:return type(self.base)._core(self.base,rows)
  finally:
   if cached is not sentinel:self.base.__dict__['_frozen_tables']=cached

def functional_CPU_core(base,rows):
 if rows.dtype!=torch.float32 or any(p.is_floating_point() and p.dtype!=torch.float32 for p in base.parameters()):
  raise ValueError('NT1 reference core requires unchanged FP32 parameters and input')
 if torch.is_autocast_enabled('cpu') or torch.is_autocast_enabled('cuda'):
  raise ValueError('AMP is not authorized')
 # Every learned tensor is copied anew for this forward, never detached or
 # cached across optimizer steps. CopyBackward links to its original leaf.
 parameters={'base.'+name:p.to('cpu',copy=True) for name,p in base.named_parameters()}
 buffers=CPU_buffers(base)
 with sdpa_kernel(reference_backends()):
  result=torch.func.functional_call(CoreView(base),(parameters,buffers),(rows.to('cpu'),),strict=False)
 return move(result,rows.device)

def inherited_core(base,rows):
 if not rows.is_cuda:return type(base)._core(base,rows)
 return functional_CPU_core(base,rows)

def install(base):
 base._core=types.MethodType(inherited_core,base)
