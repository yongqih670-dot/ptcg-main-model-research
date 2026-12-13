import copy
import unittest
from ptcg_lab.io import read_json
from ptcg_lab.fresh_experiment import validate_single_change


class EntropyOnlyTrainingTests(unittest.TestCase):
    def setUp(self):
        self.reference=read_json('configs/training/tr02_ppo.json')
        self.config=copy.deepcopy(self.reference)
        self.config.update(hypothesis_id='TR06',primary_change='entropy only')
        self.config['ppo']['entropy_coefficient']=.001
    def test_exact_single_entropy_change_retains_full_actor_and_other_settings(self):
        self.assertEqual(validate_single_change(self.config,self.reference),'TR06')
        self.assertEqual(self.config['parent_model_sha256'],self.reference['parent_model_sha256'])
    def test_other_learning_or_budget_or_parent_changes_are_rejected(self):
        for section,key,value in [('ppo','critic_updates_shared_trunk',False),('ppo','gae_lambda',.99),
                                   ('ppo','entropy_coefficient',.002),(None,'target_decisions',8192),
                                   (None,'parent_model_sha256','0'*64)]:
            c=copy.deepcopy(self.config);(c[section] if section else c)[key]=value
            with self.assertRaises(ValueError):validate_single_change(c,self.reference)
    def test_original_closed_TR05_configuration_remains_distinct(self):
        c=copy.deepcopy(self.reference);c['hypothesis_id']='TR05';c['ppo']['critic_updates_shared_trunk']=False
        self.assertEqual(validate_single_change(c,self.reference),'TR05')
