"""Public-rule counterexamples and unchanged-input forward difference checks."""
import copy,importlib.util,json,pathlib,runpy,sys,unittest
import numpy as np
root=pathlib.Path.cwd();sys.path.insert(0,str(root))
base=pathlib.Path(__file__).resolve().parent
old_spec=importlib.util.spec_from_file_location('nt1_public_effects_original',base/'baseline/nt1_tactics.py')
original=importlib.util.module_from_spec(old_spec);old_spec.loader.exec_module(original)
spec=importlib.util.spec_from_file_location('nt1_public_effects_candidate',base/'candidate/nt1_tactics.py')
candidate=importlib.util.module_from_spec(spec);spec.loader.exec_module(candidate)
old_fixture=runpy.run_path(str(root/'tests/test_nt1_tactics.py'))['fixture']

def fixture():
 obs,tr=old_fixture();tr.effects.supporter_now=[0,0];tr.effects.supporter_prev=[0,0];tr.effects.last_attack=[(0,None),(0,None)]
 for player in obs['current']['players']:player['discard']=[]
 tr._last_obs=obs
 return obs,tr

def attack(obs,tr,aid=120):
 cur=obs['current'];return candidate.attack_result(cur,tr,0,cur['players'][0]['active'][0],aid,cur['players'][1]['active'][0],legal=True)

class Difference(unittest.TestCase):
 def test_briar_two_prize_ex_is_never_claimed_exact_without_the_bonus(self):
  obs,tr=fixture();cur=obs['current'];a=cur['players'][0]['active'][0];a.update(id=121,energies=[2,5]);cur['players'][1]['active'][0]['hp']=10
  cur['players'][0]['prize']=[None]*3;cur['players'][1]['prize']=[None]*2;tr.effects.supporter_now=[1201,0]
  row=attack(obs,tr,153);self.assertEqual(row['exact'],1);self.assertEqual(row['ko_if_resolved'],1)
  self.assertEqual([row[k] for k in ('prize_known','prizes_3','wins_prizes')],[0,0,0])
 def test_anthea_boost_also_cannot_be_assumed_absent(self):
  obs,tr=fixture();tr.effects.supporter_now[0]=1234;self.assertEqual(attack(obs,tr)['prize_known'],0)
 def test_briar_expires_at_turn_end(self):
  obs,tr=fixture();tr.effects.supporter_prev[0]=1201;row=attack(obs,tr);self.assertEqual(row['prize_known'],1)
 def test_unknown_tracker_prize_history_is_masked(self):
  obs,tr=fixture();del tr.effects.supporter_now;self.assertEqual(attack(obs,tr)['prize_known'],0)
 def test_unknown_prize_is_null_in_native_diagnostics_after_installation(self):
  from ptcg_lab.nt1_damage_audit import PublicDamageAudit
  obs,tr=fixture();obs['current']['round']=1;tr.effects.supporter_now[0]=1201
  audit=PublicDamageAudit();audit.expect(obs,tr,[0])
  self.assertFalse(audit.pending['prize_known']);self.assertIsNone(audit.pending['predicted_prizes'])
 def test_acerola_dropped_chosen_target_shield_cannot_be_absent_by_default(self):
  obs,tr=fixture();tr.effects.supporter_prev[1]=1228;self.assertEqual(attack(obs,tr)['exact'],0)
 def test_iron_defender_untracked_global_shield_is_conservatively_unknown(self):
  obs,tr=fixture();obs['current']['players'][1]['discard']=[{'id':1140}];self.assertEqual(attack(obs,tr)['exact'],0)
 def test_resolving_effect_before_discard_is_also_unknown(self):
  obs,tr=fixture();obs['select']['effect']={'id':1140};self.assertEqual(attack(obs,tr)['exact'],0)
 def test_public_play_log_covers_a_card_in_limbo(self):
  obs,tr=fixture();obs['logs']=[{'type':10,'cardId':1140,'playerIndex':1}];self.assertEqual(attack(obs,tr)['exact'],0)
 def test_drum_beating_dropped_cost_modifier_is_not_claimed_affordable(self):
  obs,tr=fixture();tr.effects.last_attack[1]=(112,2);row=attack(obs,tr)
  self.assertEqual(row['exact'],1);self.assertEqual(row['energy_known'],0);self.assertEqual(row['affordable'],0)
 def test_unaffected_public_inputs_match_original_bit_for_bit(self):
  obs,tr=fixture();mapping=np.array([0,1,-1,-1]);a=original.encode_tactics(obs,tr,mapping,'public');b=candidate.encode_tactics(obs,tr,mapping,'public')
  for left,right in zip(a,b):np.testing.assert_array_equal(left,right)
 def test_D0_remains_all_zero_with_an_unknown_public_effect(self):
  obs,tr=fixture();obs['current']['players'][1]['discard']=[{'id':1140}]
  for values in candidate.encode_tactics(obs,tr,np.array([0,1,-1]),'zero'):self.assertFalse(values.any())
 def test_hidden_poison_cannot_create_or_remove_a_public_mask(self):
  obs,tr=fixture();expected=candidate.encode_tactics(obs,tr,np.array([0,1]),'public')
  obs.update(oracle={'discard':[1140]},visualize={'supporter':1201},search_begin_input={'effect':1228})
  for player in obs['current']['players']:player.update(hand=[{'id':1140}],deck=[{'id':1228}])
  for left,right in zip(expected,candidate.encode_tactics(obs,tr,np.array([0,1]),'public')):np.testing.assert_array_equal(left,right)

if __name__=='__main__':unittest.main()
