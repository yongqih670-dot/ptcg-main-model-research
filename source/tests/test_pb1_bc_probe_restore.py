"""Real CPU Adam buffers expose the alias also present in CUDA Adam's step."""
import copy
import io
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import torch
from ptcg_lab.pb1_bc_repeatability import capture,complete_before
from ptcg_lab.framework_v2_training import semantic_digest
from ptcg_lab.io import read_json


class WarmProbeRestore(unittest.TestCase):
    def test_two_actual_Adam_steps_cannot_mutate_original_snapshot_or_committed_state(self):
        model=torch.nn.Linear(2,1).eval()
        optimizer=torch.optim.Adam(model.parameters(),lr=1e-5)
        x=torch.tensor([[.25,.75]])
        def advance(model,optimizer,state,*unused):
            optimizer.zero_grad(set_to_none=True)
            model(x).sum().backward()
            optimizer.step()
            return complete_before(model,optimizer,{'positive_optimizer_steps':state['positive_optimizer_steps']+1})
        state={'positive_optimizer_steps':0}
        advance(model,optimizer,state)
        state={'positive_optimizer_steps':1}
        original=complete_before(model,optimizer,state)
        digest=semantic_digest(original)
        payloads=[]
        class Objects:
            def put(self,serialize,*args):
                stream=io.BytesIO();serialize(stream);payloads.append(stream.getvalue())
                return {'path':'objects/data-'+'0'*64+'.bin','sha256':'0'*64,'bytes':len(payloads[-1])}
        class Outbox:
            def queue(self,*args):pass
        with tempfile.TemporaryDirectory() as tmp,patch('ptcg_lab.pb1_bc_repeatability.next_step',side_effect=advance):
            capture(model,optimizer,state,[],None,{'PB1_native_acceptance':True,'PB1_arm':'BC',
                'BC_profiled_maximum_batch_seconds':1},Path(tmp),SimpleNamespace(objects=Objects()),Outbox())
            reference=read_json(Path(tmp)/'PB1-BC-next-step-reference.json')
            self.assertEqual(reference['before_full_state_semantic_sha256'],digest)
            self.assertEqual(reference['warm_repeatability_max_abs'],0.)
        self.assertEqual(semantic_digest(complete_before(model,optimizer,state)),digest)
        self.assertEqual(semantic_digest(original),digest)
        self.assertEqual({float(row['step']) for row in optimizer.state_dict()['state'].values()},{1.})
        self.assertTrue(payloads)
        next_value=torch.load(io.BytesIO(payloads[0]),weights_only=False)
        self.assertEqual({float(row['step']) for row in next_value['optimizer']['state'].values()},{2.})

    def test_original_direct_load_alias_reproduces_counter_corruption(self):
        p=torch.nn.Parameter(torch.tensor([1.]))
        optimizer=torch.optim.Adam([p],lr=1e-5)
        p.grad=torch.ones_like(p);optimizer.step()
        frozen=copy.deepcopy(optimizer.state_dict())
        optimizer.load_state_dict(frozen)
        p.grad=torch.ones_like(p);optimizer.step()
        self.assertEqual(float(next(iter(frozen['state'].values()))['step']),2.)


if __name__=='__main__':unittest.main()
