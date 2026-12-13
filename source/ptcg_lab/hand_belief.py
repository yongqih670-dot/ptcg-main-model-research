"""Finite-deck posterior from public CABT observations and explicit deck priors."""
from collections import Counter
from math import exp, lgamma


def visible_cards(current, seat, include_hand):
    player = current["players"][seat]
    cards = {}
    for zone in ("active", "bench", "discard", "prize", "hand", "lostZone"):
        if zone == "hand" and not include_hand:
            continue
        for card in player.get(zone) or ():
            if card is None:
                continue
            cards[card["serial"]] = card["id"]
            for attachment in ("energyCards", "tools", "preEvolution"):
                for item in card.get(attachment) or ():
                    cards[item["serial"]] = item["id"]
    for card in current.get("stadium") or ():
        if card["playerIndex"] == seat:
            cards[card["serial"]] = card["id"]
    return cards


def public_zones(observation, seat, include_hand):
    cards = visible_cards(observation["current"], seat, include_hand)
    selection = observation["select"]
    for key in ("effect", "contextCard"):
        card = selection.get(key)
        if card and card["playerIndex"] == seat:
            cards[card["serial"]] = card["id"]
    return cards


class HandBelief:
    def __init__(self, decks):
        self.decks = tuple(Counter(deck) for deck in decks)
        if not self.decks or any(deck.total() != 60 for deck in self.decks):
            raise ValueError("Supply one or more 60-card opponent deck priors")
        self.round = None
        self.hand = {}
        self.seen = {}

    def update(self, observation):
        current = observation["current"]
        if current.get("round", 1) != self.round:
            self.round = current.get("round", 1)
            self.hand.clear()
            self.seen.clear()
        opponent = 1 - current["yourIndex"]
        for event in observation.get("logs") or ():
            if event.get("playerIndex") != opponent:
                continue
            kind = event["type"]
            serial, card = event.get("serial"), event.get("cardId")
            source, destination = event.get("fromArea"), event.get("toArea")
            if kind in (7, "MoveCardReverse") and source in (2, "Hand"):
                self.hand.clear()
            if serial is None or card is None or card <= 0:
                continue
            self.seen[serial] = card
            if kind in (6, "MoveCard", 10, "Play"):
                self.hand.pop(serial, None)
                if destination in (2, "Hand"):
                    self.hand[serial] = card
        visible = public_zones(observation, opponent, False)
        self.seen.update(visible)
        for serial in visible:
            self.hand.pop(serial, None)
        if len(self.hand) > current["players"][opponent]["handCount"]:
            self.hand.clear()

    def public_constraints(self, observation, own_deck):
        """Separate visible cards and the counts of the remaining hidden slots."""
        current = observation["current"]
        seat = current["yourIndex"]
        ours, theirs = current["players"][seat], current["players"][1 - seat]
        own_visible = public_zones(observation, seat, True)
        selectable = observation["select"].get("deck")
        if selectable is not None:
            own_visible.update({card["serial"]: card["id"] for card in selectable if card})
        own = _subtract(Counter(own_deck), Counter(own_visible.values()))
        own_prizes = sum(card is None for card in ours["prize"])
        own_draws = ours["deckCount"] if selectable is None else 0
        if own is None or own.total() != own_prizes + own_draws:
            return None
        other_visible = public_zones(observation, 1 - seat, False)
        other_visible.update(self.hand)
        observed = Counter({**self.seen, **other_visible}.values())
        required = Counter(other_visible.values())
        prizes = sum(card is None for card in theirs["prize"])
        hand = theirs["handCount"] - len(self.hand)
        sizes = theirs["deckCount"], prizes, hand
        return {'own_pool': list(own.elements()), 'own_draws': own_draws,
                'sizes': sizes, 'known_hand': list(self.hand.values()),
                'own_prizes': ours['prize'], 'other_prizes': theirs['prize'],
                'observed': observed, 'required': required}

    def proposal(self, observation, own_deck):
        """Public-only proposal description, shared by training and search."""
        constraints = self.public_constraints(observation, own_deck)
        if constraints is None:
            return None
        # Retain the original deck-likelihood inputs and sampling order for
        # existing callers, including the frozen diagnostic and HS2 training.
        observed = Counter(self.seen.values())
        required, sizes = (constraints[key] for key in ('required', 'sizes'))
        compatible = []
        for deck in self.decks:
            remaining = _subtract(deck, required)
            if remaining is None or remaining.total() != sum(sizes) or observed - deck:
                continue
            weight = sum(lgamma(deck[c] + 1) - lgamma(deck[c] - n + 1)
                         for c, n in observed.items())
            compatible.append((list(remaining.elements()), weight))
        if not compatible:
            return None
        maximum = max(weight for _, weight in compatible)
        weights = [exp(weight - maximum) for _, weight in compatible]
        return {**{k: v for k, v in constraints.items() if k not in ('observed', 'required')},
                'compatible': compatible, 'weights': weights}

    def sample(self, observation, own_deck, rng, count):
        proposal = self.proposal(observation, own_deck)
        if proposal is None:
            return []
        compatible,weights = proposal['compatible'],proposal['weights']
        own_pool,own_draws = proposal['own_pool'],proposal['own_draws']
        sizes = proposal['sizes']; prizes = sizes[1]
        worlds = []
        for pool, _ in rng.choices(compatible, weights=weights, k=count):
            own_order = rng.sample(own_pool, len(own_pool))
            order = rng.sample(pool, len(pool))
            deck_size = sizes[0]
            known_hand = proposal['known_hand']
            sampled_hand = order[deck_size + prizes:] + known_hand
            rng.shuffle(sampled_hand)
            worlds.append((
                own_order[:own_draws],
                _fill_prizes(proposal['own_prizes'], own_order[own_draws:]),
                order[:deck_size],
                _fill_prizes(proposal['other_prizes'], order[deck_size:deck_size + prizes]),
                sampled_hand,
                [],
            ))
        return worlds


def sample_proposal_hands(proposal, rng, count):
    """Draw the search proposal's hand marginal without constructing worlds."""
    if proposal is None:
        return []
    return [rng.sample(pool, proposal['sizes'][2]) + proposal['known_hand']
            for pool,_ in rng.choices(proposal['compatible'],
                                       weights=proposal['weights'], k=count)]


def target_supported(proposal, actual_hand):
    """Label-only support diagnostic; never changes the public proposal."""
    if proposal is None:
        return False
    actual = Counter(actual_hand); known = Counter(proposal['known_hand'])
    if known - actual:
        return False
    unknown = actual-known
    return unknown.total()==proposal['sizes'][2] and any(
        not (unknown-Counter(pool)) for pool,_ in proposal['compatible'])


def _subtract(deck, seen):
    return None if seen - deck else deck - seen


def _fill_prizes(prizes, hidden):
    cards = iter(hidden)
    return [next(cards) if card is None else card["id"] for card in prizes]
