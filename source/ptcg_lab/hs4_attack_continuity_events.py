"""Operational next-turn labels shared by factual and native branches."""
from collections import Counter

from .hs4_attack import accumulator
from .hs4_attack_damage import damage_transition
from .hs4_boss import board
from .hs4_loss_choices import active_card


def lineage(card):
    if not card:
        return ()
    return (card['serial'],*(old['serial'] for old in (card.get('preEvolution') or ()) if old))


def snapshot(view,seat):
    cur=view['current']; select=view.get('select') or {}; our=cur['players'][seat]
    def pick(card):
        if not card:
            return None
        return {'id':card['id'],'serial':card['serial'],'lineage':list(lineage(card)),
                'hp':card['hp'],'energy':card.get('energies') or []}
    return {'front':pick(active_card(our)),'bench':[pick(c) for c in our['bench'] if c],
        'action_count':cur.get('turnActionCount',0),'legal_attacks':[o['attackId'] for o in select.get('option',()) if o['type'] in (13,'Attack')]}


def normalized_context(view):
    choose=view.get('select')
    return choose['context'] if choose else None


class AttackEvidence:
    def __init__(self,before,seat,attack_id):
        cur=before['current']; mine=cur['players'][seat]; foe=cur['players'][1-seat]
        active=active_card(mine); target=active_card(foe)
        self.target_ids={c['serial']:c for c in (foe['active']+foe['bench']) if c}
        self.states={serial:accumulator(c) for serial,c in self.target_ids.items()}
        self.seat=seat; self.turn=cur['turn']; self.attack_id=attack_id; self.attacker=active['serial'] if active else None
        self.attacker_lineage=list(lineage(active))
        self.original_target=target['serial'] if target else None
        self.prizes=len(mine['prize']); self.prior_logs=before.get('logs') or []
        self.last=before

    def update(self,after,logs):
        for serial,initial in self.target_ids.items():
            damage_transition(self.states[serial],initial,logs,self.prior_logs,after,self.attack_id,self.seat)
        self.prior_logs=logs; self.last=after
        cur=after['current']
        return (cur['result']>=0 or cur['turn']>self.turn or
                cur['yourIndex']==self.seat and normalized_context(after) in (0,'Main'))

    def result(self,finished,practical):
        current=self.last['current']; missing=[]
        for serial,state in self.states.items():
            if serial not in board(self.last) and not state['active_left_board']:
                missing.append(serial)
        removals={serial:q for serial,q in self.states.items() if q['lethal_discard']}
        adjusted=sum(max(0,self.target_ids[serial]['hp']-max(0,state['hp']))
                     for serial,state in self.states.items())
        prize_delta=self.prizes-len(current['players'][self.seat]['prize'])
        return {'attack':self.attack_id,'side':self.seat,'attacker':self.attacker,'attacker_lineage':self.attacker_lineage,
            'target':self.original_target,
            'complete':finished and not missing,'missing_removal_witness':missing,'target_KO':self.original_target in removals,
            'confirmed_KO_count':len(removals),'confirmed_KO_serials':sorted(removals),
            'effective_HP_removed':adjusted,'prizes':prize_delta,
            'effective':finished and not missing and (bool(removals) or adjusted>=practical or prize_delta>0)}


class TurnEvidence:
    def __init__(self,origin,seat,practical_damage):
        current=origin['current']; self.seat=seat; self.turn=current['turn']; self.practical=practical_damage
        self.original=active_card(current['players'][seat])['serial']
        self.root_bench={c['serial'] for c in current['players'][seat]['bench'] if c}
        self.root_target=active_card(current['players'][1-seat])['serial']
        self.windows=[Counter() for _ in range(3)]
        self.prize=[Counter() for _ in range(3)]
        self.attacks=[[] for _ in range(3)]
        self.promotes=[]; self.entry=None; self.reachable=None; self.after=None
        self.pending=None; self.pending_offset=None; self.next_started=False
        self.last=origin

    def add(self,before,action,after,logs):
        cur=before['current']; offset=cur['turn']-self.turn; who=cur['yourIndex']; own=who==self.seat
        context=normalized_context(before); select=before.get('select')
        if not 0<=offset<3:
            raise ValueError('Turn evidence is limited to the root and two following turns')
        n=after['current']; self.last=after
        if offset==2 and own:
            self.next_started=True
            if context==0:
                current=snapshot(before,self.seat); my_board=cur['players'][self.seat]
                current['original_still_on_board']=any(c and c['hp']>0 and self.original in lineage(c)
                                                        for c in my_board['active']+my_board['bench'])
                if self.entry is None:
                    self.entry=current
                if self.reachable is None and current['legal_attacks']:
                    self.reachable=current
            self.after=snapshot(after,self.seat)
        opts=[select['option'][i] for i in action]
        if own:
            for option in opts:
                label={8:'attach',9:'evolve',10:'ability',12:'retreat',13:'attack',14:'end'}.get(option['type'])
                if label:
                    self.windows[offset][label]+=1
        both=(('A',self.seat),('opponent',1-self.seat))
        for name,p in both:
            self.prize[offset][name]+=len(cur['players'][p]['prize'])-len(n['players'][p]['prize'])
        if context==4 and not active_card(cur['players'][who]):
            front=active_card(n['players'][who])
            if front:
                self.promotes.append({'side':'A' if own else 'opponent','offset':offset,'id':front['id'],
                    'serial':front['serial'],'energy':front.get('energies') or []})
        move=next((option.get('attackId') for option in opts if option['type']==13),None)
        if move is not None:
            if self.pending:
                self.attacks[self.pending_offset].append(self.pending.result(False,self.practical))
            self.pending=AttackEvidence(before,who,move); self.pending_offset=offset
        if self.pending and self.pending.update(after,logs):
            self.attacks[self.pending_offset].append(self.pending.result(True,self.practical))
            self.pending=None

    def result(self):
        if self.pending:
            self.attacks[self.pending_offset].append(self.pending.result(False,self.practical))
            self.pending=None
        cur=self.last['current']; offset=cur['turn']-self.turn; ended=cur['result']>=0
        own_actions=[a for a in self.attacks[2] if a['side']==self.seat and a['attacker'] is not None]
        original=any(self.original in a['attacker_lineage'] and a['effective'] for a in own_actions)
        replacements=[a for a in own_actions if self.original not in a['attacker_lineage'] and a['effective']]
        reserve=any(self.root_bench.intersection(a['attacker_lineage']) for a in replacements)
        new_line=any(not self.root_bench.intersection(a['attacker_lineage']) for a in replacements)
        own_turn_complete=offset>=3 or ended and offset>=2 and self.next_started
        status='complete' if own_turn_complete else 'early_terminal' if ended else 'censored'
        return {'prize_windows':[dict(v) for v in self.prize],'next_own_status':status,'next_own_entry':self.entry,
            'next_own_first_reached_attack':self.reachable,'next_own_after':self.after,'own_action_counts':[dict(v) for v in self.windows],
            'promotions':self.promotes,'attacks':self.attacks,'root_target_KO':bool(self.attacks[0] and any(
                a['side']==self.seat and a['target']==self.root_target and a['target_KO'] for a in self.attacks[0])),
            'original_effective_attack':original,'replacement_effective_attack':bool(replacements),
            'replacement_from_root_bench':reserve,'replacement_set_up_later':new_line,
            'next_own_attack_executed':bool(own_actions),'terminal_before_next_own_completed':ended and not own_turn_complete,
            'next_own_entry_legal':bool(self.entry and self.entry['legal_attacks']),
            'next_own_attack_reached':self.reachable is not None}
