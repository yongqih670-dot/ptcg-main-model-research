from pathlib import Path
import tempfile
import unittest
import torch
from unittest.mock import patch
from ptcg_lab.rl_core import load_full_actor
from ptcg_lab.rl_sampling import cpu_replica,CPUActorRNG
from ptcg_lab.io import atomic_json,sha256


class FrozenCPUSampling(unittest.TestCase):
    def test_dedicated_stream_replays_despite_opponent_initialization(self):
        model=torch.nn.Linear(2,2);initial=torch.Generator().manual_seed(197).get_state();stream=CPUActorRNG(initial)
        def choose(*args,**kwargs):return torch.multinomial(torch.tensor([.1,.3,.6]),1).tolist(),{'draw':float(torch.rand(1))}
        with patch('ptcg_lab.rl_core.choose_decision',side_effect=choose):
            stream.choose(model,None,None,None,0)
            saved=stream.state();expected=stream.choose(model,None,None,None,0)
            torch.manual_seed(91);torch.randn(1000)
            global_before=torch.get_rng_state().clone();restored=CPUActorRNG(saved)
            self.assertEqual(restored.choose(model,None,None,None,0),expected)
            self.assertTrue(torch.equal(global_before,torch.get_rng_state()))
            self.assertTrue(torch.equal(stream.state(),restored.state()))

    def test_production_journal_returns_last_complete_CPU_stream(self):
        from ptcg_lab.rl_resume import resume_journal
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);(root/'rollouts').mkdir();(root/'series').mkdir()
            state=torch.Generator().manual_seed(2026).get_state();shard='rollouts/v0003-s000000.pt'
            summary={'statuses':['DONE','DONE'],'series_id':0,'policy_version':'3','learner_seat':0,'rewards':[1,-1],
                     'assignment':{'fixed':False,'opponent_id':'frozen-check'},'rounds':2}
            torch.save({'decisions':[],'series_id':0,'policy_version':3,'summary':summary,'rng_after':{'probe':'CPU'},'cpu_sampler_rng_after':state},root/shard)
            atomic_json(root/'series/000000.json',{**summary,'trajectory_path':shard,'trajectory_sha256':sha256(root/shard)})
            restored=resume_journal(root,{'version':3,'trained_decisions':0,'next_series_id':0})
            self.assertEqual(restored['next_series_id'],1)
            self.assertTrue(torch.equal(restored['cpu_sampler_rng_after'],state))

    def test_full_actual_actor_copy_preserves_RNG_and_independent_parameters(self):
        torch.set_num_threads(2)
        import ptcg_lab
        bundle=Path(ptcg_lab.__file__).resolve().parents[1]/'agents/frozen/ppo-zero-anchor'
        learner,_,_=load_full_actor(bundle,'959b220daf6777f45ad5d6aa14c35d3274bf3958ed502c7551679453e5f4aaea','cpu')
        before=torch.get_rng_state().clone();replica=cpu_replica(learner)
        self.assertTrue(torch.equal(torch.get_rng_state(),before))
        self.assertEqual(len(replica.state_dict()),127)
        self.assertTrue(all(p.device.type=='cpu' and not p.requires_grad for p in replica.parameters()))
        self.assertTrue(any(p.requires_grad for p in learner.parameters()))
        key=next(k for k,v in learner.state_dict().items() if v.is_floating_point())
        with torch.no_grad():learner.state_dict()[key].add_(1)
        self.assertFalse(torch.equal(learner.state_dict()[key],replica.state_dict()[key]))
