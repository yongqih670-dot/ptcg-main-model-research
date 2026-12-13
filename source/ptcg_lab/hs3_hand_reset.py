"""Legal, single-action hand-reset candidates and shared-grid decisions."""
from functools import lru_cache
from math import fsum, isfinite

from .agents import validate_action

JUDGE = 1213
UNFAIR_STAMP = 1080
HAND_RESET_CARDS = frozenset((JUDGE, UNFAIR_STAMP))


def legal_hand_resets(observation):
    """Return root option indices and card IDs, using the acting hand only."""
    sel = observation.get('select')
    cur = observation.get('current')
    if not sel or not cur or cur['turn'] <= 0 or cur.get('result', -1) >= 0:
        return {}
    if sel['context'] not in (0, 'Main') or (sel['minCount'], sel['maxCount']) != (1, 1):
        return {}
    hand = cur['players'][cur['yourIndex']]['hand'] or ()
    legal = {}
    for index, option in enumerate(sel['option']):
        if option['type'] not in (7, 'Play'):
            continue
        slot = option['index']
        if type(slot) is not int or not 0 <= slot < len(hand):
            raise ValueError('Legal play option does not identify an acting-hand card')
        card = hand[slot]['id']
        if card in HAND_RESET_CARDS:
            legal[index] = card
    return legal


def root_candidates(observation, baseline, full_d_logp):
    """All legal hand resets plus the top genuinely non-reset choice from D."""
    validate_action(observation, baseline)
    resets = legal_hand_resets(observation)
    if not resets:
        return ()
    count = len(observation['select']['option'])
    if len(full_d_logp) < count:
        raise ValueError('Missing D scores for root choices')
    alternative = [i for i in range(count) if i not in resets and isfinite(float(full_d_logp[i]))]
    if not alternative:
        return ()
    non_reset = max(alternative, key=lambda i: float(full_d_logp[i]))
    actions = ((non_reset,), *((i,) for i in resets))
    if tuple(baseline) not in actions:
        raise ValueError('Observed D action disagrees with its eligible root scores')
    return actions


def rank_common_grid(actions, values, posterior, baseline, min_edge, min_ess):
    """Return both policies from the same candidate by world value matrix."""
    width = len(posterior)
    if not width or len(actions) != len(values) or tuple(baseline) not in actions:
        raise ValueError('Missing common world or baseline')
    if any(len(row) != width or any(not 0 <= x <= 1 for x in row) for row in values):
        raise ValueError('Every action requires a complete common grid of finite scores')
    if not 0 <= min_edge <= 1 or not 1 <= min_ess <= width:
        raise ValueError('Invalid shared fallback bounds')
    if any(not isfinite(x) or x < 0 for x in posterior) or fsum(posterior) <= 0:
        raise ValueError('Invalid posterior weights')
    total = fsum(posterior)
    weighted = [x / total for x in posterior]
    ess = 1 / fsum(x*x for x in weighted)
    original = actions.index(tuple(baseline))
    results = {}
    for name, weights in (('B_uniform', [1/width]*width), ('C_posterior', weighted)):
        scores = [fsum(x*w for x, w in zip(row, weights)) for row in values]
        best = max(range(len(scores)), key=lambda i: (scores[i], i == original))
        edge = scores[best] - scores[original]
        changed = ess >= min_ess and best != original and edge > min_edge
        results[name] = {'action': actions[best if changed else original], 'edge': edge,
                         'scores': scores, 'changed': changed}
    return {'posterior_effective_sample_size': ess, **results}


class IncompleteGrid(RuntimeError):
    """A rollout did not finish the promised horizon within the shared budget."""


class IncompatiblePublicRoot(ValueError):
    """The sampled native world did not reconstruct the observed decision."""


def score_leaves(predictor, grid, seat):
    predicted = iter(predictor.leaf([obs for row in grid for obs in row if obs['current']['result'] < 0], seat))
    values = []
    for row in grid:
        scores = []
        for leaf in row:
            result = leaf['current']['result']
            if result < 0:
                distribution = next(predicted)
                scores.append(.5*distribution[1] + distribution[2])
            else:
                scores.append(.5 if result == 2 else float(result == seat))
        values.append(scores)
    return values


def branch_features(public, action, reset_cards, leaf):
    import torch
    from .learned_hand import public_features

    option = public['select']['option'][action[0]]
    card = reset_cards.get(action[0])
    action_flags = torch.tensor([card == JUDGE, card == UNFAIR_STAMP, card is None,
                                 option['type'] in (13, 'Attack'),
                                 option['type'] in (7, 'Play'),
                                 leaf['current']['yourIndex'] == public['current']['yourIndex']],
                                dtype=torch.float32)
    seats = (public['current']['yourIndex'], 1-public['current']['yourIndex'])
    prize_delta = torch.tensor([(len(public['current']['players'][i]['prize'])-
                                 len(leaf['current']['players'][i]['prize']))/6 for i in seats])
    return torch.cat((public_features(public), public_features(leaf), action_flags, prize_delta))


@lru_cache(maxsize=4)
def paired_native_engine(path):
    """Load the isolated native adapter; leave the official battle library alone."""
    import ctypes
    from .opponent_hand_search import NativeSearch

    class PairedSearch(NativeSearch):
        def __init__(self):
            library = ctypes.CDLL(str(path))
            library.GameInitialize.argtypes = []
            library.GameInitialize.restype = None
            library.GameInitialize()
            super().__init__(library)
            self.lib.HS3ResetSearchRng.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
            self.lib.HS3ResetSearchRng.restype = ctypes.c_int

        def reset_branch_rng(self, seed):
            if self.lib.HS3ResetSearchRng(self.pointer, seed):
                raise RuntimeError('Failed to bind the private native search RNG')

    return PairedSearch()


def simulate_common_grid(engine, public, token, worlds, actions, step_limit, seeds, check=lambda: None, responder=None):
    """Run every candidate from each identical native root state and RNG state."""
    from .hs1_search_agent import public_branch
    from .opponent_hand_search import Rollout, rollout_choice

    current = public['current']
    turn, round_id = current['turn'], current['round']
    seat = current['yourIndex']
    wins = [p['win'] for p in current['players']]
    expected = public_branch(public, round_id, wins)
    rollout = Rollout(engine)
    grid = [[] for _ in actions]
    native_steps = 0
    if len(seeds) != len(worlds):
        raise ValueError('Each sampled world requires a paired branch seed')
    for world, seed in zip(worlds, seeds):
        check()
        try:
            root = engine.begin(token.encode('ascii'), world)
            actual = public_branch(root['observation'], round_id, wins)
            differing = tuple(k for k in ('select', 'current') if actual[k] != expected[k])
            if differing:
                raise IncompatiblePublicRoot('Native sampled root differs in '+', '.join(differing))
            for i, action in enumerate(actions):
                check()
                engine.reset_branch_rng(seed)
                state = engine.step(root, list(action))
                native_steps += 1
                for step in range(step_limit):
                    leaf = public_branch(state['observation'], round_id, wins)
                    pos = leaf['current']
                    if pos['result'] >= 0 or pos['turn'] >= turn + 2:
                        grid[i].append(leaf)
                        break
                    if leaf['select'] is None or step+1 == step_limit:
                        raise IncompleteGrid('The opponent’s next turn did not finish')
                    check()
                    state = engine.step(state, rollout_choice(rollout, leaf, seat, turn, responder))
                    native_steps += 1
        finally:
            engine.end()
    return grid, native_steps
