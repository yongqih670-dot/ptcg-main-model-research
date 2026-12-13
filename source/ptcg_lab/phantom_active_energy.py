"""Complete a current Phantom Dive by changing one already selected hand attachment."""
from ptcg_lab.hs4_attack_continuity import energy,energy_shortfall
from ptcg_lab.phantom_reserve_energy import ATTACH,DRAGAPULT,PHANTOM_COST,card_target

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


def scan_manual_choices(episode,seat):
    steps=episode['steps']
    total=0
    scope=0
    hits=[]
    for i,nodes in enumerate(steps[:-1]):
        node=nodes[seat]
        if node['status']!='ACTIVE' or not node['observation']:
            continue
        view=node['observation']
        menu=view.get('select')
        if not menu or menu['context']!=0:
            continue
        selected=steps[i+1][seat]['action']
        if isinstance(selected,dict):
            selected=selected['action']
        if not selected or len(selected)!=1:
            continue
        raw=menu['option'][selected[0]]
        if raw.get('type')!=ATTACH or raw.get('area')!=2:
            continue
        total+=1
        if at_payment_root(view):
            scope+=1
        alternate=choose_active_energy(view,selected)
        if alternate:
            hits.append({'step':i,'base':selected,'alternative':alternate})
    return {'manual_attach':total,'in_scope':scope,'opportunities':hits}
