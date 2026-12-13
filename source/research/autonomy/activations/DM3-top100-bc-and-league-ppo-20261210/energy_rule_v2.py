from functools import lru_cache


def matches(cost,energy):
    return cost==0 or cost==energy or energy==10 or (energy==11 and cost in (5,7))


@lru_cache(maxsize=8192)
def energy_shortfall(cost,energy):
    """Minimum missing units, allowing colorless and public special-energy restrictions."""
    # Cover the most restrictive costs first. The small matching handles overlapping special colors.
    unit_match={}
    ranked=sorted(range(len(cost)),key=lambda i:sum(matches(cost[i],unit) for unit in energy))
    def augment(i,seen):
        for j,unit in enumerate(energy):
            if j in seen or not matches(cost[i],unit):
                continue
            seen.add(j)
            if j not in unit_match or augment(unit_match[j],seen):
                unit_match[j]=i
                return True
        return False
    for i in ranked:
        augment(i,set())
    return len(cost)-len(unit_match)


def energy(card):
    return tuple(sorted(card.get('energies') or ()))


PHANTOM_COST=(2,5)


ATTACH=8


DRAGAPULT=121


def card_target(option,player):
    area=option.get('inPlayArea')
    if area not in (4,5):
        return None
    cards=player['active' if area==4 else 'bench']
    i=option.get('inPlayIndex',-1)
    return cards[i] if 0<=i<len(cards) else None


BASIC_ENERGIES=frozenset(range(1,9))


def at_payment_root(view):
    menu=view.get('select')
    if not menu or menu['context']!=0:
        return False
    current=view['current']
    own=current['players'][current['yourIndex']]
    active=next((c for c in own['active'] if c),None)
    return bool(active and active['id']==DRAGAPULT and active['hp']>0
                and not own.get('asleep') and not own.get('paralyzed')
                and energy_shortfall(PHANTOM_COST,energy(active))==1)


_PUBLIC_EX_IDS = frozenset((
    24, 29, 30, 37, 40, 44, 46, 52, 63, 75, 79, 80, 83, 84, 96, 99, 107, 108, 117,
    121, 125, 130, 138, 139, 140, 141, 150, 153, 154, 161, 176, 179, 184, 189, 190,
    193, 198, 205, 207, 210, 223, 229, 231, 232, 236, 239, 241, 243, 244, 246, 248,
    249, 259, 269, 272, 283, 293, 299, 302, 306, 313, 316, 320, 326, 328, 329, 331,
    336, 337, 340, 357, 369, 372, 381, 389, 404, 407, 424, 431, 447, 455, 458, 471,
    481, 509, 515, 525, 527, 547, 561, 573, 583, 598, 618, 631, 641, 648, 652, 662,
    678, 687, 695, 723, 737, 747, 754, 756, 766, 772, 781, 790, 795, 806, 813, 828,
    835, 849, 861, 868, 886, 896, 904, 911, 919, 928, 932, 939, 944, 951, 954, 957,
    962, 968, 969, 975, 979, 984, 988, 990, 993, 997, 1002, 1006, 1022, 1026, 1031,
    1040, 1056, 1062, 1064, 1071, 1275, 1287, 1294, 1307, 1313, 1334, 1335, 1343,
    1347, 1358, 1369, 1379, 1386, 1389, 1396, 1406,
))


def choose_active_energy(view,original):
    """Use an already legal basic manual attachment to pay the printed missing color."""
    if len(original)!=1 or not at_payment_root(view):
        return None
    menu=view['select']['option']
    cur=view['current']
    player=cur['players'][cur['yourIndex']]
    front=next(c for c in player['active'] if c)
    action=menu[original[0]]
    hand=player.get('hand') or ()
    index=action.get('index',-1)
    if (action.get('type')!=ATTACH or action.get('area')!=2 or not 0<=index<len(hand)
            or hand[index]['id'] not in BASIC_ENERGIES):
        return None

    opp = cur['players'][1 - cur['yourIndex']]
    if any(c and c.get('id') == 345 and c.get('hp', 0) > 0 for c in opp['active']):
        return None
    if action.get('inPlayArea') == 5:
        original_target = card_target(action, player)
        if (original_target and original_target.get('id') != DRAGAPULT
                and original_target.get('id') not in _PUBLIC_EX_IDS
                and any(c and c.get('id') in (344, 345) for c in (*opp['active'], *opp['bench']))):
            return None

    def fills(option):
        k=option.get('index',-1)
        return bool(option.get('type')==ATTACH and option.get('area')==2 and option.get('inPlayArea')==4
                    and 0<=k<len(hand) and hand[k]['id'] in PHANTOM_COST
                    and not energy_shortfall(PHANTOM_COST,tuple(sorted((*energy(front),hand[k]['id'])))))

    if fills(action):
        return None
    candidate=min((i for i,o in enumerate(menu) if fills(o)),key=lambda i:(menu[i]['index']!=index,i),default=None)
    if candidate is None:
        return None
    target=card_target(action,player)
    return {'action':[candidate],'color':hand[menu[candidate]['index']]['id'],'recipient':front['serial'],
            'old_energy':hand[index]['id'],'original_recipient':target['serial'] if target else None,
            'originally_same_card':menu[candidate]['index']==index}


def basic_manual(view, action):
    if len(action) != 1 or view['select']['context'] != 0:
        return False
    option = view['select']['option'][action[0]]
    if option['type'] != ATTACH or option.get('area') != 2:
        return False
    cur = view['current']
    hand = cur['players'][cur['yourIndex']]['hand']
    i = option.get('index', -1)
    return 0 <= i < len(hand) and hand[i]['id'] in BASIC_ENERGIES
