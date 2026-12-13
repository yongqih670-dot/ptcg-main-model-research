"""Run the common direct-action endpoint over one official BO3."""
import hashlib
import json
from pathlib import Path

import torch

from .agents import ProtocolAgent
from .direct_hand_features import DirectHandFeatures
from .direct_hand_truth import current_hand
from .io import read_json, sha256
from .isolated_policy import IsolatedPolicy
from .pf1_policy import fresh_head
from .replay_data import actor_observation
from .tr17_rl_core import choose_decision


def append_prompt(digest, observation):
    digest.update(json.dumps(observation, sort_keys=True, separators=(',', ':')).encode('ascii'))
    digest.update(b'\n')


class DirectHandRuntime:
    def __init__(self, root, bindings):
        root = Path(root)
        for item in (bindings['protocol'], bindings['feature_schema'], bindings['endpoint']):
            if sha256(root/item['path']) != item['sha256']:
                raise ValueError('Frozen evaluation input differs from its receipt')
        protocol = read_json(root/bindings['protocol']['path'])
        schema = read_json(root/bindings['feature_schema']['path'])
        self.deck = list(map(int, (root/protocol['D_bundle']/'deck.csv').read_text(encoding='utf-8-sig').split()))
        self.features = DirectHandFeatures(root, protocol)
        if schema['width'] != self.features.prediction_width or tuple(schema['card_ids']) != self.features.hand_cards:
            raise ValueError('Cannot score an incompatible hand vocabulary')
        endpoint = torch.load(root/bindings['endpoint']['path'], map_location='cpu', weights_only=True)
        if (endpoint['schema'], endpoint['protocol'], endpoint['feature_schema'], endpoint['BO3_cursor']) != (
                'DH1_shared_current_hand_v1', bindings['protocol'], bindings['feature_schema'], 3072):
            raise ValueError('Official arms require the same frozen DH1 endpoint')
        self.model = fresh_head('S4', schema['width'])
        self.model.load_state_dict(endpoint['model'], strict=True)
        self.model.eval().requires_grad_(False)
        self.identity = {'id': 'DH1', 'no_search': True, 'head': bindings['endpoint'], 'D': protocol['D_model'],
                         'predictor': protocol['predictor'], 'protocol': bindings['protocol'],
                         'feature_schema': bindings['feature_schema']}


class DirectHandAgent(ProtocolAgent):
    def __init__(self, runtime, seat, task):
        super().__init__('first', runtime.deck, seat, task['policy_seed']+seat)
        self.name = 'DH1'
        self.mode = task['mode']
        self.identity = {**runtime.identity, 'information_mode': self.mode}
        self.features, self.model = runtime.features, runtime.model
        self.features.begin_series(task['matched_slot'], self.mode)
        self.tracker = self.round = None
        self.forced = 0
        self.trace = hashlib.sha256()
        self.diagnostics = []

    def choose(self, obs):
        if obs.get('select') is None:
            self.tracker = self.round = None
            return list(self.deck)
        public = actor_observation(obs)
        rd = public['current']['round']
        if rd != self.round:
            self.tracker = self.features.Tracker(self.deck)
            self.round, self.forced = rd, 0
        append_prompt(self.trace, public)
        hand = current_hand(public) if self.mode == 'truth' else None
        self.features.prepare_actor(public, hand)
        self.tracker.update(public)
        action, decision = choose_decision(self.model, self.features, public, self.tracker, self.forced, greedy=True)
        self.forced = self.forced+1 if decision is None else 0
        return action

    def close(self):
        self.diagnostics[:] = [{'DH1_no_search': True, 'actor_trace_sha256': self.trace.hexdigest(),
                               **dict(self.features.hand_stats)}]
        self.tracker = self.round = None


class DirectHandOpponent(IsolatedPolicy):
    """Keep CABT's opaque state and any hand side channel out of opponent IPC."""
    def choose(self, obs):
        return super().choose(actor_observation(obs))
