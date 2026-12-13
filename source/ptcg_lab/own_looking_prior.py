"""Count the acting player's already-visible detached looking cards in the prior."""
from .hand_belief import public_zones
from .hs4_repaired_prior import PublicDeckPrior


def inventory_view(belief, observation, own_deck):
    """Build a private accounting view only if the ordinary inventory is open."""
    current = observation['current']
    looking = current.get('looking')
    if not looking or belief.public_constraints(observation, own_deck) is not None:
        return observation

    seat = current['yourIndex']
    seen = public_zones(observation, seat, True)
    seen.update({card['serial']:card['id'] for card in observation['select'].get('deck') or () if card is not None})
    extra = {}
    for card in looking:
        if card is None or card.get('playerIndex') != seat:
            continue
        serial, card_id = card['serial'], card['id']
        previous = seen.get(serial, extra.get(serial, card_id))
        if previous != card_id:
            return observation
        if serial not in seen:
            extra[serial] = card_id
    if not extra:
        return observation

    # The old count function already visits the acting hand. Append only
    # unique (serial, ID) records to the copy supplied to that function. The
    # official prompt, native menu, strategy input and opponent remain intact.
    players = list(current['players'])
    ours = players[seat]
    members = [*ours.get('hand', []), *({'serial': s, 'id': c} for s,c in extra.items())]
    players[seat] = {**ours, 'hand':members}
    accounting = {**observation, 'current':{**current, 'players':players}}
    return accounting if belief.public_constraints(accounting, own_deck) is not None else observation


class OwnLookingPrior(PublicDeckPrior):
    """Opt-in DH4 prior. Reuse the frozen law and its conditional sampler."""
    def proposal(self, belief, public, deck):
        return super().proposal(belief, inventory_view(belief, public, deck), deck)
