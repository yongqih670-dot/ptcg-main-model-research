"""Identify a visible card pick that could unlock a stronger current-turn attack."""
from collections import Counter


def affordable(cost, energy):
    required=Counter(x for x in cost if x)
    available=Counter(energy)
    if any(x not in range(1,10) for x in available):
        return False
    return len(energy)>=len(cost) and not (required-available)


def best_attack(options,energy):
    return max((a.get('damage') or 0 for a in options if affordable(a['energies'],energy)),default=0)


def candidate(obs,cards,attacks):
    cur,menu=obs['current'],obs['select']
    seat=cur['yourIndex']
    own=cur['players'][seat]
    if (menu['context']!=7 or menu['deck'] is not None or menu['minCount']!=1 or menu['maxCount']!=1
            or cur['turn']<=1 or (((cur['turn']+1)^cur['firstPlayer'])&1)!=seat or cur['energyAttached']
            or own.get('asleep') or own.get('paralyzed') or len(own['active'])!=1 or not own['active'][0]):
        return None
    active=own['active'][0]
    available=[attacks[attack] for attack in cards.get(active['id'],{}).get('attacks',[]) if attack in attacks]
    energy=list(active['energies'])
    if not available or any(t not in range(1,10) for t in energy):
        return None
    def attached_type(c):
        meta=cards.get(c['id'],{})
        t=meta.get('energyType')
        if meta.get('cardType')==5 and t in range(1,10):
            return t
        return None
    from_hand={t for card in own.get('hand') or [] if (t:=attached_type(card)) is not None}
    current=max([best_attack(available,energy),*(best_attack(available,energy+[t]) for t in from_hand)])
    looking=cur.get('looking') or []
    choices=[]
    for index,opt in enumerate(menu['option']):
        shown=opt.get('index',-1)
        if (opt.get('type')!=3 or opt.get('area')!=12 or opt.get('playerIndex')!=seat
                or not 0<=shown<len(looking) or not looking[shown]):
            continue
        card=looking[shown]
        t=attached_type(card)
        if t is not None and t not in from_hand:
            new=best_attack(available,energy+[t])
            if new>=100 and new-current>=50:
                choices.append((new-current,index,card['id'],t,new))
    if not choices:
        return None
    benefit,i,card,t,value=max(choices,key=lambda r:(r[0],-r[1]))
    return {'option':i,'card':card,'type':t,'base_potential_damage':current,'candidate_potential_damage':value,
            'potential_gain':benefit,'active_card':active['id']}
