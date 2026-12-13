"""Fixed public single-action alternatives for the frozen-A loss census."""
from .agents import validate_action

MECHANISMS=('attack_damage','damage_target','energy_before_finish','bench_before_finish','draw_before_finish')


def active_card(player):
    return next((card for card in player['active'] if card),None)


def score_options(obs,meta,actual):
    """Return comparable menu opportunities with one legal, deterministic alternative."""
    result={}; select=obs.get('select'); pos=obs.get('current')
    if not select or not pos or pos['turn']<=0 or pos['result']>=0 or (select['minCount'],select['maxCount'])!=(1,1):
        return result
    if len(actual)!=1 or len(select['option'])<2:
        return result
    cards,attacks=meta; seat=pos['yourIndex']; ours,theirs=pos['players'][seat],pos['players'][1-seat]
    options=select['option']; actual_index=actual[0]; chosen=options[actual_index]; context=select['context']; foe=active_card(theirs)
    known=lambda option: cards[(ours.get('hand') or [])[option['index']]['id']]
    def matched(name,alt,risk):
        validate_action(obs,[alt]); result[name]={'alternative':alt,'risk':bool(risk),'picked':actual_index==alt}
    if context in (13,14,15) and chosen['type']==3:
        def target(o):
            area=o.get('area'); group=theirs['bench'] if area==5 else theirs['active'] if area==4 else []
            i=o.get('index',-1)
            return group[i] if o.get('playerIndex')==1-seat and 0<=i<len(group) else None
        exposed=[(i,target(o)) for i,o in enumerate(options) if o['type']==3 and target(o)]
        viable=[(i,c) for i,c in exposed if 0<c['hp']<=30]
        if viable and target(chosen) and any(c['hp']>30 for _,c in exposed):
            best,card=min(viable,key=lambda t:(t[1]['hp'],-int(cards[t[1]['id']]['ex']),t[0]))
            matched('damage_target',best,target(chosen)['hp']>30)
    if context!=0:
        return result
    finish=chosen['type'] in (13,14)
    attack_opts=[(i,attacks.get(o.get('attackId'),{}).get('damage') or 0) for i,o in enumerate(options) if o['type']==13]
    if finish and foe and attack_opts:
        best,damage=max(attack_opts,key=lambda t:(t[1],-t[0])); ordinary=attacks.get(chosen.get('attackId'),{}).get('damage') or 0
        if damage>=foe['hp'] and (ordinary<foe['hp'] or actual_index==best):
            matched('attack_damage',best,ordinary<foe['hp'])
    attachment=[]; basics=[]; draws=[]
    for i,o in enumerate(options):
        if o['type']==8:
            group=ours['active'] if o.get('inPlayArea')==4 else ours['bench'] if o.get('inPlayArea')==5 else []
            ix=o.get('inPlayIndex',-1); card=group[ix] if 0<=ix<len(group) else None
            if card:
                available=len(card.get('energies') or ())
                costs=[len(attacks[a]['energies']) for a in cards[card['id']]['attacks'] if a in attacks]
                if costs and available+1<=min(costs):
                    attachment.append((int(available+1==min(costs)),int(o.get('inPlayArea')==5),available,-i))
        elif o['type']==7:
            card=known(o)
            if card['basic'] and card['cardType']==0:
                basics.append((int(not card['ex']),card['hp'],-i))
            if card['cardType'] in (1,3) and ours['handCount']<=3 and ours['deckCount']>=8:
                text=' '.join(skill['text'] for skill in card.get('skills',())).lower()
                if any(f'draw {n} cards' in text for n in (3,4,5,6,7,8)) and 'opponent' not in text:
                    draws.append((int(card['cardType']==1),-i))
    for name,values,enough in [('energy_before_finish',attachment,True),('bench_before_finish',basics,len(ours['bench'])<=1),
                               ('draw_before_finish',draws,True)]:
        if values and enough:
            i=-max(values)[-1]
            if finish or i==actual_index:
                matched(name,i,finish)
    return result


def strata_fields(obs):
    pos=obs['current']; seat=pos['yourIndex']; a,b=(pos['players'][i] for i in (seat,1-seat))
    prizes=len(a['prize'])-len(b['prize'])
    active=active_card(a); energies=len(active.get('energies',[])) if active else 0
    return {'phase':min((pos['turn']-1)//4,2),'prizes':1 if prizes>0 else -1 if prizes<0 else 0,
            'resources':(int(len(a['bench'])>=2),int(energies>=2))}
