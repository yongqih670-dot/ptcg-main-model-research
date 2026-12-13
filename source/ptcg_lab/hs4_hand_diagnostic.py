"""Offline-only current-hand conditioning and independent terminal scoring."""
from collections import Counter
from math import comb, fsum
import random

from .hand_belief import _fill_prizes
from .hs1_replay_labels import canonical_sha
from .hs1_search_agent import public_branch
from .hs3_hand_reset import (UNFAIR_STAMP, IncompatiblePublicRoot, legal_hand_resets)
from .opponent_hand_search import Rollout, rollout_choice


def condition_on_current_hand(proposal, hand):
    """Condition a public finite-deck mixture on the unordered hand only."""
    if proposal is None:
        return None
    known = Counter(proposal['known_hand'])
    actual = Counter(hand)
    unknown = actual - known
    if known - actual or unknown.total() != proposal['sizes'][2]:
        return None
    compatible, weights = [], []
    for (cards, _), weight in zip(proposal['compatible'], proposal['weights'], strict=True):
        pool = Counter(cards)
        if unknown - pool:
            continue
        multiplicity = 1
        for card, count in unknown.items():
            multiplicity *= comb(pool[card], count)
        pool.subtract(unknown)
        compatible.append(list(pool.elements()))
        # All candidate decks have the same pool and target hand sizes.
        weights.append(weight * multiplicity)
    return (compatible, weights, sorted(actual.elements())) if compatible and fsum(weights) else None


def world_bank(proposal, root_key, purpose, count, conditional=None):
    """Use source-bound independent world streams, coupled only within purpose."""
    public_pools = [pool for pool, _ in proposal['compatible']]
    worlds, seeds = [], []
    bank = 'select' if purpose.startswith('select-') else 'score'
    for index in range(count):
        # Public and truth distributions share the same variates in each bank.
        # The truth bank still samples the public deck mixture's conditional law.
        rng = random.Random(f'HS4:2026112210:{root_key}:{bank}:{index}')
        seeds.append(rng.getrandbits(32))
        own_pool = proposal['own_pool']
        own_order = rng.sample(own_pool, len(own_pool))
        draws, prizes, _ = proposal['sizes']
        if conditional is None:
            pools, probabilities = public_pools, proposal['weights']
        else:
            pools, probabilities, actual = conditional
        pool, = rng.choices(pools, probabilities, k=1)
        order = rng.sample(pool, len(pool))
        if conditional is None:
            hand = order[draws + prizes:] + proposal['known_hand']
        else:
            hand = list(actual)
        rng.shuffle(hand)
        n = proposal['own_draws']
        worlds.append((own_order[:n], _fill_prizes(proposal['own_prizes'], own_order[n:]),
                       order[:draws], _fill_prizes(proposal['other_prizes'], order[draws:draws + prizes]), hand, []))
    return worlds, seeds


def selected_action(actions, values, weights, baseline, edge_minimum, ess_minimum):
    norm = fsum(weights)
    normalized = [weight / norm for weight in weights]
    ess = 1 / fsum(x * x for x in normalized)
    scores = [fsum(x * w for x, w in zip(row, normalized, strict=True)) for row in values]
    original = actions.index(baseline)
    best = max(range(len(actions)), key=lambda i: (scores[i], i == original))
    edge = scores[best] - scores[original]
    return {'index': best if ess >= ess_minimum and edge > edge_minimum else original,
            'edge': edge, 'ess': ess, 'scores': scores}


def terminal_bank(engine, public, token, worlds, seeds, actions, max_steps, max_turns, check, verify_repeat=False, responder=None):
    """Record simulator terminal scores and tactical proxies in a separate bank."""
    current = public['current']
    turn, round_id, seat = current['turn'], current['round'], current['yourIndex']
    wins = [p['win'] for p in current['players']]
    expected = public_branch(public, round_id, wins)
    rollout = Rollout(engine)
    grid = [[] for _ in actions]
    root_cards = legal_hand_resets(public)
    native_steps = 0
    for world, seed in zip(worlds, seeds, strict=True):
        check()
        try:
            root = engine.begin(token.encode('ascii'), world)
            actual = public_branch(root['observation'], round_id, wins)
            if any(actual[k] != expected[k] for k in ('current', 'select')):
                raise IncompatiblePublicRoot('Sampled world did not reconstruct the public root')
            for index, action in enumerate(actions):
                check()
                engine.reset_branch_rng(seed)
                state = engine.step(root, list(action))
                first = state['observation']
                native_steps += 1
                delayed_stamp = False
                own_initial = current['players'][seat]
                opponent_initial = current['players'][1 - seat]
                tactical_opp = tactical_own = None
                for step in range(max_steps):
                    leaf = public_branch(state['observation'], round_id, wins)
                    position = leaf['current']
                    own, opponent = position['players'][seat], position['players'][1 - seat]
                    terminal = position['result'] >= 0
                    if tactical_opp is None and (position['turn'] >= turn + 2 or terminal):
                        tactical_opp = len(opponent_initial['prize']) - len(opponent['prize'])
                    if tactical_own is None and (position['turn'] >= turn + 3 or terminal):
                        tactical_own = {'prize_delta': len(own_initial['prize']) - len(own['prize']),
                                        'bench_count': sum(card is not None for card in own['bench'])}
                    if terminal or position['turn'] >= turn + max_turns or leaf['select'] is None or step + 1 == max_steps:
                        break
                    if step % 64 == 0:
                        check()
                    chosen = rollout_choice(rollout, leaf, seat, turn, responder)
                    if position['turn'] == turn and position['yourIndex'] == seat and len(chosen) == 1:
                        delayed_stamp |= legal_hand_resets(leaf).get(chosen[0]) == UNFAIR_STAMP
                    state = engine.step(state, chosen)
                    native_steps += 1
                if verify_repeat and index == 0:
                    engine.reset_branch_rng(seed)
                    if engine.step(root, list(action))['observation'] != first:
                        raise RuntimeError('Native branch reset did not reproduce the same observation')
                    native_steps += 1
                result = position['result']
                grid[index].append({'terminal_score': None if result < 0 else .5 if result == 2 else float(result == seat),
                                    'opp_prizes_collected': tactical_opp, 'own_next_turn': tactical_own,
                                    'delayed_same_turn_stamp': delayed_stamp and root_cards.get(action[0]) != UNFAIR_STAMP,
                                    'cutoff': None if terminal else 'turn_cap' if position['turn'] >= turn + max_turns
                                    else 'missing_selection' if leaf['select'] is None else 'action_cap',
                                    'simulation_actions': step + 1})
        finally:
            engine.end()
    return grid, native_steps


def trajectory_sha(aligned):
    """Group identical plays even when their gzip encoding or replay ID differs."""
    return canonical_sha([(a['seat'], a['round'], t['public_sha256'], t['action_sha256']) for a, t in aligned])
