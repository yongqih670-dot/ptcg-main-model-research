import unittest
import torch
from ptcg_lab.tr17_fp32_norm import layer_norm_fp32,install,restore

class FP32Normalization(unittest.TestCase):
 def test_same_equation_forward_gradient_and_dtype(self):
  torch.manual_seed(314)
  for shape in ((17,),(256,),(4,8)):
   for shifted,pairwise in ((False,False),(True,False),(True,True)):
    with self.subTest(shape=shape,shifted=shifted,pairwise=pairwise):
     layer=torch.nn.LayerNorm(shape)
     source=torch.randn((3,)+shape,requires_grad=True)
     objective=torch.randn_like(source)
     before=torch.get_rng_state().clone()
     actual=layer_norm_fp32(layer,source,shifted=shifted,pairwise=pairwise)
     reference=layer(source)
     self.assertEqual(actual.dtype,torch.float32)
     self.assertLess(float((actual-reference).detach().abs().max()),2e-6)
     left=torch.autograd.grad((actual*objective).sum(),(source,layer.weight,layer.bias),retain_graph=True)
     right=torch.autograd.grad((reference*objective).sum(),(source,layer.weight,layer.bias))
     for a,b in zip(left,right):self.assertLess(float((a-b).abs().max()),8e-6)
     self.assertTrue(torch.equal(before,torch.get_rng_state()))
 def test_shifted_fp32_handles_large_offsets_and_constant_rows(self):
  layer=torch.nn.LayerNorm(17)
  source=torch.arange(51,dtype=torch.float32).reshape(3,17)/16+65536
  source[0]=65536
  expected=torch.nn.functional.layer_norm(source.double(),(17,),layer.weight.double(),layer.bias.double(),layer.eps).float()
  for pairwise in (False,True):
   actual=layer_norm_fp32(layer,source,shifted=True,pairwise=pairwise)
   self.assertTrue(torch.isfinite(actual).all())
   self.assertLess(float((actual-expected).detach().abs().max()),2e-6)
 def test_hook_is_local_reversible_and_does_not_change_state(self):
  model=torch.nn.Sequential(torch.nn.Linear(17,17),torch.nn.LayerNorm(17))
  source=torch.randn(3,17);old=model(source).detach();state={k:v.clone() for k,v in model.state_dict().items()}
  hooks=install(model,'shifted_pairwise');model(source);restore(hooks)
  self.assertTrue(torch.equal(old,model(source)))
  self.assertTrue(all(torch.equal(v,model.state_dict()[k]) for k,v in state.items()))
  self.assertNotIn('forward',model[1].__dict__)
 def test_rejects_non_fp32_inputs(self):
  with self.assertRaises(ValueError):layer_norm_fp32(torch.nn.LayerNorm(17),torch.zeros(2,17,dtype=torch.float64))

if __name__=='__main__':unittest.main()
