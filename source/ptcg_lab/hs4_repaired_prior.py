"""Public finite-deck completion and effective-sample-size regularization."""
from collections import Counter, defaultdict
from math import factorial, fsum, sqrt
import random

import numpy as np

from .hand_belief import _fill_prizes
from .hs4_hand_diagnostic import condition_on_current_hand


def regularize_posterior(weights, floor=4):
    """Keep the largest posterior fraction that attains the fixed ESS floor."""
    size = len(weights)
    uniform = 1 / size
    total = fsum(weights)
    probabilities = [p / total for p in weights]
    concentration = fsum(p * p for p in probabilities)
    excess = concentration - uniform
    fraction = sqrt((1 / floor - uniform) / excess) if concentration > 1 / floor else 1.
    stabilized = [uniform + fraction * (p - uniform) for p in probabilities]
    return stabilized, {'raw_ess': 1 / concentration,
                        'final_ess': 1 / fsum(p * p for p in stabilized), 'posterior_fraction': fraction}


def group_key(card):
    if card['aceSpec']:
        return 'ace', ''
    return ('energy' if card['cardType'] == 5 else 'name', card['name'])


def suffix_polynomials(polynomials, maximum):
    suffix = [None] * len(polynomials) + [np.array([1.])]
    for i in range(len(polynomials) - 1, -1, -1):
        suffix[i] = np.convolve(polynomials[i], suffix[i + 1])[:maximum + 1]
    return suffix


def sample_counts(polynomials, suffix, remaining, rng):
    """Sample counts conditional on a known total using suffix masses."""
    for i, polynomial in enumerate(polynomials):
        if not remaining:
            break
        tail = suffix[i + 1]
        low = max(0, remaining + 1 - len(tail))
        high = min(remaining, len(polynomial) - 1)
        if low == high:
            count = low
        else:
            weights = polynomial[low:high + 1] * tail[remaining-high:remaining-low+1][::-1]
            count = low + rng.choices(range(len(weights)), weights=weights.tolist(), k=1)[0]
        if count:
            yield i, count
            remaining -= count
    if remaining:
        raise ValueError('Card allocation did not fill all hidden slots')


class Completion:
    """IID slot weights conditioned on engine copy limits and public lower bounds."""

    def __init__(self, groups, masses, required, minimum, size):
        self.ids, self.cards, self.card_suffix, polynomials = [], [], [], []
        self.size = size
        for (kind, _), ids in groups.items():
            capacity = (60 if kind == 'energy' else 1 if kind == 'ace' else 4)
            capacity -= sum(required[card] for card in ids)
            if capacity < sum(minimum[card] for card in ids):
                self.mass = 0.
                return
            capacity = min(capacity, size)
            if not capacity:
                continue
            terms = [np.array([masses[card] ** n / factorial(n) if n >= minimum[card] else 0.
                               for n in range(capacity + 1)]) for card in ids]
            if sum(minimum[card] for card in ids) > capacity:
                self.mass = 0.
                return
            suffix = suffix_polynomials(terms, capacity)
            self.ids.append(ids)
            self.cards.append(terms)
            self.card_suffix.append(suffix)
            polynomials.append(suffix[0])
        self.polynomials = polynomials
        self.suffix = suffix_polynomials(polynomials, size)
        self.mass = float(self.suffix[0][size]) if size < len(self.suffix[0]) else 0.

    def sample(self, rng):
        order = []
        for group, count in sample_counts(self.polynomials, self.suffix, self.size, rng):
            entries = sample_counts(self.cards[group], self.card_suffix[group], count, rng)
            for card, copies in entries:
                order.extend([self.ids[group][card]] * copies)
        rng.shuffle(order)
        return order


class PublicDeckPrior:
    """Preserve the old mixture where possible, with a public-support component."""

    def __init__(self, cards, donor_decks, support_fraction=.10, catalog_mass=.05):
        cards = {card['cardId']: card for card in cards}
        self.groups = defaultdict(list)
        self.basic = {key for key, card in cards.items() if card['basic'] and card['cardType'] == 0}
        for card in sorted(cards):
            self.groups[group_key(cards[card])].append(card)
        self.catalog = set(cards)
        self.decks = [Counter(deck) for deck in donor_decks]
        self.support_fraction = support_fraction
        self.catalog_mass = catalog_mass

    def proposal(self, belief, public, deck):
        constraints = belief.public_constraints(public, deck)
        if constraints is None:
            return None
        required, seen = (constraints[key] for key in ('required', 'observed'))
        if (any(size < 0 for size in constraints['sizes']) or sum(constraints['sizes']) != 60 - required.total()
                or not self.basic.intersection(seen) or seen.keys() - self.catalog):
            return None
        old = belief.proposal(public, deck)
        if old is not None:
            # Require even the exact prior to explain all currently known cards.
            if any((seen - required) - Counter(pool) for pool, _ in old['compatible']):
                old = None
        # Use the nearest four public-only donors, breaking ties by frozen order.
        ranks = sorted(range(len(self.decks)), key=lambda i: ((seen - self.decks[i]).total(), i))[:4]
        donor = Counter()
        for i in ranks:
            donor.update(self.decks[i] - required)
        total = donor.total()
        floor = self.catalog_mass / len(self.catalog) if total else 1 / len(self.catalog)
        masses = {card: floor + (1 - self.catalog_mass) * donor[card] / total if total else floor
                  for card in self.catalog}
        completion = Completion(self.groups, masses, required, seen - required, sum(constraints['sizes']))
        if not completion.mass:
            return None
        return RepairedProposal(constraints, old, self.groups, masses, completion,
                               self.support_fraction if old else 1.)


class RepairedProposal:
    def __init__(self, constraints, old, groups, masses, completion, repair_mass):
        self.constraints = constraints
        self.old = old
        self.groups = groups
        self.masses = masses
        self.completion = completion
        self.repair_mass = repair_mass

    def condition(self, hand):
        known = Counter(self.constraints['known_hand'])
        actual = Counter(hand)
        added = actual - known
        if known - actual or added.total() != self.constraints['sizes'][2] or added.keys() - self.masses.keys():
            return None
        visible = self.constraints['required'] + added
        still_required = self.constraints['observed'] - visible
        tail = Completion(self.groups, self.masses, visible, still_required, self.completion.size - added.total())
        mass = self.repair_mass * tail.mass / self.completion.mass
        for card, count in added.items():
            mass *= self.masses[card] ** count / factorial(count)
        old = condition_on_current_hand(self.old, hand)
        old_mass = (1 - self.repair_mass) * fsum(old[1]) / fsum(self.old['weights']) if old else 0.
        return (tail, old, mass, old_mass, sorted(actual.elements())) if mass + old_mass else None

    def bank(self, root_key, purpose, count, conditional=None):
        role = 'select' if purpose.startswith('select-') else 'score'
        public, worlds, seeds = self.constraints, [], []
        for i in range(count):
            rng = random.Random(f'HS4R:2026112222:{root_key}:{role}:{i}')
            seeds.append(rng.getrandbits(32))
            own_pool = public['own_pool']
            own_order = rng.sample(own_pool, len(own_pool))
            draws, prizes, _ = public['sizes']
            if conditional is None:
                if rng.random() < self.repair_mass:
                    order = self.completion.sample(rng)
                else:
                    (pool, _), = rng.choices(self.old['compatible'], self.old['weights'], k=1)
                    order = rng.sample(pool, len(pool))
                hand = order[draws + prizes:] + public['known_hand']
            else:
                tail, old, repaired_mass, old_mass, actual = conditional
                if rng.random() < repaired_mass / (repaired_mass + old_mass):
                    order = tail.sample(rng)
                else:
                    pools, probabilities, _ = old
                    pool, = rng.choices(pools, probabilities, k=1)
                    order = rng.sample(pool, len(pool))
                hand = list(actual)
            rng.shuffle(hand)
            n = public['own_draws']
            worlds.append((own_order[:n], _fill_prizes(public['own_prizes'], own_order[n:]), order[:draws],
                           _fill_prizes(public['other_prizes'], order[draws:draws + prizes]), hand, []))
        return worlds, seeds
