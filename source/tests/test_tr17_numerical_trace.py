import copy,unittest
import numpy as np
import torch
from ptcg_lab.tr17_numerical_trace import selected_trace,norm_on_CPU,max_error,map_tensors

class NumericalSourceTrace(unittest.TestCase):
 def test_joint_selection_trace_locates_complete_decision_without_sampling_or_state_change(self):
  class Policy(torch.nn.Module):
   def __init__(self):super().__init__();self.weight=torch.nn.Parameter(torch.tensor([[.5,1.,-1.]]))
   def forward_step(self,rows,memory=None,*,advance=True):return self.weight,torch.zeros(1,1),memory
  model=Policy();rows=torch.zeros(1,1);lp=torch.distributions.Categorical(logits=model.weight[0].double()).logits.detach().numpy()
  item={'mapping':np.array([[0,1,2]]),'n':2,'target':0,'old_full_logp':lp}
  decisions=[{'steps':[copy.deepcopy(item),copy.deepcopy(item)],'old_logp':float(2*lp[0]+.0002),'series_id':3,'round':1,'sequence_index':0},
   {'steps':[copy.deepcopy(item)],'old_logp':float(lp[0]+.002),'series_id':3,'round':1,'sequence_index':1}]
  before=model.weight.detach().clone();rng=torch.get_rng_state().clone();original=model.forward_step
  record,undo=selected_trace(model,decisions,2)
  try:
   for decision in decisions:
    for j,_ in enumerate(decision['steps']):model.forward_step(rows,advance=j==0)
  finally:undo()
  self.assertEqual(record['calls'],3);self.assertEqual(record['worst']['decision_index'],1)
  self.assertAlmostEqual(record['worst']['selected_error'],.002,places=12)
  self.assertEqual(model.forward_step,original);self.assertTrue(torch.equal(model.weight,before));self.assertTrue(torch.equal(torch.get_rng_state(),rng))

 def test_FP32_CPU_normalization_counterfactual_is_exact_and_reversible(self):
  model=torch.nn.Sequential(torch.nn.LayerNorm(13),torch.nn.Linear(13,2));x=torch.randn(5,13)
  original=model[0].forward;expected=model(x).detach();state=copy.deepcopy(model.state_dict());rng=torch.get_rng_state().clone()
  undo=norm_on_CPU(model)
  try:self.assertTrue(torch.equal(model(x),expected))
  finally:undo()
  self.assertEqual(model[0].forward,original)
  self.assertTrue(all(torch.equal(v,state[k]) for k,v in model.state_dict().items()));self.assertTrue(torch.equal(rng,torch.get_rng_state()))

 def test_layer_evidence_rejects_schema_changes_and_preserves_typed_nested_values(self):
  self.assertEqual(max_error([torch.tensor([True,False])],[torch.tensor([True,False])]),0.)
  with self.assertRaises(ValueError):max_error([torch.zeros(2)],[torch.zeros(3)])
  value={'x':(torch.ones(2,dtype=torch.int64),None),'y':[torch.zeros(1)]};mapped=map_tensors(value,'cpu')
  self.assertEqual(mapped['x'][0].dtype,torch.int64);self.assertIsNone(mapped['x'][1]);self.assertIsInstance(mapped['y'],list)

if __name__=='__main__':unittest.main()
