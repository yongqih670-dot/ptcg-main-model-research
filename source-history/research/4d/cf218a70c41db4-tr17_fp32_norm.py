"""Equivalent LayerNorm reductions using FP32 throughout; opt-in engineering only."""
import math, types
import torch

def pairwise_mean(value):
 count=value.shape[-1];work=value
 while work.shape[-1]>1:
  width=work.shape[-1];pairs=width//2
  combined=work[...,:2*pairs:2]+work[...,1:2*pairs:2]
  work=torch.cat((combined,work[...,-1:]),-1) if width%2 else combined
 return work/count

def layer_norm_fp32(module,value,*,shifted=False,pairwise=False):
 if value.dtype!=torch.float32 or any(p.dtype!=torch.float32 for p in module.parameters()):
  raise ValueError('This equivalent reduction is strictly FP32')
 dimensions=len(module.normalized_shape);count=math.prod(module.normalized_shape)
 if tuple(value.shape[-dimensions:])!=tuple(module.normalized_shape):raise ValueError('LayerNorm dimensions differ')
 flat=value.reshape(value.shape[:-dimensions]+(count,))
 # Subtracting a row anchor before the mean avoids cancellation for large
 # offsets. It is a translation of the same normalization, with full autograd.
 relative=flat-flat[...,:1] if shifted else flat
 mean=pairwise_mean(relative) if pairwise else relative.mean(-1,keepdim=True)
 centered=relative-mean
 square=centered.square()
 variance=pairwise_mean(square) if pairwise else square.mean(-1,keepdim=True)
 normalized=(centered*torch.rsqrt(variance+module.eps)).reshape_as(value)
 if module.weight is not None:normalized=normalized*module.weight
 if module.bias is not None:normalized=normalized+module.bias
 return normalized

def install(model,kind):
 if kind not in ('two_pass','shifted_two_pass','shifted_pairwise'):raise ValueError('Unknown FP32 reduction')
 originals=[]
 for module in model.modules():
  if isinstance(module,torch.nn.LayerNorm):
   originals.append((module,'forward' in module.__dict__,module.forward))
   def forward(this,value,_kind=kind):
    return layer_norm_fp32(this,value,shifted=_kind.startswith('shifted'),pairwise=_kind.endswith('pairwise'))
   module.forward=types.MethodType(forward,module)
 return originals

def restore(originals):
 for module,had_instance_forward,forward in originals:
  if had_instance_forward:module.forward=forward
  elif 'forward' in module.__dict__:delattr(module,'forward')
