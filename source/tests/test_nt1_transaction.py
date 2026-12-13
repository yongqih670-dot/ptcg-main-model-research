import copy,unittest
import numpy as np
from ptcg_lab import nt1_transaction as transaction
from ptcg_lab.ppo_accounting import update_decisions

def rollout():
 result=[]
 for game,length in enumerate((3,5,2)):
  for index in range(length):
   result.append({'decision_namespace':'NT1-B-engineering','series_id':game//2,'round':game,
    'learner_seat':0,'policy_version':'107','sequence_index':index,'sequence_start':index==0,
    'terminal':index==length-1,'old_logp':-1.,'old_value':0.,'steps':[{'old_full_logp':np.array([-1.,-1.])}]})
 return result

class CompleteGameTransactionTests(unittest.TestCase):
 def test_whole_games_two_epochs_count_each_decision_once(self):
  data=rollout();cursor=transaction.begin(data,np.zeros(10),np.zeros(10),2);seen=[]
  while not cursor['finished']:
   transaction.validate(cursor,10,2,decisions=data);chosen=transaction.next_batch(cursor,2)
   assert len(chosen)>=2
   if cursor['epoch']==0:seen.extend(chosen.tolist())
   transaction.acknowledge(cursor,chosen,{'skipped_for_kl':False},2)
  self.assertEqual(sorted(seen),list(range(10)))
  self.assertEqual(update_decisions({'decisions':10,'steps':cursor['logs']}),10)
 def test_serialized_partial_resume_keeps_same_remaining_whole_game(self):
  data=rollout();cursor=transaction.begin(data,np.zeros(10),np.zeros(10),2)
  first=transaction.next_batch(cursor,2);transaction.acknowledge(cursor,first,{'skipped_for_kl':False},2)
  restored=copy.deepcopy(cursor);transaction.validate(restored,10,2,decisions=data)
  np.testing.assert_array_equal(transaction.next_batch(cursor,2),transaction.next_batch(restored,2))
 def test_midgame_cursor_changed_namespace_and_bad_permutation_rejected(self):
  data=rollout();cursor=transaction.begin(data,np.zeros(10),np.zeros(10),2);transaction.next_batch(cursor,2)
  bad=copy.deepcopy(cursor);bad['offset']=1
  with self.assertRaises(ValueError):transaction.validate(bad,10,2,decisions=data)
  bad=copy.deepcopy(data);bad[0]['decision_namespace']='another-arm'
  with self.assertRaises(ValueError):transaction.validate(cursor,10,2,decisions=bad)
  bad=copy.deepcopy(cursor);bad['permutation'][0],bad['permutation'][1]=bad['permutation'][1],bad['permutation'][0]
  with self.assertRaises(ValueError):transaction.validate(bad,10,2,decisions=data)
 def test_KL_skip_has_no_unique_credit_and_single_long_game_is_unsplit(self):
  data=rollout()[3:8];cursor=transaction.begin(data,np.zeros(5),np.zeros(5),2)
  chosen=transaction.next_batch(cursor,2);self.assertEqual(len(chosen),5)
  transaction.acknowledge(cursor,chosen,{'skipped_for_kl':True},2)
  self.assertEqual(update_decisions({'decisions':5,'steps':cursor['logs']}),0)
