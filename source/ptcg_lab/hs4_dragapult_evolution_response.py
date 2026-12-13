"""Prioritize one legal evolution when it opens a visible Dragapult prize route."""
from .hs4_attack_continuity import energy,energy_shortfall,visible_damage
from .hs4_loss_choices import active_card


class DragapultEvolutionResponse:
    """Change evolution priority only; continue with the original retreat policy."""

    def __init__(self,parent,cards,attacks):
        self.parent=parent
        self.cards=cards
        self.attacks=attacks
        self.drake=120
        self.dragon=121

    def prize_available(self,attacker,move_id,opponent):
        front=active_card(opponent)
        if not front:
            return False
        if visible_damage(attacker,front,self.attacks[move_id],self.cards)>=front['hp']>0:
            return True
        # Phantom Dive distributes exactly six damage counters on the opposing bench.
        return move_id==154 and any(p and 0<p['hp']<=60 for p in opponent['bench'])

    def choose(self,view):
        select=view['select']; options=select['option']; cur=view['current']; seat=cur['yourIndex']
        actor,opponent=cur['players'][seat],cur['players'][1-seat]
        if (select['context']!=0 or select['minCount']!=1 or select['maxCount']!=1 or self.parent.plan):
            return self.parent.choose(view)
        front=active_card(actor)
        if not front or any(o['type']==13 and o.get('attackId') in self.attacks and
                            self.prize_available(front,o['attackId'],opponent) for o in options):
            return self.parent.choose(view)
        retreat_open=any(o['type']==12 for o in options)
        hand=actor['hand']; candidates=[]
        for index,option in enumerate(options):
            if not (option['type']==9 and option.get('area')==2 and hand[option['index']]['id']==self.dragon):
                continue
            area=option['inPlayArea']; pos=option['inPlayIndex']
            if area==4:
                current=actor['active'][pos]
            elif area==5 and retreat_open:
                current=actor['bench'][pos]
            else:
                continue
            if not current or current['id']!=self.drake:
                continue
            before=energy(current); attacker={**current,'id':self.dragon}
            extras=[]
            for o in options:
                if (o['type']==8 and o.get('area')==2 and o['inPlayArea']==area and o['inPlayIndex']==pos):
                    spec=self.cards[hand[o['index']]['id']]
                    if spec['cardType']==5 and type(spec.get('energyType')) is int and 1<=spec['energyType']<=9:
                        extras.append(spec['energyType'])
            for attack in (153,154):
                if not self.prize_available(attacker,attack,opponent):
                    continue
                needed=tuple(sorted(self.attacks[attack]['energies'] or ()))
                short=energy_shortfall(needed,before)
                if short==0 or (short==1 and any(energy_shortfall(needed,tuple(sorted((*before,e))))==0 for e in extras)):
                    candidates.append((short,area==5,-self.attacks[attack]['damage'],index))
        return [min(candidates)[-1]] if candidates else self.parent.choose(view)
