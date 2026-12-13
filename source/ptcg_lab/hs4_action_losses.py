"""Deterministic one-action alternatives for the frozen-A public replay study."""
from .agents import validate_action
from .hs4_attack_continuity import energy, energy_shortfall, moves, nominal_prizes
from .hs4_loss_choices import active_card

DREEPY, DRAKLOAK, DRAGAPULT, BUDEW = 119, 120, 121, 235
DRAGON_LINE = {DREEPY, DRAKLOAK, DRAGAPULT}
FAMILIES = ('start_budew_second', 'search_dreepy', 'recon_before_evolve',
            'allocate_matching_energy', 'promote_ready_attacker', 'hammer_disable_active')


def field_card(player, area, index):
    zone = {2: 'hand', 3: 'discard', 4: 'active', 5: 'bench'}.get(area)
    if zone is None:
        return None
    zone = player.get(zone) or ()
    return zone[index] if 0 <= index < len(zone) else None


def owned_choice(option, seat, areas):
    return option.get('playerIndex') == seat and option.get('area') in areas and option['type'] == 3


def ready_damage(card, units, cards, attacks):
    return max((move['damage'] for _, move in moves(card, cards, attacks)
                if not energy_shortfall(tuple(move['energies'] or ()), tuple(units))), default=0)


def attachment_value(card, kind, cards, attacks):
    units = energy(card)
    before = ready_damage(card, units, cards, attacks)
    after = ready_damage(card, (*units, kind), cards, attacks)
    if after >= 60 and after > before:
        return 2, after
    # Only the missing printed colors of the deck's main attack count as preparation.
    if card['id'] in DRAGON_LINE and kind in (2, 5):
        short = energy_shortfall((2, 5), units)
        if energy_shortfall((2, 5), (*units, kind)) < short:
            return 1, 2 - short
    return 0, 0


def alternatives(obs, actual, cards, attacks):
    """Return an opportunity whenever this fixed rule can propose a legal action."""
    cur, menu = obs['current'], obs['select']
    seat, turn = cur['yourIndex'], cur['turn']
    own, foe = cur['players'][seat], cur['players'][1-seat]
    context, options = menu['context'], menu['option']
    hand = own.get('hand') or ()
    result = {}

    def offer(family, chosen):
        validate_action(obs, chosen)
        result[family] = chosen

    if context == 1 and cur['firstPlayer'] == 1-seat and len(options) > 1:
        starters = [(i, hand[o['index']]['id']) for i, o in enumerate(options) if owned_choice(o, seat, (2,))]
        budew = [i for i, card in starters if card == BUDEW]
        if budew and any(card != BUDEW for _, card in starters):
            offer('start_budew_second', actual if actual[0] in budew else [budew[0]])
        return result

    effect = (menu.get('effect') or {}).get('id')
    bench = [card for card in own['bench'] if card]
    board = [card for card in [*own['active'], *bench] if card]
    if (1 <= turn <= 6 and context in (5, 7) and effect in (1086, 1121, 1152) and len(bench) <= 3
            and sum(card['id'] in DRAGON_LINE for card in board) <= 1
            and not any(card['id'] == DREEPY for card in hand)):
        deck = menu.get('deck') or ()
        locators = [i for i, o in enumerate(options) if owned_choice(o, seat, (1,)) and 0 <= o['index'] < len(deck) and deck[o['index']]
                    and deck[o['index']]['id'] == DREEPY]
        if locators:
            if any(i in locators for i in actual):
                offer('search_dreepy', actual)
            elif not actual and menu['minCount'] == 0 and menu['maxCount'] >= 1:
                offer('search_dreepy', [locators[0]])
            elif actual:
                offer('search_dreepy', [*actual[:-1], locators[0]])
        return result

    if (menu['minCount'], menu['maxCount'], len(actual)) != (1, 1, 1) or len(options) < 2:
        return result
    pick = actual[0]
    chosen = options[pick]
    if context == 0:
        recon = [(i, field_card(own, option['area'], option['index'])) for i, option in enumerate(options)
                 if option['type'] == 10]
        recon = [(i, card) for i, card in recon if card and card['id'] == DRAKLOAK]
        if recon and own['deckCount'] >= 5:
            if any(i == pick for i, _ in recon):
                can_evolve = any(o['type'] == 9 and field_card(own, o['inPlayArea'], o['inPlayIndex']) == card
                                 and o.get('area') == 2 and hand[o['index']]['id'] == DRAGAPULT
                                 for o in options for i, card in recon if i == pick)
                if can_evolve:
                    offer('recon_before_evolve', actual)
            if chosen['type'] == 9 and chosen.get('area') == 2 and hand[chosen['index']]['id'] == DRAGAPULT:
                target = field_card(own, chosen['inPlayArea'], chosen['inPlayIndex'])
                for i, card in recon:
                    if card == target:
                        offer('recon_before_evolve', [i])
                        break
        if chosen['type'] == 8 and chosen.get('area') == 2:
            printed = cards[hand[chosen['index']]['id']]
            if printed['cardType'] == 5:
                ranked = []
                for i, o in enumerate(options):
                    if o['type'] == 8 and o.get('area') == 2 and o['index'] == chosen['index']:
                        target = field_card(own, o['inPlayArea'], o['inPlayIndex'])
                        if target:
                            ranked.append((attachment_value(target, printed['energyType'], cards, attacks), i))
                if ranked:
                    best, alt = max(ranked, key=lambda row: (row[0], row[1] == pick, -row[1]))
                    prior = next(value for value, i in ranked if i == pick)
                    if best[0] > 0 and any(value[0] == 0 for value, _ in ranked):
                        offer('allocate_matching_energy', [alt] if prior[0] == 0 else actual)
    elif context == 4 and owned_choice(chosen, seat, (5,)) and not active_card(own):
        pool = [(i, field_card(own, 5, o['index'])) for i, o in enumerate(options) if owned_choice(o, seat, (5,))]
        pool = [(i, card, ready_damage(card, energy(card), cards, attacks)) for i, card in pool if card]
        selected = next((x for x in pool if x[0] == pick), None)
        if selected:
            _, selected_card, selected_damage = selected
            qualifying = [(i, card, damage) for i, card, damage in pool if damage >= 60
                          and not (len(foe['prize']) <= nominal_prizes(card, cards) < 4
                                   and nominal_prizes(selected_card, cards) < nominal_prizes(card, cards))]
            if qualifying and selected_damage >= 60:
                offer('promote_ready_attacker', actual)
            elif qualifying and cards[selected_card['id']]['retreatCost'] > 0:
                index, _, _ = max(qualifying, key=lambda x: (x[2], x[1]['hp'], -x[0]))
                offer('promote_ready_attacker', [index])
    elif context == 30 and effect == 1120 and chosen['type'] == 6:
        front = active_card(foe)
        if front:
            attached = front.get('energyCards') or ()
            original = energy(front)
            kinds = tuple(cards[card['id']]['energyType'] for card in attached)
            basic = all(cards[card['id']]['cardType'] == 5 for card in attached)
            damage = ready_damage(front, original, cards, attacks)
            if basic and tuple(sorted(kinds)) == original and damage >= 60:
                disabling = []
                for i, o in enumerate(options):
                    ix = o.get('energyIndex', -1)
                    if (o['type'] == 6 and o.get('playerIndex') == 1-seat and o.get('area') == 4
                            and o.get('count') == 1 and 0 <= ix < len(kinds)):
                        later = ready_damage(front, (*kinds[:ix], *kinds[ix+1:]), cards, attacks)
                        if later < damage:
                            disabling.append((later, i))
                if disabling and len(disabling) < len(options):
                    offer('hammer_disable_active', actual if any(i == pick for _, i in disabling) else [min(disabling)[1]])
    return result


def situation(obs, cards, attacks):
    current = obs['current']
    seat, turn = current['yourIndex'], current['turn']
    ours, theirs = current['players'][seat], current['players'][1-seat]
    front = active_card(ours)
    ready = bool(front and ready_damage(front, energy(front), cards, attacks) >= 60)
    prize_delta = len(ours['prize']) - len(theirs['prize'])
    pipeline = any(card and card['id'] in DRAGON_LINE for card in (*ours['active'], *ours['bench']))
    return (min((turn+1)//4, 3), (prize_delta > 0)-(prize_delta < 0), int(ready), int(pipeline),
            int(ours['handCount'] >= 4))
