"""Two frozen public rules layered on the original PB2-D actor."""
from collections import Counter
from hashlib import sha256

from ptcg_lab.agents import validate_action
from ptcg_lab.damage_counter_ko_guard import choose_groups, feasible_groups, group_plan, public_pressure
from ptcg_lab.damage_counter_plan import DamageAllocation, effect_identity, enemy_targets
from ptcg_lab.direct_hand_agent import append_prompt
from ptcg_lab.hs2_examples import IndexedHandBelief
from ptcg_lab.hs3_hand_reset import paired_native_engine
from ptcg_lab.hs4_replay_audit import decision_view
from ptcg_lab.io import read_json
from ptcg_lab.own_looking_prior import OwnLookingPrior
from ptcg_lab.phantom_active_energy import BASIC_ENERGIES, at_payment_root, choose_active_energy
from ptcg_lab.phantom_reserve_energy import ATTACH
from ptcg_lab.replay_data import actor_observation
from ptcg_lab.tr17_memory_agent import ZoneMemoryAgent
from scripts.decision_opportunity_probe import clone
from scripts.hs4_register import verify
from scripts.ko_guard_visible_proof import VisibleSeedPrior
from scripts.ko_guard_worker import serial_map, short_proof
from scripts.panel_response_worker import native_root

ARMS = {'D': (False, False), 'KO': (True, False), 'ENERGY': (False, True), 'BOTH': (True, True)}


def resources(plan):
    engine = paired_native_engine(verify(plan['paired_mechanics_engine']))
    decks = [row['cards'] for row in read_json(verify(plan['public_donor_decks']))['decks']]
    catalog = read_json(verify(plan['public_card_metadata']))['cards']
    return engine, OwnLookingPrior(catalog, decks), decks


def native_guard(origin, base_action, actor, token, engine, prior, belief, policy_seed):
    """Same frozen two-world full-effect proof, with the actual D allocation."""
    groups = feasible_groups(origin, engine.cards)
    if not groups:
        raise ValueError('Native guard called without its frozen public screen')
    if not token:
        return {'status': 'fallback', 'reason': 'no_native_root_token'}
    law = VisibleSeedPrior(prior, policy_seed).proposal(belief, origin, actor.deck)
    if law is None:
        return {'status': 'fallback', 'reason': 'public_inventory'}
    worlds, seeds = law.bank(None, 'short-mechanics-independent', 2)
    pressure = public_pressure(origin, engine.cards, engine.attacks)
    cur = origin['current']
    seat = cur['yourIndex']
    prizes_left = len(cur['players'][seat]['prize'])
    critical = set(pressure['charged']) | set(pressure['evolution_pivots'])
    verified, programs = [], []
    for world, seed in zip(worlds, seeds, strict=True):
        try:
            root = native_root(engine, origin, token.encode('ascii'), world, seed)
            view = decision_view(root['observation'], origin)
            mapping = serial_map(origin, view)
            inverse = {v: k for k, v in mapping.items()}
            base = short_proof(engine, root, origin, base_action, clone(actor), seed, inverse)
            groups_to_check = choose_groups(groups, base['KO'], base['prizes'], prizes_left, pressure)
            arms, options = {'base': base}, {}
            for key, group in zip(('prize_only', 'guarded'), groups_to_check, strict=True):
                program = group_plan(group)
                if not program or base['result'] == seat:
                    continue
                policy = DamageAllocation(clone(actor), view, engine.cards, [mapping[s] for s in program])
                proof = short_proof(engine, root, origin, policy.override(view, base_action), policy, seed, inverse)
                if proof['prizes'] < base['prizes'] or not set(program) <= set(proof['KO']) or proof['KO'] == base['KO']:
                    continue
                if key == 'guarded' and (critical & set(base['KO'])) - set(proof['KO']):
                    continue
                arms[key], options[key] = proof, program
            verified.append(arms); programs.append(options)
        except (KeyError, ValueError) as exc:
            return {'status': 'fallback', 'reason': 'native_short_proof', 'detail': str(exc)}
        finally:
            engine.end()
    if verified[0] != verified[1] or programs[0] != programs[1]:
        return {'status': 'fallback', 'reason': 'unstable_public_mechanics'}
    return {'status': 'covered', 'arms': verified[0], 'programs': programs[0], 'critical': sorted(critical)}


def basic_manual(view, action):
    if len(action) != 1 or view['select']['context'] != 0:
        return False
    option = view['select']['option'][action[0]]
    if option['type'] != ATTACH or option.get('area') != 2:
        return False
    cur = view['current']
    hand = cur['players'][cur['yourIndex']]['hand']
    i = option.get('index', -1)
    return 0 <= i < len(hand) and hand[i]['id'] in BASIC_ENERGIES


class RuleOverlay(ZoneMemoryAgent):
    def __init__(self, spec, seat, policy_seed, arm, shared):
        super().__init__(spec, seat, policy_seed+seat)
        self.ko_enabled, self.energy_enabled = ARMS[arm]
        self.engine, self.prior, decks = shared
        self.belief = IndexedHandBelief(decks)
        self.seed_for_proof = policy_seed
        self.name = 'PB2-D' if arm == 'D' else f'PB2-D+{arm}'
        self.arm = arm
        self.effect = None
        self.plan = None
        self.last_event = None
        self.stats = Counter()
        self.events = []
        self.trace = sha256()
        self.observation_trace = sha256()
        self.identity = {**self.identity, 'rule_arm': arm, 'no_hand_predictor': True}

    def _close_effect(self):
        if self.plan and self.plan.program:
            self.stats['ko_live_incomplete_target_program'] += 1
            self.last_event['unconsumed_targets'] = self.plan.program.copy()
        self.effect = self.plan = self.last_event = None

    def original_actor(self):
        actor = ZoneMemoryAgent(self.spec, self.seat, self.seed_for_proof+self.seat)
        for key in ('model','features','tracker','round','forced','rng'):
            setattr(actor, key, getattr(self, key))
        return actor

    def choose(self, obs):
        base = super().choose(obs)
        if not obs.get('select'):
            self._close_effect()
            return base
        public = actor_observation(obs)
        cur = public['current']
        if cur['yourIndex'] != self.seat or cur['players'][1-self.seat]['hand'] is not None:
            raise ValueError('Rule input must be the official acting-seat observation')
        self.belief.update(public)
        stamp = [cur['round'], cur['turn'], cur['turnActionCount']]
        effect = effect_identity(public) if public['select']['context'] == 14 else None
        action = base
        if effect != self.effect:
            self._close_effect()
            self.effect = effect
            if effect:
                self.stats['ko_effects'] += 1
                if feasible_groups(public, self.engine.cards):
                    self.stats['ko_public_screen'] += 1
                    proof = native_guard(public, base, self.original_actor(), obs.get('search_begin_input'), self.engine,
                                         self.prior, self.belief, self.seed_for_proof)
                    self.last_event = {'kind': 'KO', 'at': stamp, 'proof': proof, 'overrides': []}
                    self.events.append(self.last_event)
                    if proof['status'] == 'fallback':
                        self.stats['ko_fallback'] += 1
                    else:
                        self.stats['ko_covered'] += 1
                        program = proof['programs'].get('guarded')
                        if program:
                            self.stats['ko_applicable'] += 1
                            if self.ko_enabled:
                                self.plan = DamageAllocation(self, public, self.engine.cards, program)
        if self.plan and self.plan.program:
            mapping = {t.serial for t in enemy_targets(public,self.engine.cards)}
            if self.plan.program[0] not in mapping:
                self.stats['ko_live_fallback'] += 1
                self.last_event['unavailable_target_prompts'] = self.last_event.get('unavailable_target_prompts',0)+1
            action = self.plan.override(public, base)
            if action != base:
                if not self.last_event['overrides']:
                    self.stats['ko_changed_effects'] += 1
                self.stats['ko_changed_prompts'] += 1
                self.last_event['overrides'].append({'at':stamp,'D':base,'sent':action})
        if basic_manual(public, base):
            self.stats['basic_manual_attaches'] += 1
            self.stats['energy_in_scope'] += at_payment_root(public)
            offer = choose_active_energy(public, base)
            if offer:
                self.stats['energy_applicable'] += 1
                self.events.append({'kind':'ENERGY','at':stamp,'D':base,'offer':offer,'changed':self.energy_enabled})
                if self.energy_enabled:
                    action = offer['action']
                    self.stats['energy_changed'] += 1
        validate_action(public, action)
        append_prompt(self.trace, {'view':public,'action':action})
        append_prompt(self.observation_trace, public)
        return action

    def close(self):
        self._close_effect()
        super().close()
        self.diagnostics[:] = [{'rule_counts':dict(self.stats), 'rule_events':self.events,
                                'actor_action_trace_sha256':self.trace.hexdigest(),
                                'actor_observation_trace_sha256':self.observation_trace.hexdigest()}]
