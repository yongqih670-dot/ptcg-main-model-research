import copy,unittest
from types import SimpleNamespace
import numpy as np
from ptcg_lab import nt1_tactics as tactics

def fixture():
 cards,attacks=tactics.tables()
 attacker=next(c for c in cards.values() if 120 in c['attacks'])
 enemy=next(c for c in cards.values() if c['attacks'] and not c['skills'] and c['weakness']!=attacker['energyType'] and c['resistance']!=attacker['energyType'])
 def pokemon(card,serial,energies):return {'id':card['cardId'],'serial':serial,'energies':energies,'energyCards':[{'id':1} for _ in energies],'tools':[],'hp':100}
 own=pokemon(attacker,1,[1,1,1]);other=pokemon(enemy,2,[2,2])
 def player(pk):return {'active':[pk],'bench':[None]*8,'prize':[0]*6,'asleep':False,'paralyzed':False,'confused':False}
 current={'players':[player(own),player(other)],'stadium':[],'turn':5,'yourIndex':0}
 fx=SimpleNamespace(serial_fx={},dmg_boost=[[],[]]);tracker=SimpleNamespace(effects=fx)
 return {'current':current,'select':{'option':[{'attackId':120}]}},tracker

class TacticalRules(unittest.TestCase):
 def test_effective_energies_not_attached_card_count_and_not_redoubled(self):
  obs,tr=fixture();cur=obs['current'];own=cur['players'][0]['active'][0];target=cur['players'][1]['active'][0]
  own['energyCards']=[{'id':1}];result=tactics.attack_result(cur,tr,0,own,120,target,legal=True)
  self.assertEqual(result['exact'],1);self.assertEqual(result['damage_300']*300,180)
  self.assertEqual(result['attached_cards_8'],1/8);self.assertEqual(result['ko_if_resolved'],1)
 def test_syrup_counts_all_public_effective_grass_units(self):
  obs,tr=fixture();cur=obs['current'];cards,_=tactics.tables();card=next(c for c in cards.values() if 195 in c['attacks'])
  own=cur['players'][0]['active'][0];own['id']=card['cardId'];own['energies']=[1,1,0]
  bench=copy.deepcopy(own);bench['serial']=3;bench['energies']=[1,1,1,1];cur['players'][0]['bench'][0]=bench
  target=cur['players'][1]['active'][0];result=tactics.attack_result(cur,tr,0,own,195,target)
  expected=30+6*30;target_card=cards[target['id']]
  if target_card['weakness']==card['energyType']:expected*=2
  if target_card['resistance']==card['energyType']:expected-=30
  self.assertEqual(result['exact'],1);self.assertAlmostEqual(result['damage_300']*300,expected)
 def test_modifier_order_resistance_and_prevention(self):
  self.assertEqual(tactics.resolve_damage(30,dealt=20,weak=True,resist=True,taken=-10),60)
  self.assertEqual(tactics.resolve_damage(30,dealt=-50,weak=True,taken=50),0)
  self.assertEqual(tactics.resolve_damage(100,prevent=True),0)
 def test_exact_public_reduction_and_unparsed_threshold_unknown(self):
  obs,tr=fixture();a=obs['current']['players'][0]['active'][0];b=obs['current']['players'][1]['active'][0]
  tr.effects.serial_fx[b['serial']]=[{'from':4,'to':6,'soft':False,'rec':{'effect_class':'REDUCE_DAMAGE_TAKEN','condition':'NONE','magnitude':30,'clause_text':"During your opponent’s next turn, this Pokémon takes 30 less damage from attacks (after applying Weakness and Resistance)."}}]
  self.assertEqual(tactics.public_modifiers(tr,a,b,0,5),(0,-30,False,True))
  tr.effects.serial_fx[b['serial']][0]['rec'].update(effect_class='PREVENT_DAMAGE',magnitude=60,clause_text="During your opponent’s next turn, prevent all damage done to this Pokémon by attacks if that damage is 60 or less.")
  self.assertFalse(tactics.public_modifiers(tr,a,b,0,5)[3])
 def test_known_coin_shield_and_expiry(self):
  obs,tr=fixture();a=obs['current']['players'][0]['active'][0];b=obs['current']['players'][1]['active'][0]
  tr.effects.serial_fx[b['serial']]=[{'from':4,'to':6,'soft':False,'rec':{'effect_class':'PREVENT_DAMAGE','condition':'COIN_HEADS','magnitude':None,'clause_text':"If heads, during your opponent’s next turn, prevent all damage done to this Pokémon by attacks."}}]
  self.assertEqual(tactics.public_modifiers(tr,a,b,0,5),(0,0,True,True));self.assertEqual(tactics.public_modifiers(tr,a,b,0,7),(0,0,False,True))
 def test_unknown_effects_and_attachments_are_masked(self):
  obs,tr=fixture();cur=obs['current'];a=cur['players'][0]['active'][0];b=cur['players'][1]['active'][0]
  self.assertEqual(tactics.attack_result(cur,None,0,a,120,b)['exact'],0)
  a['tools']=[{'id':999}];self.assertEqual(tactics.attack_result(cur,tr,0,a,120,b)['exact'],0)
 def test_zero_arm_masks_stop_and_padding_are_zero(self):
  obs,tr=fixture();state,options=tactics.encode_tactics(obs,tr,np.array([0,1,-1,-1]),'zero')
  self.assertFalse(state.any());self.assertFalse(options.any())
  state,options=tactics.encode_tactics(obs,tr,np.array([0,1,-1,-1]),'public');options=options.reshape(4,-1)
  self.assertTrue(state.any());self.assertTrue(options[0].any());self.assertFalse(options[1:].any())
 def test_hidden_fields_cannot_affect_tactics(self):
  obs,tr=fixture();mapping=np.array([0,1,-1]);expected=tactics.encode_tactics(obs,tr,mapping,'public')
  poison=copy.deepcopy(obs);poison.update(oracle={'hand':[123456]},visualize={'winner':1},search_begin_input={'deck':[999]})
  for p in poison['current']['players']:p.update(hand=[{'id':98765}],deck=[{'id':98765}])
  actual=tactics.encode_tactics(poison,tr,mapping,'public')
  for a,b in zip(expected,actual):np.testing.assert_array_equal(a,b)
 def test_energy_cost_rainbow_and_rocket(self):
  self.assertEqual(tactics.energy_deficit([1,1,0],[1,10,2]),0)
  self.assertEqual(tactics.energy_deficit([5,7,0],[11,11,1]),0)
  self.assertGreater(tactics.energy_deficit([1],[11]),0)
 def test_absent_opposing_active_does_not_label_first_bench_as_active(self):
  obs,tr=fixture();enemy=obs['current']['players'][1];enemy['bench'][0]=enemy['active'][0];enemy['active'][0]=None
  state,_=tactics.encode_tactics(obs,tr,np.array([0,1]),'public')
  self.assertFalse(state.reshape(2,tactics.BOARD,tactics.ATTACKS,tactics.WIDTH)[0].any())

if __name__=='__main__':unittest.main()
