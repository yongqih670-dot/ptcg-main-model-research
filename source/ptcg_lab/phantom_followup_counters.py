"""Use redundant Phantom Dive counters to prepare one more later bench prize."""
from collections import Counter
from itertools import combinations

from ptcg_lab.damage_counter_plan import effect_identity, enemy_targets


def phantom_prompt(view):
    menu = view.get('select')
    if not menu or menu['context'] != 14 or menu['minCount'] != 1 or menu['maxCount'] != 1:
        return False
    if not 1 <= menu['remainDamageCounter'] <= 6:
        return False
    cur = view['current']
    own = cur['players'][cur['yourIndex']]
    effect = menu.get('effect') or {}
    return bool(any(card and card['hp'] > 0 and card['id'] == 121 and card['serial'] == effect.get('serial')
                    and {2,5} <= set(card['energies']) for card in own['active']))


def bench_prize_capacity(remaining):
    live = [(hp, score) for hp, score in remaining if 0 < hp <= 6]
    return max((sum(score for _, score in group) for length in range(1, len(live)+1)
                for group in combinations(live,length) if sum(hp for hp, _ in group) <= 6), default=0)


def extra_counter_plan(view, metadata, original):
    """Keep the realized current KO, and move only counters redundant for it."""
    if len(original) != view['select']['remainDamageCounter']:
        return None
    targets = {target.serial:target for target in enemy_targets(view,metadata)
               if view['select']['option'][target.option]['area'] == 5}
    if not set(original) <= targets.keys():
        return None
    required = {serial:(p.hp+9)//10 for serial,p in targets.items()}
    given = Counter(original)
    excess = {serial:count-required[serial] for serial,count in given.items() if count>required[serial]}
    if not excess:
        return None
    health = {serial:need-given[serial] for serial,need in required.items() if need>given[serial]}
    now = bench_prize_capacity((hp,targets[serial].prizes) for serial,hp in health.items())
    variants = []
    for receiver,hp in health.items():
        max_moved = min(hp-1,sum(excess.values()))
        for moved in range(1,max_moved+1):
            better = bench_prize_capacity((left-(moved if serial==receiver else 0), targets[serial].prizes)
                                          for serial,left in health.items())
            if better>now:
                variants.append((-better,moved,targets[receiver].option,receiver))
    if not variants:
        return None
    better,moved,_,recipient = min(variants)
    used = Counter()
    took = 0
    finished = []
    for serial in original:
        used[serial] += 1
        if took < moved and used[serial] > required[serial]:
            finished.append(recipient)
            took += 1
        else:
            finished.append(serial)
    return {'program':finished,'recipient':recipient,'moves':moved,'before':now,'after':-better,
            'projected_existing_KO':sorted(serial for serial,count in given.items() if count>=required[serial])}


def recorded_allocations(episode, seat, metadata):
    """Development and census readout for the frozen policy's original root sequence."""
    states = episode['steps']
    previous = None
    state = None
    for i,nodes in enumerate(states[:-1]):
        node = nodes[seat]
        if node['status'] != 'ACTIVE':
            if any(x['status']=='ACTIVE' for x in nodes):
                if state:
                    yield state
                    state = None
                previous = None
            continue
        view = node['observation']
        if not view or not phantom_prompt(view):
            if state:
                yield state
                state = None
            previous = None
            continue
        identity = effect_identity(view)
        if identity != previous:
            if state:
                yield state
            state = {'step':i,'view':view,'program':[]}
        previous = identity
        choice = states[i+1][seat]['action']
        if isinstance(choice,dict):
            choice = choice['action']
        if not choice or len(choice)!=1:
            continue
        option = view['select']['option'][choice[0]]
        if option.get('area') != 5 or option.get('playerIndex') != 1-seat:
            continue
        enemy = view['current']['players'][1-seat]
        card = enemy['bench'][option['index']]
        if card:
            state['program'].append(card['serial'])
    if state:
        yield state
