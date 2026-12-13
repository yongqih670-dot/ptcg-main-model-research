"""Complete one native-legal own Switch into an already powered attack."""
from collections import Counter

from .hs4_attack_continuity import energy,energy_shortfall,moves,visible_damage
from .hs4_loss_choices import active_card


class OwnSwitchAttackResponse:
    """Preserve the retreat responder, adding only own Switch and its target."""

    def __init__(self,parent,cards,attacks):
        self.parent=parent
        self.cards=cards
        self.attacks=attacks
        self.pending=None
        self.stats=Counter()

    def knockout_attack(self,pokemon,foe):
        candidates=[]
        if pokemon and pokemon['hp']>0:
            supplied=energy(pokemon)
            for attack,move in moves(pokemon,self.cards,self.attacks):
                damage=visible_damage(pokemon,foe,move,self.cards)
                if damage>=foe['hp'] and not energy_shortfall(tuple(sorted(move['energies'] or ())),supplied):
                    candidates.append((-damage,attack,pokemon['serial']))
        return min(candidates,default=None)

    def choose(self,view):
        cur=view['current']; seat=cur['yourIndex']; mine,opponent=cur['players'][seat],cur['players'][1-seat]
        front,foe=active_card(mine),active_card(opponent); selection=view['select']; options=selection['option']
        context=selection['context']; parent_pending=self.parent.plan is not None
        if self.pending and self.pending[0]!=cur['turn']:
            self.pending=None
        if not front or not foe or foe['hp']<=0 or parent_pending:
            return self.parent.choose(view)
        if context==3 and selection['minCount']==selection['maxCount']==1:
            if not options or any(o['type']!=3 or o['playerIndex']!=seat or o['area']!=5 for o in options):
                return self.parent.choose(view)
            candidates=[]
            for i,o in enumerate(options):
                target=mine['bench'][o['index']]
                route=self.knockout_attack(target,foe)
                if route:
                    candidates.append((*route,i))
            if candidates:
                _,attack,serial,i=min(candidates)
                trigger='item_prompt' if self.pending and self.pending[1] is None else 'own_prompt'
                self.pending=(cur['turn'],serial,attack)
                self.stats[trigger]+=1
                return [i]
            self.pending=None
            return self.parent.choose(view)
        if context!=0 or selection['minCount']!=1 or selection['maxCount']!=1:
            return self.parent.choose(view)
        if self.pending:
            _,serial,attack=self.pending; self.pending=None
            if serial==front['serial'] and attack in self.attacks:
                damage=visible_damage(front,foe,self.attacks[attack],self.cards)
                for i,o in enumerate(options):
                    if o['type']==13 and o['attackId']==attack and damage>=foe['hp']:
                        self.stats['resolved_attack']+=1
                        return [i]
        old=self.parent.choose(view)
        if self.parent.plan or any(o['type']==13 and
                visible_damage(front,foe,self.attacks[o['attackId']],self.cards)>=foe['hp']
                for o in options if o.get('attackId') in self.attacks):
            return old
        switches=[i for i,o in enumerate(options) if o['type']==7 and
                  self.cards[mine['hand'][o['index']]['id']]['name']=='Switch']
        if switches and any(self.knockout_attack(c,foe) for c in mine['bench']):
            self.pending=(cur['turn'],None,None)
            self.stats['switch_item']+=1
            return [switches[0]]
        return old
