"""Public complete damage-counter allocation for the DH6 split-KO hypothesis."""
from dataclasses import dataclass
from itertools import combinations


@dataclass(frozen=True)
class Target:
    serial: int
    option: int
    hp: int
    prizes: int


def enemy_targets(observation, metadata):
    cur = observation['current']
    seat = cur['yourIndex']
    enemy = cur['players'][1-seat]
    targets = []
    for index, option in enumerate(observation['select']['option']):
        if option.get('type')!=3 or option.get('playerIndex')!=1-seat or option.get('area') not in (4,5):
            continue
        board = enemy['active' if option['area']==4 else 'bench']
        pos = option.get('index',-1)
        if 0<=pos<len(board) and board[pos] and board[pos]['hp']>0:
            card = board[pos]
            info = metadata.get(card['id'],{})
            worth = 3 if info.get('megaEx') else 2 if info.get('ex') else 1
            targets.append(Target(card['serial'],index,card['hp'],worth))
    return targets


def effect_identity(observation):
    cur,menu=observation['current'],observation['select']
    effect=menu.get('effect') or {}
    return cur['round'],cur['turn'],cur['yourIndex'],menu['context'],effect.get('serial'),effect.get('id')


def allocation(observation,metadata):
    """Return a bounded program only if at least two distinct KOs fit the effect."""
    menu=observation['select']
    if menu['context']!=14 or menu['minCount']!=1 or menu['maxCount']!=1:
        return ()
    budget=menu['remainDamageCounter']
    if not 2<=budget<=12:
        return ()
    targets=enemy_targets(observation,metadata)
    cheapest={t.serial:(t.hp+9)//10 for t in targets}
    targets=[t for t in targets if cheapest[t.serial]<=budget]
    if len(targets)<2 or len(targets)>12:
        return ()
    choices=(group for n in range(2,len(targets)+1) for group in combinations(targets,n)
             if sum(cheapest[t.serial] for t in group)<=budget)
    left=len(observation['current']['players'][observation['current']['yourIndex']]['prize'])
    def rank(group):
        return (-min(left,sum(t.prizes for t in group)),-len(group),
                sum(cheapest[t.serial] for t in group),tuple(t.option for t in group))
    chosen=min(choices,key=rank,default=())
    ordered=sorted(chosen,key=lambda t:(cheapest[t.serial],-t.prizes,t.option))
    return tuple(t.serial for t in ordered for _ in range(cheapest[t.serial]))


class DamageAllocation:
    """Consume only registered effect prompts and preserve the frozen actor on fallback."""
    def __init__(self, actor, origin, metadata, program):
        self.actor=actor
        self.key=effect_identity(origin)
        self.metadata=metadata
        self.program=list(program)

    def override(self,obs,base):
        if effect_identity(obs)!=self.key:
            self.program=[]
            return base
        mapping={target.serial:target.option for target in enemy_targets(obs,self.metadata)}
        while self.program:
            serial=self.program.pop(0)
            if serial in mapping:
                return [mapping[serial]]
        return base

    def choose(self,obs):
        return self.override(obs,self.actor.choose(obs))
