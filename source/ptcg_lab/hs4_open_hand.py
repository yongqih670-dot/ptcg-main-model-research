"""Local research policy for a matched current-hand BO3 experiment."""
from collections import Counter
import json
from math import fsum
import time

from .agents import ProtocolAgent
from .hs1_replay_labels import canonical_selection, canonical_sha
from .hs1_search_agent import public_branch
from .hs3_hand_reset import score_leaves
from .hs4_hand_diagnostic import condition_on_current_hand, world_bank
from .hs4_prize_response import RetreatAttackResponse
from .opponent_hand_search import OpponentHandSearchAgent, Rollout
from .token_features import forced_selection


def current_hand(public):
    """Read the last *current* frame of our local live battle, returning card IDs only."""
    from kaggle_environments.envs.cabt.cg.game import visualize_data

    frame = json.loads(visualize_data())[-1]
    visible = public['current']
    truth = frame['current']
    for key in ('turn', 'yourIndex', 'turnActionCount', 'firstPlayer', 'result'):
        if truth[key] != visible[key]:
            raise ValueError(f'Live visualization is misaligned at {key}')
    if frame['ver'] != 2 or canonical_selection(frame['select']) != public['select']:
        raise ValueError('Live visualization does not match the current legal menu')
    seat = visible['yourIndex']
    hand = truth['players'][1 - seat]['hand']
    if hand is None or len(hand) != visible['players'][1 - seat]['handCount']:
        raise ValueError('Live opponent hand count differs')
    actual = tuple(sorted(card['id'] for card in hand))
    if any(type(card) is not int or card <= 0 for card in actual):
        raise ValueError('Live opponent hand contains an unknown card')
    own = lambda cards: [(card['id'], card['serial']) for card in cards or ()]
    if own(visible['players'][seat]['hand']) != own(truth['players'][seat]['hand']):
        raise ValueError('Live visualization does not match the acting hand')
    return actual


class CurrentHandSearch(ProtocolAgent):
    """A advances once in public; only the search's root world law can see a hand."""

    def __init__(self, base, seed, engine, prior, belief, predictor, budget, reveal=None, audit=False):
        super().__init__('first', base.deck, base.seat, seed)
        self.name = base.name
        self.base = base
        self.seed = seed
        self.engine = engine
        self.prior = prior
        self.belief = belief
        self.predictor = predictor
        self.budget = budget
        self.reveal = reveal
        self.audit = audit
        self.candidates = budget['candidates']
        self.rollout = Rollout(engine)
        self.stats = Counter()
        self.hand_seconds = 0.
        self.trace = []
        self.diagnostics = []
        self.identity = {**base.identity, 'shared_selector': 'current_hand_search', 'budget': budget,
                         'observes_current_opponent_hand': reveal is not None}

    def choose(self, obs):
        public = {key: obs.get(key) for key in ('current', 'select', 'logs')}
        if public['select'] is None:
            return self.base.choose(public)
        current = public['current']
        if any(card is not None for card in current['players'][1 - self.seat].get('hand') or ()):
            raise ValueError('The official actor observation unexpectedly contains opponent hand cards')
        self.stats['live_decisions'] += 1
        hand = None
        if self.reveal is not None:
            began = time.perf_counter()
            hand = self.reveal(public)
            self.hand_seconds += time.perf_counter() - began
            self.stats['hand_reads'] += 1
        if self.audit:
            self.trace.append({'round': current['round'], 'turn': current['turn'],
                               'public_sha256': canonical_sha(public),
                               'hand_sha256': canonical_sha(hand) if hand is not None else None})
        self.belief.update(public)
        baseline, decision = self.base.choose_with_decision(public)
        if forced_selection(public['select']):
            self.stats['forced'] += 1
            return baseline
        self.stats['choice_prompts'] += 1
        self.stats['setup_choice_prompts'] += current['turn'] == 0
        chosen = self.search(obs.get('search_begin_input'), public, baseline, decision, hand)
        self.stats['changed_from_A'] += chosen != baseline
        return chosen

    def search(self, token, public, baseline, decision, hand):
        if not token:
            self.stats['missing_token'] += 1
            return baseline
        selection = public['select']
        if selection['minCount'] == selection['maxCount'] == 1:
            ranks = decision['steps'][0]['old_full_logp'][:len(selection['option'])]
            alternative = max((i for i in range(len(ranks)) if i != baseline[0]), key=lambda i: ranks[i])
            actions = [baseline, [alternative]]
        else:
            actions = OpponentHandSearchAgent.candidate_actions(self, public, baseline, self.rollout)
        if len(actions) < 2:
            self.stats['one_candidate'] += 1
            return baseline
        proposal = self.prior.proposal(self.belief, public, self.deck)
        key = f'open-hand-BO3:{self.seed}:{self.stats["live_decisions"]}'
        if proposal is not None:
            condition = proposal.condition(hand) if hand else None
            worlds, seeds = proposal.bank(key, 'select-live', self.budget['worlds'], condition)
        else:
            exact = self.belief.proposal(public, self.deck)
            if exact is None:
                self.stats['unsupported_public_root'] += 1
                return baseline
            condition = condition_on_current_hand(exact, hand) if hand else None
            worlds, seeds = world_bank(exact, key, 'select-live', self.budget['worlds'], condition)
        if hand:
            if condition is None:
                self.stats['hand_condition_unsupported'] += 1
            else:
                if any(Counter(world[4]) != Counter(hand) for world in worlds):
                    raise ValueError('Sampled open world does not contain the exact current hand')
                self.stats['conditioned_grids'] += 1
        try:
            grid = self.rollout_grid(token, public, actions, worlds, seeds)
        except RootUnavailable:
            self.stats['native_public_root_unavailable'] += 1
            return baseline
        values = [fsum(row) / len(row) for row in score_leaves(self.predictor, grid, self.seat)]
        self.stats['scored_grids'] += 1
        self.stats['scored_setup_grids'] += public['current']['turn'] == 0
        if condition is not None:
            self.stats['scored_conditioned_grids'] += 1
        best = max(range(len(actions)), key=values.__getitem__)
        return actions[best] if values[best] - values[0] > self.budget['minimum_edge'] else baseline

    def rollout_grid(self, token, public, actions, worlds, seeds):
        current = public['current']
        round_id = current['round']
        wins = [p['win'] for p in current['players']]
        expected = public_branch(public, round_id, wins)
        grid = [[] for _ in actions]
        for world, seed in zip(worlds, seeds, strict=True):
            try:
                self.engine.reset_branch_rng(seed)
                try:
                    root = self.engine.begin(token.encode('ascii'), world)
                except ValueError as exc:
                    raise RootUnavailable(str(exc)) from exc
                visible = public_branch(root['observation'], round_id, wins)
                if any(visible[k] != expected[k] for k in ('select', 'current')):
                    raise RootUnavailable('Live root projection differs')
                for index, action in enumerate(actions):
                    self.engine.reset_branch_rng(seed)
                    response = RetreatAttackResponse(self.rollout, self.engine.cards, self.engine.attacks)
                    state = self.engine.step(root, action)
                    self.stats['native_steps'] += 1
                    for _ in range(self.budget['continuation_steps']):
                        view = public_branch(state['observation'], round_id, wins)
                        position = view['current']
                        if (position['result'] >= 0 or view['select'] is None
                                or position['turn'] >= current['turn'] + 2):
                            break
                        policy = self.rollout if position['yourIndex'] == self.seat else response
                        state = self.engine.step(state, policy.choose(view))
                        self.stats['native_steps'] += 1
                    grid[index].append(public_branch(state['observation'], round_id, wins))
            finally:
                self.engine.end()
        return grid

    def close(self):
        self.base.close()
        self.diagnostics.append({'hand_bo3': dict(self.stats), 'live_hand_read_seconds': self.hand_seconds})
        if self.audit:
            self.diagnostics.append({'preaction_audit': self.trace})


class RootUnavailable(ValueError):
    """The public native token and sampled world cannot reconstruct this root."""
