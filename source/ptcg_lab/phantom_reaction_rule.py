"""Avoid a visible one-hit knockout when choosing an equivalent new active."""
from .hs4_attack_continuity import energy, energy_shortfall, nominal_prizes, visible_damage
from .hs4_loss_choices import active_card


def ready_damage(attacker, target, cards, attacks):
    supplied = energy(attacker)
    return max((visible_damage(attacker, target, attack, cards)
                for aid in cards[attacker['id']].get('attacks') or ()
                for attack in (attacks[aid],)
                if attack.get('damage') and not energy_shortfall(tuple(sorted(attack['energies'] or ())), supplied)),
               default=0)


def opportunity(view, baseline, cards, attacks):
    """Return the public promotion family, comparable scope, and alternate."""
    menu = view.get('select')
    if not menu or menu['context']!=4 or len(baseline)!=1:
        return False, False, None
    cur = view['current']
    seat = cur['yourIndex']
    ours, enemy = cur['players'][seat], cur['players'][1-seat]
    attacker = active_card(enemy)
    choices = menu['option']

    def target(option):
        if option['type']!=3 or option.get('area')!=5 or option.get('playerIndex')!=seat:
            return None
        pokemon = ours['bench'][option['index']]
        return pokemon if pokemon and pokemon['hp']>0 else None

    original = target(choices[baseline[0]])
    if not original or not attacker:
        return True, False, None
    own_damage = ready_damage(original, attacker, cards, attacks)
    if own_damage<=0:
        return True, False, None
    original_prizes = nominal_prizes(original, cards)
    candidates = []
    for index, choice in enumerate(choices):
        if index==baseline[0]:
            continue
        alternate = target(choice)
        if not alternate or nominal_prizes(alternate, cards)>original_prizes:
            continue
        damage = ready_damage(alternate, attacker, cards, attacks)
        if damage<own_damage:
            continue
        counter_damage = ready_damage(attacker, alternate, cards, attacks)
        candidates.append((alternate['hp']-counter_damage, damage, index, alternate, counter_damage))
    if not candidates:
        return True, False, None
    original_counter = ready_damage(attacker, original, cards, attacks)
    margin, damage, index, alternate, counter_damage = max(candidates, key=lambda row: (row[0],row[1],-row[2]))
    if original_counter<original['hp'] or margin<=0:
        return True, True, None
    return True, True, {'action':[index],'candidate_serial':alternate['serial'],'baseline_serial':original['serial'],
                        'opponent_serial':attacker['serial'],'baseline_hp':original['hp'],
                        'baseline_counter_damage':original_counter,'candidate_hp':alternate['hp'],
                        'candidate_counter_damage':counter_damage,'baseline_ready_damage':own_damage,
                        'candidate_ready_damage':damage}


def native_mechanics(arms, alternative):
    base, candidate = (arms[tag].get('first_step_front') for tag in ('base','guarded'))
    return bool(base and candidate and base['serial']==alternative['baseline_serial']
                and candidate['serial']==alternative['candidate_serial']
                and base['hp']==alternative['baseline_hp'] and candidate['hp']==alternative['candidate_hp'])
