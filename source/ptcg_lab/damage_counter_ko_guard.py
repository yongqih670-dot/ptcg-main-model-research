"""Public opportunity screen for a single threat-aware damage allocation rule."""
from collections import Counter
from itertools import combinations

from ptcg_lab.damage_counter_plan import enemy_targets


def feasible_groups(view, cards):
    menu = view['select']
    if menu['context'] != 14 or menu['minCount'] != 1 or menu['maxCount'] != 1:
        return []
    budget = menu['remainDamageCounter']
    if not 2 <= budget <= 12:
        return []
    targets = [target for target in enemy_targets(view, cards) if (target.hp + 9) // 10 <= budget]
    if not 2 <= len(targets) <= 12:
        return []
    return [group for count in range(1, len(targets) + 1) for group in combinations(targets, count)
            if sum((target.hp + 9) // 10 for target in group) <= budget]


def attack_cost_missing(cost, energies):
    colored = Counter(energy for energy in cost if energy != 0)
    missing = sum((colored - Counter(energies)).values())
    return max(missing, len(cost) - len(energies))


def exposed_prizes(damage, spread, active, bench, cards):
    def worth(card):
        info = cards[card['id']]
        return 3 if info.get('megaEx') else 2 if info.get('ex') else 1

    # Printed damage and a possible gust are a public pressure flag. The
    # native judge handles damage modifiers, access to gust and legal sequencing.
    options = []
    for target in (*active, *bench):
        front_prizes = worth(target) if 0 < target['hp'] <= damage else 0
        remaining_bench = [card for card in bench if card['serial'] != target['serial']]
        if target in bench:
            remaining_bench.extend(active)
        spread_prizes = max((sum(worth(card) for card in group)
                             for count in range(1, len(remaining_bench) + 1)
                             for group in combinations(remaining_bench, count)
                             if sum((card['hp'] + 9) // 10 * 10 for card in group) <= spread), default=0)
        options.append(front_prizes + spread_prizes)
    return max(options, default=0)


def public_pressure(view, cards, attacks):
    cur = view['current']
    us, enemy = cur['players'][cur['yourIndex']], cur['players'][1 - cur['yourIndex']]
    if enemy['hand'] is not None:
        raise ValueError('Threat features require a player-visible observation')
    active = [card for card in us['active'] if card]
    bench = [card for card in us['bench'] if card]
    enemy_active = [card for card in enemy['active'] if card]
    enemy_board = [*enemy_active, *(card for card in enemy['bench'] if card)]
    ids = {card['id'] for card in enemy_board}

    def dangerous(metadata, pokemon, maximum_missing):
        answer = []
        for attack_id in metadata.get('attacks', []):
            attack = attacks[attack_id]
            damage, spread = attack.get('damage') or 0, 60 if attack_id == 154 else 0
            if damage < 120 or attack_cost_missing(attack['energies'], pokemon['energies']) > maximum_missing:
                continue
            if exposed_prizes(damage, spread, active, bench, cards) >= 2:
                answer.append(attack_id)
        return answer

    charged = {card['serial']: moves for card in enemy_board if (moves := dangerous(cards[card['id']], card, 0))}
    pivots = {card['serial']: successors for card in enemy_board if (successors := [
        next_id for next_id in sorted(ids) if cards[next_id].get('evolvesFrom') == cards[card['id']]['name']
        and dangerous(cards[next_id], card, 2)])}
    gust_spread_front = sorted(card['serial'] for card in enemy_active if 154 in charged.get(card['serial'], [])
                               and any(0 < prey['hp'] <= 200 and cards[prey['id']].get('ex') for prey in bench))
    return {'charged': charged, 'evolution_pivots': pivots, 'gust_spread_front': gust_spread_front}


def choose_groups(groups, baseline_KO, baseline_prizes, remaining_prizes, pressure):
    """Select a matched prize-only comparator and one threat-first policy."""
    baseline = set(baseline_KO)
    critical = set(pressure['charged']) | set(pressure['evolution_pivots'])
    front = set(pressure['gust_spread_front'])
    target_values = {target.serial: target.prizes for group in groups for target in group}
    shared_prizes = max(0, baseline_prizes - sum(target_values.get(serial, 0) for serial in baseline))

    def serials(group):
        return {t.serial for t in group}

    def prizes(group):
        return min(remaining_prizes, shared_prizes + sum(t.prizes for t in group))

    def simple(group):
        return (-prizes(group), -len(group), sum((t.hp + 9) // 10 for t in group), tuple(t.option for t in group))

    choices = [group for group in groups if serials(group) != baseline and prizes(group) >= baseline_prizes]
    generic = min(choices, key=simple, default=())
    safe = []
    for group in choices:
        ko = serials(group)
        new_threats = (ko - baseline) & critical
        if (baseline & critical) - ko:
            continue
        if prizes(group) == baseline_prizes and not new_threats:
            continue
        if front - ko and not new_threats and prizes(group) < remaining_prizes:
            continue
        safe.append(group)
    guarded = min(safe, key=lambda group: (-len(serials(group) & critical), *simple(group)), default=())
    return generic, guarded


def group_plan(group):
    return tuple(target.serial for target in sorted(group, key=lambda t: ((t.hp + 9) // 10, -t.prizes, t.option))
                 for _ in range((target.hp + 9) // 10))
