import copy
import json
from pathlib import Path
import unittest

import numpy as np
import torch

from ptcg_lab.continuous_mainline import validate_training, BASE, ADDITIONAL
from ptcg_lab.rl_core import ppo_step
from tests.test_gradient_diagnostic import TinyActor


class ContinuousContractTests(unittest.TestCase):
    def setUp(self):
        root=Path(__file__).resolve().parents[1]
        self.parent=json.loads((root/'configs/training/tr10_ppo.json').read_bytes())
        self.training=copy.deepcopy(self.parent)
        self.training.update(hypothesis_id='TR11',target_decisions=BASE+ADDITIONAL,
                             decision_milestones=[BASE+8192,BASE+ADDITIONAL])
        self.training['league']['fixed_opponents']=[x for x in self.parent['league']['fixed_opponents'] if x['id']=='ppo']
        self.training['league']['weights']={'fixed_diverse':1.,'historical_learner':0.,'latest_frozen_learner':0.,'weakness_training_opponents':0.}

    def test_exact_finite_new_question_is_admitted(self):
        validate_training(self.training,self.parent)

    def test_old_attempt_cannot_be_renamed_or_given_a_larger_target(self):
        for key,value in [('hypothesis_id','TR10'),('target_decisions',BASE+ADDITIONAL+1)]:
            changed=copy.deepcopy(self.training);changed[key]=value
            with self.assertRaises(ValueError):validate_training(changed,self.parent)

    def test_algorithm_seed_and_milestone_changes_are_rejected(self):
        for change in ['learning_rate','seed','milestone']:
            changed=copy.deepcopy(self.training)
            if change=='learning_rate':changed['ppo']['actor_learning_rate']=3e-5
            elif change=='seed':changed['seed']+=1
            else:changed['decision_milestones']=[BASE+4096,BASE+ADDITIONAL]
            with self.assertRaises(ValueError):validate_training(changed,self.parent)

    def test_training_opponent_versions_and_weights_cannot_drift(self):
        for change in ['weight','opponent']:
            changed=copy.deepcopy(self.training)
            if change=='weight':changed['league']['weights']['fixed_diverse']=.9
            else:changed['league']['fixed_opponents'][0]['files']['model.pt']='0'*64
            with self.assertRaises(ValueError):validate_training(changed,self.parent)

    def test_gradient_observation_preserves_exact_optimizer_update(self):
        torch.manual_seed(3)
        baseline=TinyActor();observed=copy.deepcopy(baseline)
        rows=np.asarray([[1.,0.]],np.float32)
        with torch.no_grad():scores,_=baseline.forward_eval(torch.from_numpy(rows));old=float(scores.log_softmax(-1)[0,0])
        fixture=[{'steps':[{'rows':rows,'mapping':np.asarray([[0,1,2]]),'n':2,'target':0}],
                  'old_logp':old,'old_value':.5,'reward':1.,'terminal':True}]
        states=[]
        for model,enabled in [(baseline,False),(observed,True)]:
            optimizer=torch.optim.Adam(model.parameters(),lr=.001)
            before=torch.get_rng_state().clone()
            metrics=ppo_step(model,optimizer,fixture,np.asarray([1.],np.float32),np.asarray([1.],np.float32),2,
                normalize_advantages=False,record_gradient_components=enabled)
            self.assertTrue(torch.equal(before,torch.get_rng_state()))
            states.append((copy.deepcopy(model.state_dict()),optimizer.state_dict()))
            if enabled:self.assertGreater(metrics['policy_gradient_l2'],0)
        for key,value in states[0][0].items():self.assertTrue(torch.equal(value,states[1][0][key]))
        for key,value in states[0][1]['state'].items():
            for name,slot in value.items():self.assertTrue(torch.equal(slot,states[1][1]['state'][key][name]))


if __name__=='__main__':unittest.main()
