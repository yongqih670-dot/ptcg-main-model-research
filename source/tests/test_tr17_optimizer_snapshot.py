import copy,hashlib,io,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import torch
from ptcg_lab.framework_v2_training import semantic_digest
from ptcg_lab.tr17_gpu_checks import capture,cpu
from ptcg_lab.tr17_rl_core import rng_state

class ImmutableOptimizerSnapshot(unittest.TestCase):
 def test_repeated_reference_replays_cannot_mutate_CPU_Adam_steps_or_moments(self):
  model=torch.nn.Linear(2,1);optimizer=torch.optim.Adam(model.parameters(),lr=1e-4)
  def update():
   optimizer.zero_grad(set_to_none=True);model(torch.ones(1,2)).square().sum().backward();optimizer.step()
  update();before=semantic_digest({'model':model.state_dict(),'optimizer':optimizer.state_dict(),'rng':rng_state()})
  initial_steps=[state['step'].clone() for state in optimizer.state.values()]
  def replay(m,opt,decisions,partial,settings,stop,**kwargs):
   update()
   return {'model':cpu(m.state_dict()),'optimizer':cpu(opt.state_dict()),'rng':cpu(rng_state()),'partial':copy.deepcopy(partial)}
  def put(writer,maximum,kind):
   buffer=io.BytesIO();writer(buffer);data=buffer.getvalue()
   return {'path':'objects/data-'+hashlib.sha256(data).hexdigest()+'.bin','sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data)}
  with tempfile.TemporaryDirectory() as tmp,patch('ptcg_lab.tr17_gpu_checks.step',side_effect=replay):
   capture(model,optimizer,[],{'epoch':0,'offset':0},SimpleNamespace(b=SimpleNamespace(STOP=63)),
    {'TR17_arm':'A','ppo':{}},Path(tmp),SimpleNamespace(objects=SimpleNamespace(put=put)),None)
  after=semantic_digest({'model':model.state_dict(),'optimizer':optimizer.state_dict(),'rng':rng_state()})
  self.assertEqual(before,after)
  for expected,state in zip(initial_steps,optimizer.state.values()):self.assertTrue(torch.equal(state['step'],expected))

if __name__=='__main__':unittest.main()
