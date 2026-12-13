import copy,unittest
import torch
from torch import nn
from torch.nn import functional as F
from torch.nn.attention import sdpa_kernel,SDPBackend
from ptcg_lab.tr17_reference_core import functional_CPU_core,install,CPU_buffers

class Base(nn.Module):
 def __init__(self):
  super().__init__();self.linear=nn.Linear(8,24);self.norm=nn.LayerNorm(8);self.proj=nn.Linear(8,3)
  self.register_buffer('constant',torch.randn(8))
 def _core(self,x):
  q,k,v=self.linear(self.norm(x+self.constant)).chunk(3,-1)
  y=F.scaled_dot_product_attention(q[:,None],k[:,None],v[:,None])[:,0]
  return {'logits':self.proj(y),'hidden':y}

class ReferenceCore(unittest.TestCase):
 def test_original_CPU_forward_is_bitwise_unchanged_and_state_RNG_not_mutated(self):
  base=Base();x=torch.randn(2,5,8);expected=base._core(x);state=copy.deepcopy(base.state_dict());rng=torch.get_rng_state().clone()
  install(base);actual=base._core(x)
  for key in expected:self.assertTrue(torch.equal(expected[key],actual[key]))
  self.assertTrue(all(torch.equal(v,state[k]) for k,v in base.state_dict().items()));self.assertTrue(torch.equal(rng,torch.get_rng_state()))

 def test_functional_copies_preserve_original_parameter_and_input_gradients(self):
  base=Base();other=copy.deepcopy(base);x=torch.randn(2,5,8,requires_grad=True);z=x.detach().clone().requires_grad_()
  expected=base._core(x)
  # Simulate the CUDA wrapper's outer MATH scope: reference CPU must restore
  # the original default backend inside its own calculation, then restore it.
  with sdpa_kernel(SDPBackend.MATH):
   actual=functional_CPU_core(other,z)
   self.assertFalse(torch.backends.cuda.flash_sdp_enabled())
  for key in expected:self.assertTrue(torch.equal(expected[key],actual[key]))
  expected['logits'].square().sum().backward();actual['logits'].square().sum().backward()
  self.assertTrue(torch.equal(x.grad,z.grad))
  for p,q in zip(base.parameters(),other.parameters()):
   self.assertIsNotNone(q.grad);self.assertTrue(torch.equal(p.grad,q.grad))

 def test_no_learned_parameter_cache_and_buffer_version_invalidation(self):
  base=Base();x=torch.randn(1,4,8)
  first=functional_CPU_core(base,x)['logits'].detach();old_buffers=CPU_buffers(base)
  with torch.no_grad():base.linear.weight.add_(.01);base.constant.add_(.5)
  second=functional_CPU_core(base,x)['logits'].detach();expected=base._core(x)['logits'].detach()
  self.assertFalse(torch.equal(first,second));self.assertTrue(torch.equal(second,expected));self.assertIsNot(CPU_buffers(base),old_buffers)
  state=copy.deepcopy(base.state_dict())
  for value in state.values():
   if value.is_floating_point():value.add_(.01)
  base.load_state_dict(state);self.assertTrue(torch.equal(functional_CPU_core(base,x)['logits'],base._core(x)['logits']))

 def test_functional_core_rejects_precision_changes_and_restores_frozen_cache(self):
  base=Base();base._frozen_tables=('sentinel',);x=torch.randn(1,4,8)
  functional_CPU_core(base,x);self.assertEqual(base._frozen_tables,('sentinel',))
  with self.assertRaises(ValueError):functional_CPU_core(base,x.double())

if __name__=='__main__':unittest.main()
