"""Pre-action question: does the guarded allocation finish clearing a live species?"""
from collections import defaultdict


def evolution_sources(cards):
    return frozenset(data['evolvesFrom'] for data in cards.values() if data.get('evolvesFrom'))


def live_lines(enemy, cards, evolvable):
    by_species = defaultdict(set)
    for zone in ('active', 'bench'):
        for pokemon in enemy[zone]:
            if not pokemon or pokemon['hp'] <= 0:
                continue
            name = cards[pokemon['id']]['name']
            if name in evolvable:
                by_species[name].add(pokemon['serial'])
    return dict(by_species)


def can_clear(lines, feasible):
    return any(any(members <= {target.serial for target in group} for members in lines.values()) for group in feasible)


def newly_cleared_lines(lines, original_ko, guarded_ko):
    original, candidate = set(original_ko), set(guarded_ko)
    if not original <= candidate:
        return []
    return sorted(name for name, members in lines.items() if members <= candidate and not members <= original)
