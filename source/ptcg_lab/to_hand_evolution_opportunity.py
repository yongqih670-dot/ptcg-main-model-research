"""Propose a visible evolution that unlocks a stronger attack using current resources."""
from .to_hand_attack_opportunity import best_attack


def candidate(obs,cards,attacks):
    cur,menu=obs['current'],obs['select']
    seat=cur['yourIndex']
    own=cur['players'][seat]
    if (menu['context']!=7 or menu['deck'] is not None or (menu['minCount'],menu['maxCount'])!=(1,1)
            or cur['turn']<=2 or (((cur['turn']+1)^cur['firstPlayer'])&1)!=seat
            or own.get('asleep') or own.get('paralyzed') or len(own['active'])!=1 or not own['active'][0]):
        return None
    active=own['active'][0]
    if active.get('appearThisTurn') or any(t not in range(1,10) for t in active['energies']):
        return None
    stage=cards.get(active['id'],{})
    name=stage.get('name')
    if not name:
        return None
    hand=[cards.get(card['id'],{}) for card in own.get('hand') or []]
    rare_candy=any(m.get('name')=='Rare Candy' for m in hand)
    direct_predecessor_names={m['name'] for m in cards.values()
        if m.get('stage1') and m.get('evolvesFrom')==name}
    def reachable(target):
        return (target.get('evolvesFrom')==name or (rare_candy and stage.get('basic') and target.get('stage2')
                and target.get('evolvesFrom') in direct_predecessor_names))
    energy=list(active['energies'])
    available=[energy]
    if not cur['energyAttached']:
        available.extend(energy+[m['energyType']] for m in hand if m.get('cardType')==5 and m.get('energyType') in range(1,10))
    def payable(metadata):
        options=[attacks[x] for x in metadata.get('attacks',[]) if x in attacks]
        return max(best_attack(options,resources) for resources in available)
    current=max([payable(stage),*(payable(m) for m in hand if reachable(m))])
    shown=cur.get('looking') or []
    chosen=[]
    for i,opt in enumerate(menu['option']):
        pos=opt.get('index',-1)
        if (opt.get('type')!=3 or opt.get('area')!=12 or opt.get('playerIndex')!=seat or
                not 0<=pos<len(shown) or not shown[pos]):
            continue
        card=shown[pos]['id']
        meta=cards.get(card,{})
        if not reachable(meta):
            continue
        value=payable(meta)
        if value>=100 and value-current>=50:
            chosen.append((value-current,i,card,value))
    if not chosen:
        return None
    benefit,i,card,value=max(chosen,key=lambda row:(row[0],-row[1]))
    return {'option':i,'card':card,'base_potential_damage':current,'candidate_potential_damage':value,
            'potential_gain':benefit,'active_card':active['id']}
