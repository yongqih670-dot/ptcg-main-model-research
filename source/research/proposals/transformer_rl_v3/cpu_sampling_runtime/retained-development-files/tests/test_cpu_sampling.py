from pathlib import Path
import unittest
import torch
from ptcg_lab.rl_core import load_full_actor
from ptcg_lab.rl_sampling import cpu_replica


class FrozenCPUSampling(unittest.TestCase):
    def test_full_actual_actor_copy_preserves_RNG_and_independent_parameters(self):
        torch.set_num_threads(2)
        bundle=Path(__file__).resolve().parents[1]/'agents/frozen/ppo-zero-anchor'
        learner,_,_=load_full_actor(bundle,'959b220daf6777f45ad5d6aa14c35d3274bf3958ed502c7551679453e5f4aaea','cpu')
        before=torch.get_rng_state().clone();replica=cpu_replica(learner)
        self.assertTrue(torch.equal(torch.get_rng_state(),before))
        self.assertEqual(len(replica.state_dict()),127)
        self.assertTrue(all(p.device.type=='cpu' and not p.requires_grad for p in replica.parameters()))
        self.assertTrue(any(p.requires_grad for p in learner.parameters()))
        key=next(k for k,v in learner.state_dict().items() if v.is_floating_point())
        with torch.no_grad():learner.state_dict()[key].add_(1)
        self.assertFalse(torch.equal(learner.state_dict()[key],replica.state_dict()[key]))
