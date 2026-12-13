"""Redirect the same hand attachment to the first reserve it fully funds."""
from ptcg_lab.hs4_attack_continuity import energy,energy_shortfall

PHANTOM_COST=(2,5)
ATTACH=8
DRAGAPULT=121


def has_phantom(card):
    return bool(card and card['id']==DRAGAPULT and card['hp']>0
                and not energy_shortfall(PHANTOM_COST,energy(card)))


def card_target(option,player):
    area=option.get('inPlayArea')
    if area not in (4,5):
        return None
    cards=player['active' if area==4 else 'bench']
    i=option.get('inPlayIndex',-1)
    return cards[i] if 0<=i<len(cards) else None


def choose_reserve(view,original):
    """Return one visible alternative, or no proposal to change the original action."""
    menu=view.get('select')
    if not menu or menu['context']!=0 or len(original)!=1:
        return None
    cur=view['current']
    player=cur['players'][cur['yourIndex']]
    i=original[0]
    option=menu['option'][i]
    if option.get('type')!=ATTACH or option.get('area')!=2:
        return None
    front=next((c for c in player['active'] if c),None)
    if not has_phantom(front) or any(has_phantom(c) for c in player['bench']):
        return None
    cards=player.get('hand') or []
    index=option.get('index',-1)
    if not 0<=index<len(cards) or cards[index]['id'] not in PHANTOM_COST:
        return None
    color=cards[index]['id']

    def completes(target):
        return bool(target and target.get('id')==DRAGAPULT and target['hp']>0
                    and energy_shortfall(PHANTOM_COST,energy(target))==1
                    and not energy_shortfall(PHANTOM_COST,tuple(sorted((*energy(target),color)))))

    if completes(card_target(option,player)):
        return None
    candidates=[]
    for j,alternative in enumerate(menu['option']):
        if (alternative.get('type')==ATTACH and alternative.get('area')==2 and alternative.get('index')==index
                and alternative.get('inPlayArea')==5):
            target=card_target(alternative,player)
            if completes(target):
                candidates.append((-target['hp'],j,target))
    if not candidates:
        return None
    _,proposal,target=min(candidates,key=lambda row:row[:2])
    old=card_target(option,player)
    return {'action':[proposal],'color':color,'recipient':target['serial'],'recipient_hp':target['hp'],
            'recipient_energy_before':list(energy(target)),'current_attacker':front['serial'],
            'original_recipient':old['serial'] if old else None,'originally_attaches_to_ready_front':bool(old and old['serial']==front['serial'])}
