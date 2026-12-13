"""One visible Boss's Orders route to a legal knockout attack."""
from .hs4_attack_continuity import energy,energy_shortfall,visible_damage
from .hs4_loss_choices import active_card


class GustPrizeResponse:
    def __init__(self,parent,cards,attacks):
        self.parent=parent
        self.cards=cards
        self.attacks=attacks
        self.pending=None

    def routes(self,front,bench,legal=None):
        out=[]
        for i,target in enumerate(bench):
            if not target or target['hp']<=0:
                continue
            for aid in self.cards[front['id']].get('attacks',()):
                if legal is not None and aid not in legal:
                    continue
                move=self.attacks[aid]
                if not move.get('damage') or energy_shortfall(tuple(sorted(move.get('energies') or ())),energy(front)):
                    continue
                if visible_damage(front,target,move,self.cards)>=target['hp']:
                    prize=3 if self.cards[target['id']].get('megaEx') else 2 if self.cards[target['id']].get('ex') else 1
                    out.append((-prize,target['hp'],i,aid,target['serial']))
        return out

    def choose(self,view):
        cur=view['current']; seat=cur['yourIndex']; mine,foe=cur['players'][seat],cur['players'][1-seat]
        select=view['select']; options=select['option']; front=active_card(mine)
        if self.pending and self.pending[0]!=cur['turn']:
            self.pending=None
        if not front or self.parent.plan:
            return self.parent.choose(view)
        if select['context']==3 and select['minCount']==select['maxCount']==1 and options and all(
                o['type']==3 and o['playerIndex']==1-seat and o['area']==5 for o in options):
            available=self.routes(front,foe['bench'])
            if available:
                _,_,pos,aid,serial=min(available)
                for i,o in enumerate(options):
                    if o['index']==pos:
                        self.pending=(cur['turn'],aid,serial)
                        return [i]
        if select['context']!=0 or select['minCount']!=1 or select['maxCount']!=1:
            return self.parent.choose(view)
        legal={o['attackId']:i for i,o in enumerate(options) if o['type']==13}
        active=active_card(foe)
        if self.pending:
            _,aid,serial=self.pending; self.pending=None
            if active and active['serial']==serial and aid in legal:
                return [legal[aid]]
        if not active or any(visible_damage(front,active,self.attacks[aid],self.cards)>=active['hp'] for aid in legal):
            return self.parent.choose(view)
        bosses=[i for i,o in enumerate(options) if o['type']==7 and
                self.cards[mine['hand'][o['index']]['id']]['name'].replace('’',"'")=="Boss's Orders"]
        available=self.routes(front,foe['bench'],legal)
        if bosses and available:
            _,_,_,aid,serial=min(available); self.pending=(cur['turn'],aid,serial)
            return [bosses[0]]
        return self.parent.choose(view)
