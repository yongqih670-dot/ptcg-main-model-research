import copy
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch
import torch
from ptcg_lab.tr17_fp32_norm import install_gpu_path
from ptcg_lab.tr17_policy_extensions import ZoneMemoryPolicy


class BNumericPath(unittest.TestCase):
 def test_CPU_outputs_gradients_state_and_RNG_remain_exact(self):
  original=torch.nn.Sequential(torch.nn.Linear(9,17),torch.nn.LayerNorm(17),torch.nn.GELU(),torch.nn.Linear(17,3))
  candidate=copy.deepcopy(original)
  rng=torch.get_rng_state().clone();before={k:v.clone() for k,v in candidate.state_dict().items()}
  install_gpu_path(candidate)
  self.assertTrue(torch.equal(torch.get_rng_state(),rng))
  self.assertTrue(all(torch.equal(v,before[k]) for k,v in candidate.state_dict().items()))
  x=torch.randn(4,9,requires_grad=True);y=x.detach().clone().requires_grad_()
  a=original(x);b=candidate(y);self.assertTrue(torch.equal(a,b))
  a.square().sum().backward();b.square().sum().backward()
  self.assertTrue(torch.equal(x.grad,y.grad))
  for p,q in zip(original.parameters(),candidate.parameters()):self.assertTrue(torch.equal(p.grad,q.grad))

 def test_CPU_replica_deepcopy_binds_its_own_norm_parameters(self):
  model=torch.nn.LayerNorm(13);install_gpu_path(model);replica=copy.deepcopy(model)
  with torch.no_grad():replica.weight.add_(2);replica.bias.sub_(1)
  x=torch.randn(3,13)
  expected=torch.nn.functional.layer_norm(x,replica.normalized_shape,replica.weight,replica.bias,replica.eps)
  self.assertTrue(torch.equal(replica(x),expected));self.assertFalse(torch.equal(replica(x),model(x)))

 def test_CPU_and_CUDA_wrappers_dispatch_same_body_with_only_CUDA_math_scope(self):
  body=Mock(return_value=('scores','value','memory'));owner=SimpleNamespace(_forward_step=body)
  with patch('torch.nn.attention.sdpa_kernel') as scope,patch('ptcg_lab.tr17_fp32_norm.configure_gpu_path') as configure:
   rows=torch.zeros(1,3)
   self.assertEqual(ZoneMemoryPolicy.forward_step(owner,rows,'old',advance=False),body.return_value)
   scope.assert_not_called();configure.assert_not_called()
   body.assert_called_once_with(rows,'old',advance=False);body.reset_mock()
   fake_cuda=SimpleNamespace(is_cuda=True)
   self.assertEqual(ZoneMemoryPolicy.forward_step(owner,fake_cuda,'old',advance=True),body.return_value)
   from torch.nn.attention import SDPBackend
   scope.assert_called_once_with(SDPBackend.MATH);configure.assert_called_once_with()
   body.assert_called_once_with(fake_cuda,'old',advance=True)


if __name__=='__main__':unittest.main()
