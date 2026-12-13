"""Evaluate one trained shared branch head with either uniform or posterior weights."""
from collections import Counter
from pathlib import Path
import hashlib
import json
import random
import time

import torch
from .agents import ProtocolAgent, validate_action
from .hs1_search_agent import assert_memory, memory_snapshot
from .hs2_examples import IndexedHandBelief
from .hs2_predictor import load
from .hs3_hand_reset import (IncompleteGrid, branch_features, legal_hand_resets, paired_native_engine,
                            rank_common_grid, root_candidates, score_leaves, simulate_common_grid)
from .hs3_parallel_head import branch_head
from .io import read_json, sha256
from .learned_hand import PublicHistory
from .replay_data import actor_observation
from .tr17_memory_agent import ZoneMemoryAgent

ROOT = Path(__file__).resolve().parents[1]


class LocalResetAgent(ProtocolAgent):
    def __init__(self, spec, seat, seed):
        self.base = ZoneMemoryAgent(spec['base'], seat, seed)
        super().__init__('first', self.base.deck, seat, seed)
        self.name = spec['id']
        self.mode = {'uniform':'B_uniform','posterior':'C_posterior'}[spec['posterior_mode']]
        self.seed = seed
        for key in ('head','training_protocol','predictor','paired_library'):
            ref = spec[key]
            if sha256(ROOT/ref['path']) != ref['sha256']:
                raise ValueError(f'Frozen HS3 {key} differs')
        self.spec = spec
        protocol = read_json(ROOT/spec['training_protocol']['path'])
        self.model = branch_head(protocol['feature_width']).eval()
        weights = torch.load(ROOT/spec['head']['path'],map_location='cpu',weights_only=True)
        assert weights['schema']=='HS3_deployment_shared_branch_head_v1' and weights['protocol']==spec['training_protocol']
        self.model.load_state_dict(weights['model'],strict=True)
        self.advantage_gate = None
        if 'advantage_gate' in spec:
            from .hs3_advantage_gate import AdvantageGate
            gate = spec['advantage_gate']
            target = ROOT/gate['path']
            if self.mode!='C_posterior' or sha256(target)!=gate['sha256']:
                raise ValueError('Frozen C+ gate differs or uses a different proposal policy')
            self.advantage_gate = AdvantageGate(torch.load(target, map_location='cpu', weights_only=True))
        self.belief = IndexedHandBelief(spec['opponent_deck_priors'])
        self.history = PublicHistory()
        self.predictor = None
        self.engine = None
        self.stats = Counter()
        self.trace = []
        self.diagnostics = []
        self.identity = {'id':self.name,'base':self.base.identity,'head':spec['head'],
                         'predictor':spec['predictor'],'native':spec['paired_library'],'weights':self.mode}
        if self.advantage_gate is not None:
            self.identity['advantage_gate'] = spec['advantage_gate']

    @torch.inference_mode()
    def _head_values(self, public, actions, legal, grid, teacher):
        output = [list(row) for row in teacher]
        rows = [(ci, wi, branch_features(public, action, legal, leaf))
                for ci,(action, worlds) in enumerate(zip(actions,grid)) for wi,leaf in enumerate(worlds)
                if leaf['current']['result'] < 0]
        if rows:
            predicted = self.model(torch.stack([entry[2] for entry in rows])).sigmoid().flatten().tolist()
            for (ci,wi,_), v in zip(rows,predicted):
                output[ci][wi] = v
        return output

    def choose(self, observation):
        public = actor_observation(observation)
        action, decision = self.base.choose_with_decision(public)
        if public['select'] is None:
            return action
        self.belief.update(public)
        self.history.update(public)
        legal = legal_hand_resets(public)
        if not legal or decision is None:
            return action
        candidates = root_candidates(public,action,decision['steps'][0]['old_full_logp'])
        if not candidates:
            return action
        for card in set(legal.values()):
            self.stats[f'legal_{card}'] += 1
        token = observation.get('search_begin_input')
        if not token:
            self.stats['fallback_missing_token'] += 1
            return action
        if self.engine is None:
            self.engine = paired_native_engine((ROOT/self.spec['paired_library']['path']).resolve())
            self.predictor = load(ROOT/self.spec['predictor']['path'])
        start = time.perf_counter()

        def check():
            if time.perf_counter()-start >= self.spec['grid_wall_seconds']:
                raise IncompleteGrid('Matched search time limit')

        state_hash = hashlib.sha256(json.dumps(public,sort_keys=True,separators=(',', ':')).encode()).hexdigest()
        rng = random.Random(f'HS3:{self.seed}:{state_hash}')
        worlds = self.belief.sample(public,self.base.deck,rng,self.spec['worlds'])
        if not worlds:
            self.stats['fallback_no_compatible_world'] += 1
            return action
        seeds = [rng.getrandbits(32) for _ in worlds]
        memory = memory_snapshot(self.base)
        try:
            grid, steps = simulate_common_grid(self.engine,public,token,worlds,candidates,
                                               self.spec['step_limit'],seeds,check)
            weights = self.predictor.posterior(public,self.history.events,worlds)
            values = score_leaves(self.predictor,grid,self.seat)
            shared_head = self._head_values(public,candidates,legal,grid,values)
            check()
        except IncompleteGrid:
            self.stats['fallback_incomplete_grid'] += 1
            return action
        finally:
            assert_memory(memory,memory_snapshot(self.base))

        ranked = rank_common_grid(candidates,values,weights,action,self.spec['minimum_edge'],self.spec['minimum_ess'])
        head = rank_common_grid(candidates,shared_head,weights,action,0.,self.spec['minimum_ess'])
        chosen = ranked[self.mode]['action']
        # The teacher/terminal grid supplies the scores. The common trained
        # model must support the proposed change before either arm overrides D.
        original_i, chosen_i = candidates.index(tuple(action)), candidates.index(chosen)
        votes = head[self.mode]['scores']
        gate_score = None
        if self.advantage_gate is None:
            if votes[chosen_i] <= votes[original_i]:
                chosen = tuple(action)
        elif chosen != tuple(action):
            from .hs3_advantage_gate import features
            gate_score = self.advantage_gate.score(features(public,candidates,legal,action,chosen,grid,values,shared_head,weights))
            if gate_score <= self.advantage_gate.threshold or time.perf_counter()-start >= self.spec['grid_wall_seconds']:
                chosen = tuple(action)
        self.stats['complete_grid'] += 1
        self.stats['changed'] += chosen != tuple(action)
        self.trace.append({'round':public['current']['round'],'turn':public['current']['turn'],
                           'turn_action_count':public['current']['turnActionCount'], 'cards':sorted(set(legal.values())),
                           'original_D':action,'chosen':list(chosen),'native_steps':steps,
                           'chosen_leaf_score':ranked[self.mode]['scores'][candidates.index(chosen)],
                           'chosen_head_score':votes[candidates.index(chosen)],
                           'ess':ranked['posterior_effective_sample_size'],'elapsed_seconds':time.perf_counter()-start})
        if gate_score is not None:
            self.trace[-1]['advantage_gate_score'] = gate_score
        validate_action(public,list(chosen))
        return list(chosen)

    def close(self):
        self.base.close()
        self.diagnostics.append({'HS3':dict(self.stats),'root_trace':self.trace})
