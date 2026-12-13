"""One observable retreat-and-attack route for simulated opponents."""
from collections import Counter

from .hs4_attack_continuity import energy,energy_shortfall,moves,visible_damage
from .hs4_loss_choices import active_card


class RetreatAttackResponse:
    """Prefer a visible, typed-energy knockout via a legal retreat, then resume the parent."""

    def __init__(self,parent,cards,attacks):
        self.parent=parent
        self.cards=cards
        self.attacks=attacks
        self.plan=None
        self.stats=Counter()

    def damage(self,card,foe,attack):
        return visible_damage(card,foe,attack,self.cards)

    def choose(self,view):
        current=view['current']; seat=current['yourIndex']; players=current['players']
        actor=players[seat]; front=active_card(actor); foe=active_card(players[1-seat])
        select=view['select']; options=select['option']
        if not front or not foe or foe['hp']<=0:
            return self.parent.choose(view)
        if self.plan and self.plan['turn']!=current['turn']:
            self.plan=None
        if self.plan:
            target=self.plan['serial']; attack=self.plan['attack']; context=select['context']
            if context==3:
                for i,option in enumerate(options):
                    if option['type']==3 and option['playerIndex']==seat and option['area']==5:
                        bench=actor['bench'][option['index']]
                        if bench and bench['serial']==target:
                            self.stats['switch_target']+=1
                            return [i]
            if context==0:
                if front['serial']==target:
                    self.plan=None
                    for i,option in enumerate(options):
                        if option['type']==13 and option['attackId']==attack:
                            self.stats['legal_attack_executed']+=1
                            return [i]
                elif not self.plan['retreat_ordered']:
                    for i,option in enumerate(options):
                        if option['type']==12:
                            self.plan['retreat_ordered']=True
                            self.stats['retreat']+=1
                            return [i]
                self.plan=None
        if select['context']!=0 or select['minCount']!=1 or select['maxCount']!=1:
            return self.parent.choose(view)
        retreats=[i for i,option in enumerate(options) if option['type']==12]
        if not retreats or any(option['type']==13 and self.damage(front,foe,self.attacks[option['attackId']])>=foe['hp']
                               for option in options if option.get('attackId') in self.attacks):
            return self.parent.choose(view)
        attached={}
        for i,option in enumerate(options):
            if option['type']==8 and option['area']==2 and option['inPlayArea']==5:
                card=actor['hand'][option['index']]
                spec=self.cards[card['id']]
                e=spec.get('energyType')
                if spec['cardType']==5 and type(e) is int and 1<=e<=9:
                    attached.setdefault(option['inPlayIndex'],[]).append((i,e))
        routes=[]
        for pos,bench in enumerate(actor['bench']):
            if not bench or bench['hp']<=0:
                continue
            units=energy(bench)
            for aid,move in moves(bench,self.cards,self.attacks):
                damage=self.damage(bench,foe,move)
                if damage<foe['hp']:
                    continue
                costs=tuple(sorted(move['energies'] or ()))
                short=energy_shortfall(costs,units)
                if not short:
                    routes.append((0,-damage,pos,aid,retreats[0]))
                elif short==1:
                    for i,e in attached.get(pos,()):
                        if not energy_shortfall(costs,tuple(sorted((*units,e)))):
                            routes.append((1,-damage,pos,aid,i))
        if not routes:
            return self.parent.choose(view)
        attach,_,pos,attack,first=min(routes)
        self.plan={'turn':current['turn'],'serial':actor['bench'][pos]['serial'],'attack':attack,'retreat_ordered':not attach}
        self.stats['route_begun']+=1
        self.stats['attach' if attach else 'retreat']+=1
        return [first]
