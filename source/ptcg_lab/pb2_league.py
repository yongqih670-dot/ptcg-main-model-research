"""Identical frozen policy-plus-deck opponents for the controlled C/D comparison."""
import hashlib
import json
import random
from .tr17_league import League
from .public_agent import create_agent
from .io import sha256

FIXED_WEIGHTS = {'fixed_diverse': 1., 'historical_learner': 0.,
                 'latest_frozen_learner': 0., 'weakness_training_opponents': 0.}


class PB2League(League):
    def __init__(self, *args, partial_in_progress=False, **kwargs):
        super().__init__(*args, **kwargs)
        if self.config['weights'] != FIXED_WEIGHTS or self.config.get('history_startup', 'fixed_diverse') != 'fixed_diverse':
            raise ValueError('PB2 C/D must use the same frozen opponent policies and weights')
        pool = self.config['fixed_opponents']
        if len(pool) < 4 or len({r['id'] for r in pool}) != len(pool):
            raise ValueError('PB2 needs a concrete, diverse policy-plus-deck panel')
        if any(type(r['weight']) not in (int, float) or not 0 < r['weight'] <= 1 for r in pool) or abs(sum(r['weight'] for r in pool)-1) > 1e-9:
            raise ValueError('Frozen per-opponent weights must sum to one')
        if len({r['archetype'] for r in pool}) < 4:
            raise ValueError('Re-labelled copies do not provide four distinct deck archetypes')
        if not self.learner.recurrent:
            raise ValueError('PB2 must retain the inherited full GRU policy')
        self.partial_on_adoption = partial_in_progress

    def freeze(self, version):
        if self.partial_on_adoption and not any(r['version'] == version for r in self.entries):
            raise ValueError('A partial PPO restore cannot freeze its partly updated learner')
        super().freeze(version)
        self.partial_on_adoption = False

    def select(self, seat, seed):
        pool = self.config['fixed_opponents']
        probe = self.config.get('engineering_probe_opponent_id')
        if probe:
            if self.config.get('disposable_engineering_probe') is not True:
                raise ValueError('Conditional opponent probes cannot enter scientific sampling')
            spec = next(r for r in pool if r['id'] == probe)
        else:
            spec = random.choices(pool, weights=[r['weight'] for r in pool])[0]
        for name, digest in spec['files'].items():
            if sha256(self.source / spec['path'] / name) != digest:
                raise ValueError('Frozen opponent source changed before BO3')
        opponent = create_agent(spec, None, seat, seed)
        digest = hashlib.sha256(json.dumps(sorted(opponent.deck), separators=(',', ':')).encode()).hexdigest()
        if digest != spec['exact_deck_sha256']:
            raise ValueError('Opponent policy cannot silently switch its concrete 60-card deck')
        opponent.identity.update(lineage=spec['lineage'], exact_deck_sha256=digest,
                                 frozen_policy_files=spec['files'], PB2_training_only=True)
        return opponent, {'bucket': 'fixed_diverse', 'opponent_id': spec['id'], 'fixed': True,
                          'archetype': spec['archetype'], 'exact_deck_sha256': digest,
                          'frozen_weight': spec['weight'], 'same_frozen_C_D_panel': not bool(probe),
                          'disposable_engineering_conditional_probe': bool(probe)}
