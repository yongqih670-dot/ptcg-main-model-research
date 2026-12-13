import copy,itertools,sys,unittest
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'source'))
from lm.features import Consequences,deficit
from ptcg_lab.public_cg.api import all_card_data,all_attack


def example():
    def pk(cid,serial,units=()):
        return dict(id=cid,serial=serial,energies=list(units),energyCards=[dict(id=1,serial=100+i) for i in range(len(units))],tools=[])
    options=[dict(type=8,area=2,index=0,inPlayArea=4,inPlayIndex=0),dict(type=8,area=2,index=0,inPlayArea=5,inPlayIndex=0)]
    return dict(current=dict(yourIndex=0,energyAttached=False,stadium=[],players=[dict(hand=[dict(id=1),dict(id=1)],active=[pk(96,20,[1])],bench=[pk(150,21)]),dict(active=[pk(678,22)],bench=[])]),select=dict(option=options),logs=[])


class FieldwiseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.f=Consequences({c.cardId:c for c in all_card_data()},{a.attackId:a for a in all_attack()})
    def extract(self,o):return self.f.one(o,o['select']['option'][0],[])
    def test_printed_cost_with_foreign_vanilla_opponent(self):
        v,k,r=self.extract(example())
        np.testing.assert_array_equal(v[2:6],[.25,.125,.125,0]);self.assertEqual(r,'supported')
        self.assertEqual(k[29]+k[30],0);self.assertEqual(k[24:28].sum(),4)
    def test_unknown_ability_does_not_erase_known_fields(self):
        o=example();o['current']['players'][1]['active'][0]['id']=999999
        v,k,r=self.extract(o)
        self.assertEqual(v[0],1);self.assertEqual(k[2],1);self.assertEqual(v[2],.25)
        self.assertEqual(k[3:6].sum(),0);self.assertEqual(k[28],0)
        np.testing.assert_array_equal(k[21:24],[1,1,1]);self.assertTrue(r.startswith('partial_'))
    def test_unknown_hand_card_masks_resource_counts(self):
        o=example();o['current']['players'][0]['hand'][1]['id']=999999
        v,k,r=self.extract(o);self.assertEqual(k[22:24].sum(),0);self.assertEqual(k[3],1)
    def test_wild_growth_nonstacking_and_public_consistency(self):
        o=example();me=o['current']['players'][0]
        for i in range(2):me['bench'].append(dict(id=710,serial=30+i,energies=[],energyCards=[],tools=[]))
        me['active'][0]['energies']=[1,1]
        v,k,r=self.extract(o);np.testing.assert_array_equal(v[2:6],[.125,0,.125,1]);self.assertEqual(v[28],1)
        me['active'][0]['energies']=[1]
        v,k,r=self.extract(o);self.assertEqual(k[2],1);self.assertEqual(k[3],0);self.assertEqual(v[0],1)
    def test_wildcard_before_unknown_and_special_source_disabled(self):
        o=example();o['current']['players'][0]['active'][0]['energies']=[10]
        v,k,r=self.extract(o);self.assertEqual(k[2:21].sum(),0);self.assertEqual(k[21:24].sum(),3)
        o['current']['players'][0]['hand'][0]['id']=19
        v,k,r=self.extract(o);self.assertEqual(k.sum(),0)
    def test_printed_gap_survives_cost_history(self):
        o=example();aid=next(a.attackId for a in self.f.attacks.values() if 'retreat' in a.text.lower())
        o['logs']=[dict(attackId=aid)]
        v,k,r=self.extract(o);self.assertEqual(k[3],1);self.assertEqual(k[29:31].sum(),0)
    def test_alternatives_must_be_legal_same_source(self):
        o=example();o['select']['option']=o['select']['option'][:1]
        v,k,r=self.extract(o);self.assertEqual(k[24:28].sum(),0)
        o['select']['option'].append(dict(type=8,area=2,index=1,inPlayArea=5,inPlayIndex=0))
        v,k,r=self.extract(o);self.assertEqual(k[24:28].sum(),0)
    def test_partial_prefix_unknown_and_m1_exclusion(self):
        o=example();v,k,r=self.f.one(o,o['select']['option'][0],[0]);self.assertEqual(k.sum(),0)
        a,_=self.f.make(o,[],'M1');b,_=self.f.make(o,[],'M2')
        self.assertEqual(a[:,21:28].sum()+a[:,53:60].sum(),0);self.assertGreater(b[:,53:60].sum(),0)
    def test_typed_gap_matches_independent_maximum_matching(self):
        # Exhaustive bipartite matching; each energy can satisfy one slot,
        # including colorless. This oracle does not repeat the Counter formula.
        def matched(cost,energy):
            if not cost:return 0
            best=matched(cost[1:],energy)
            for i,e in enumerate(energy):
                if cost[0]==0 or cost[0]==e:best=max(best,1+matched(cost[1:],energy[:i]+energy[i+1:]))
            return best
        for n in range(4):
            for m in range(4):
                for cost in itertools.product((0,1,3),repeat=n):
                    for energy in itertools.product((1,3),repeat=m):
                        self.assertEqual(deficit(cost,energy),n-matched(cost,energy))

if __name__=='__main__':unittest.main()
