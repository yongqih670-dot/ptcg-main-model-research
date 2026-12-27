import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from ptcg_lab.opponent_pressure import advise, attach
from ptcg_lab.opponent_league import load_league, DECK5


def view(options, hand, count=1, bench=None, turn=2):
    charged = dict(id=121, hp=200, energyCards=[{'id': 2},{'id': 5}])
    pl = dict(active=[dict(id=861,hp=300)], bench=bench or [], hand=[{'id':x} for x in hand])
    foe = dict(active=[], bench=[charged])
    return dict(current=dict(turn=turn,yourIndex=0,players=[pl,foe]),select=dict(option=options,context=0,maxCount=count,minCount=1))


class Rules(unittest.TestCase):
    def test_visible_target(self):
        v=view([dict(type=13,attackId=1226),dict(type=7,index=0)],[1182])
        self.assertEqual(advise(v,[0],'counter'),([1],'boss'))
        self.assertEqual(advise(v,[1],'front'),([0],'attack_now'))
        v['current']['players'][1]['bench'][0]['energyCards'].pop()
        self.assertEqual(advise(v,[0],'counter'),([0],None))

    def test_single_advance(self):
        class Actor:
            identity={}
            calls=0
            def choose(self,obs):
                self.calls+=1
                return [0]
        v=view([dict(type=14),dict(type=7,index=0)],[1387])
        x=attach(Actor(),'setup')
        self.assertEqual(x.choose(v),[1])
        self.assertEqual(x.calls,1)
        with self.assertRaises(ValueError):attach(x,'setup')
        v['current']['turn']=7
        self.assertEqual(x.choose(v),[0])

    def test_omit_multiselect(self):
        v=view([dict(type=13),dict(type=7,index=0)],[1182],count=2)
        self.assertEqual(advise(v,[0],'counter'),([0],None))

    def test_bad_manifest(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'agents/learned/op1-league-v1'
            p.mkdir(parents=True)
            (p/'manifest.json').write_text(json.dumps({'format':'OP1-v1','ordinary':'TRAIN_LEAGUE.json','sha256':{'TRAIN_LEAGUE.json':'wrong'}}))
            (p/'TRAIN_LEAGUE.json').write_text('{}')
            with self.assertRaisesRegex(ValueError,'Protocol mismatch'):load_league(t)
