"""Public-view attachment consequences, conservative catalog-bounded support.

Gaps refer only to printed energy costs; full action legality remains unknown.
Any unfamiliar active modifier, special attached energy or inconsistent public
effective energy array disables gap predictions. No engine state is accessed.
"""
from collections import Counter
import copy
import numpy as np
from ptcg_lab.replay_data import actor_observation
from ptcg_lab.rl_core import RLFeatures

DIM=32
SCHEMA='lm01-basic-attach-v1'
# Declared actual parent deck catalog, including the single supported modifier.
SUPPORTED_BOARD={92,93,96,140,150,709,710,917,920,1071}
SUPPORTED_STADIUM={1261}
FIELDS=['is_supported_basic_attach','target_active','before_gap_a0','after_gap_a0','delta_gap_a0','newly_affordable_a0',
 'before_gap_a1','after_gap_a1','delta_gap_a1','newly_affordable_a1','before_gap_a2','after_gap_a2','delta_gap_a2','newly_affordable_a2',
 'before_gap_a3','after_gap_a3','delta_gap_a3','newly_affordable_a3','before_printed_retreat_gap','after_printed_retreat_gap',
 'delta_printed_retreat_gap','manual_attachment_consumed','known_basic_hand_after','known_same_type_hand_after',
 'other_target_min_before_gap','other_target_best_delta','other_target_affordable_fraction','target_vs_other_gap',
 'effective_added_units','full_attack_legality_change','full_retreat_legality_change','prefix_picks']


def deficit(cost,energies):
    """Independent typed allocation followed by colorless requirements."""
    have=Counter(energies);need=Counter(cost);used=0;missing=0
    for kind,count in need.items():
        if kind==0:continue
        allocated=min(count,have[kind]);used+=allocated;missing+=count-allocated
    return missing+max(0,need[0]-(len(energies)-used))


class Consequences:
    def __init__(self,cards,attacks):self.cards=cards;self.attacks=attacks
    def board_supported(self,current):
        board=[pk for player in current['players'] for pk in (player.get('active') or [])+(player.get('bench') or []) if pk]
        if any(pk['id'] not in SUPPORTED_BOARD or pk.get('tools') for pk in board):return False,'unverified_board_modifier_or_tool'
        if any(c and c['id'] not in SUPPORTED_STADIUM for c in current.get('stadium',[])):return False,'unverified_stadium'
        # Conservative: unknown cost-altering histories cannot become exact.
        return True,'catalog_supported'
    def effective(self,me):
        board=[pk for pk in (me.get('active') or [])+(me.get('bench') or []) if pk]
        scale=2 if any(pk['id']==710 for pk in board) else 1
        for pk in board:
            expected=[]
            for c in pk.get('energyCards',[]):
                card=self.cards.get(c['id'])
                if card is None or int(card.cardType)!=5:return None,'special_or_unknown_attached_energy'
                et=int(card.energyType)
                expected.extend([et]*(scale if et==1 else 1))
            if Counter(expected)!=Counter(pk.get('energies',[])):return None,'effective_energy_modifier_unverified'
        return scale,'effective_energy_consistent'
    def one(self,obs,option,picked):
        v=np.zeros(DIM,np.float32);known=np.zeros(DIM,np.float32)
        if option.get('type')!=8:return v,known,'not_manual_attach'
        cur=obs['current'];seat=cur['yourIndex'];me=cur['players'][seat]
        if picked:return v,known,'conditional_attach_prefix_unsupported'
        if cur.get('energyAttached'):return v,known,'manual_attach_already_used'
        if option.get('area')!=2 or option.get('inPlayArea') not in (4,5):return v,known,'unsupported_attach_source_target'
        try:
            energy=me['hand'][option['index']];card=self.cards[energy['id']]
            pk=me['active' if option['inPlayArea']==4 else 'bench'][option['inPlayIndex']]
            if not pk:raise ValueError('empty target')
        except (KeyError,IndexError,TypeError,ValueError):return v,known,'missing_visible_source_target'
        if int(card.cardType)!=5 or not 0<=int(card.energyType)<=9:return v,known,'unsupported_special_source'
        ok,reason=self.board_supported(cur)
        if not ok:return v,known,reason
        scale,reason=self.effective(me)
        if scale is None:return v,known,reason
        # Dynamic cost effects are conservatively excluded if visible history
        # names any cost modification. Full legality fields are always unknown.
        for log in obs.get('logs') or []:
            aid=log.get('attackId');attack=self.attacks.get(aid)
            if attack and any(w in attack.text.lower() for w in ('cost','retreat')):
                return v,known,'historical_cost_or_retreat_effect'
        et=int(card.energyType);add=scale if et==1 else 1;before=list(pk.get('energies',[]));after=before+[et]*add
        v[0]=1;known[0]=1;v[1]=float(option['inPlayArea']==4);known[1]=1
        for i,aid in enumerate(self.cards[pk['id']].attacks[:4]):
            a=self.attacks[aid];b=deficit(a.energies,before);z=deficit(a.energies,after);j=2+4*i
            v[j:j+4]=[b/8,z/8,(b-z)/8,float(b>0 and z==0)];known[j:j+4]=1
        retreat=int(self.cards[pk['id']].retreatCost);b=max(0,retreat-len(before));z=max(0,retreat-len(after))
        v[18:21]=[b/8,z/8,(b-z)/8];known[18:21]=1
        v[21]=1;known[21]=1
        basic=[self.cards.get(c['id']) for i,c in enumerate(me.get('hand') or []) if c and i!=option['index']]
        if len(me.get('hand') or [])==len([c for c in me.get('hand') or [] if c]):
            v[22]=sum(c is not None and int(c.cardType)==5 for c in basic)/20
            v[23]=sum(c is not None and int(c.cardType)==5 and int(c.energyType)==et for c in basic)/20;known[22:24]=1
        others=[]
        for target in (me.get('active') or [])+(me.get('bench') or []):
            if not target or target.get('serial')==pk.get('serial'):continue
            costs=[self.attacks[aid].energies for aid in self.cards[target['id']].attacks]
            if costs:
                gap=min(deficit(c,target['energies']) for c in costs);new=min(deficit(c,target['energies']+[et]*add) for c in costs)
                others.append((gap,new))
        if others:
            mine=min([deficit(self.attacks[aid].energies,before) for aid in self.cards[pk['id']].attacks] or [0])
            v[24:28]=[min(x[0] for x in others)/8,max(x[0]-x[1] for x in others)/8,
                      sum(x[1]==0 for x in others)/len(others),(mine-min(x[0] for x in others))/8];known[24:28]=1
        v[28]=add/2;known[28]=1;v[31]=len(picked)/10;known[31]=1
        return v,known,'supported'
    def make(self,observation,picked,arm):
        obs=actor_observation(observation);rows=[];reasons=[]
        for option in obs['select']['option']:
            v,k,reason=self.one(obs,option,picked)
            if arm=='M1':v[21:28]=0;k[21:28]=0
            rows.append(np.concatenate([v,k]));reasons.append(reason)
        return np.asarray(rows,np.float32),reasons


class Features(RLFeatures):
    def __init__(self,bundle,arm):
        super().__init__(bundle);self.arm=arm
        from cg.api import all_card_data,all_attack
        self.extra=Consequences({c.cardId:c for c in all_card_data()},{a.attackId:a for a in all_attack()})
        self.coverage=Counter();self.opportunity=[]
    def make(self,obs,tracker,forced_run,picked):
        rows,mapping=super().make(obs,tracker,forced_run,picked);extra,reasons=self.extra.make(obs,picked,self.arm)
        extension=np.zeros((len(rows),self.b.MAX_OPTIONS,2*DIM),np.float32)
        for i,m in enumerate(mapping):
            for j,k in enumerate(m):
                if 0<=k<len(extra):extension[i,j]=extra[k]
        if not picked:
            self.coverage.update(reasons)
            self.opportunity.extend(extra[i,21:28].tolist() for i,r in enumerate(reasons) if r=='supported')
            if len(self.opportunity)>10000:self.opportunity=self.opportunity[-10000:]
        return np.concatenate([rows,extension.reshape(len(rows),-1)],axis=1),mapping
