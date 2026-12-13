"""Greedy no-search deployment of an endpoint PF1 residual policy."""
from pathlib import Path
import torch
from .agents import ProtocolAgent
from .io import read_json,sha256
from .pf1_features import PredictionFeatures
from .pf1_policy import fresh_head
from .replay_data import actor_observation
from .tr17_rl_core import choose_decision


class PredictionActionAgent(ProtocolAgent):
    def __init__(self,spec,seat,seed):
        root=Path(__file__).resolve().parents[1];self.spec=spec
        for ref in (spec['protocol'],spec['feature_schema'],spec['head']):assert sha256(root/ref['path'])==ref['sha256']
        protocol=read_json(root/spec['protocol']['path']);schema=read_json(root/spec['feature_schema']['path'])
        deck=list(map(int,(root/protocol['D_bundle']/'deck.csv').read_text(encoding='utf-8-sig').split()));super().__init__('first',deck,seat,seed)
        self.name=spec['id'];self.features=PredictionFeatures(root,protocol,spec['arm'],seed=2026111805)
        self.features.series_id=spec.get('series_id',0);self.model=fresh_head(spec['arm'],schema['prediction_width'])
        x=torch.load(root/spec['head']['path'],map_location='cpu',weights_only=False)
        assert x['schema']=='PF1_no_search_prediction_residual_v1' and x['arm']==spec['arm'] and x['protocol']==spec['protocol'] and x['feature_schema']==spec['feature_schema'] and x['effective_unique']>=163840
        self.model.load_state_dict(x['model'],strict=True);self.model.eval()
        for p in self.model.parameters():p.requires_grad_(False)
        self.tracker=None;self.round=None;self.forced=0;self.diagnostics=[]
        self.identity={'id':self.name,'head':spec['head'],'D':protocol['D_model'],'predictor':protocol['predictor'],'adapter':'PF1_no_search_prediction_action_v1','arm':spec['arm'],'protocol':spec['protocol'],'feature_schema':spec['feature_schema']}
    def choose(self,obs):
        if obs.get('select') is None:self.tracker=None;self.round=None;return list(self.deck)
        public=actor_observation(obs);rd=public['current']['round']
        if rd!=self.round:self.tracker=self.features.Tracker(self.deck);self.round=rd;self.forced=0
        self.tracker.update(public);action,decision=choose_decision(self.model,self.features,public,self.tracker,self.forced,greedy=True)
        self.forced=self.forced+1 if decision is None else 0
        return action
    def close(self):
        self.diagnostics.append({'PF1_no_search':True,**self.features.stats});self.tracker=None;self.round=None;self.features.hook.remove()
