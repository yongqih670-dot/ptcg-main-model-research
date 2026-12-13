"""Public, fieldwise-known printed-cost attachment features.

Printed-cost gaps use visible effective energy units, not dynamic action costs
or complete legality. Unknown after-attachment modifiers mask only dependent
fields. The residual gate indicates a recognized legal basic attachment, not
that every field is known. No opponent hand or hidden engine state is read.
"""
from collections import Counter
import numpy as np
from ptcg_lab.replay_data import actor_observation
from ptcg_lab.rl_core import RLFeatures

DIM=32
SCHEMA='lm02-fieldwise-attach-v1'
# Reviewed static public card texts in catalog-review.json. These abilities do
# not change basic attached energy quantity/type or suppress Wild Growth.
# Cards without abilities need no identity whitelist. Unknown abilities keep
# before-state/hand fields but suppress after-state predictions.
NO_ENERGY_MODIFIER={57,66,93,96,109,132,133,140,150,190,272,343,666,674,675,742,743,1071,1340}
NO_ENERGY_MODIFIER_ATTACHMENTS={19,1159}
NO_ENERGY_MODIFIER_STADIUMS={1244,1252,1261}
FIELDS=['is_recognized_basic_attach','target_active','before_gap_a0','after_gap_a0','delta_gap_a0','newly_affordable_a0',
 'before_gap_a1','after_gap_a1','delta_gap_a1','newly_affordable_a1','before_gap_a2','after_gap_a2','delta_gap_a2','newly_affordable_a2',
 'before_gap_a3','after_gap_a3','delta_gap_a3','newly_affordable_a3','before_printed_retreat_gap','after_printed_retreat_gap',
 'delta_printed_retreat_gap','manual_attachment_consumed','known_basic_hand_after','known_same_type_hand_after',
 'other_target_min_before_gap','other_target_best_delta','other_target_affordable_fraction','target_vs_other_gap',
 'effective_added_units','full_attack_legality_change','full_retreat_legality_change','prefix_picks']


def deficit(cost,energies):
    """Typed/colorless public-unit gap; caller excludes wildcard units."""
    have=Counter(energies);need=Counter(cost);used=0;missing=0
    for kind,count in need.items():
        if kind==0:continue
        allocated=min(count,have[kind]);used+=allocated;missing+=count-allocated
    return missing+max(0,need[0]-(len(energies)-used))


def board(player):
    return [p for p in (player.get('active') or [])+(player.get('bench') or []) if p]


class Consequences:
    def __init__(self,cards,attacks):self.cards=cards;self.attacks=attacks
    def scale(self,current):
        # Scope this audit to marginal energy only. It never erases known
        # source, target, visible-before, or hand-resource fields.
        for player in current['players']:
            for pk in board(player):
                card=self.cards.get(pk['id'])
                if card is None:return None,'unknown_board_card'
                if card.skills and pk['id'] not in NO_ENERGY_MODIFIER|{710}:
                    return None,'unreviewed_energy_or_suppression_ability'
                for c in pk.get('tools',[]):
                    if c['id'] not in NO_ENERGY_MODIFIER_ATTACHMENTS:
                        return None,'unreviewed_tool_energy_effect'
                # Special energies on the opponent cannot be presumed local:
                # an unreviewed card may suppress abilities globally.
                for c in pk.get('energyCards',[]):
                    ec=self.cards.get(c['id'])
                    if ec is None or (int(ec.cardType)!=5 and c['id'] not in NO_ENERGY_MODIFIER_ATTACHMENTS):
                        return None,'unreviewed_attached_energy_effect'
        for c in current.get('stadium',[]) or []:
            if c and c['id'] not in NO_ENERGY_MODIFIER_STADIUMS:return None,'unreviewed_stadium_energy_effect'
        me=current['players'][current['yourIndex']]
        return (2 if any(p['id']==710 for p in board(me)) else 1),'reviewed_marginal_energy'
    def energies(self,pk):
        energy=pk.get('energies')
        if not isinstance(energy,list) or any(not isinstance(e,int) or not 0<=e<=9 for e in energy):return None
        return list(energy)
    def added(self,pk,et,scale):
        if scale is None:return None
        # Require an exact public effective-array witness for this target.
        # Another target's special/inconsistent energy does not erase before
        # fields. Unknown nonlinear effects cannot be extrapolated.
        expected=[]
        for c in pk.get('energyCards',[]):
            card=self.cards.get(c['id'])
            if card is None or int(card.cardType)!=5:return None
            kind=int(card.energyType)
            expected.extend([kind]*(scale if kind==1 else 1))
        if Counter(expected)!=Counter(pk.get('energies',[])):return None
        return scale if et==1 else 1
    def costs(self,pk):
        card=self.cards.get(pk['id'])
        if card is None:return None
        costs=[]
        for aid in card.attacks:
            attack=self.attacks.get(aid)
            if attack is None or any(not 0<=int(e)<=9 for e in attack.energies):return None
            costs.append(list(attack.energies))
        return costs
    def one(self,obs,option,picked):
        v=np.zeros(DIM,np.float32);known=np.zeros(DIM,np.float32)
        if option.get('type')!=8:return v,known,'not_manual_attach'
        cur=obs['current'];me=cur['players'][cur['yourIndex']]
        if picked:return v,known,'conditional_attach_prefix_unsupported'
        if cur.get('energyAttached'):return v,known,'manual_attach_already_used'
        if option.get('area')!=2 or option.get('inPlayArea') not in (4,5):return v,known,'unsupported_attach_source_target'
        try:
            energy=me['hand'][option['index']];card=self.cards[energy['id']]
            pk=me['active' if option['inPlayArea']==4 else 'bench'][option['inPlayIndex']]
            if not pk:raise ValueError('empty target')
        except (KeyError,IndexError,TypeError,ValueError):return v,known,'missing_visible_source_target'
        if int(card.cardType)!=5 or not 0<=int(card.energyType)<=9:return v,known,'unsupported_special_source'
        et=int(card.energyType)
        v[0]=1;known[0]=1;v[1]=float(option['inPlayArea']==4);known[1]=1
        v[21]=1;known[21]=1;v[31]=0;known[31]=1
        hand=me.get('hand')
        if isinstance(hand,list) and all(c and c.get('id') in self.cards for c in hand):
            basic=[self.cards[c['id']] for i,c in enumerate(hand) if i!=option['index']]
            v[22]=sum(int(c.cardType)==5 for c in basic)/20
            v[23]=sum(int(c.cardType)==5 and int(c.energyType)==et for c in basic)/20;known[22:24]=1
        scale,reason=self.scale(cur);add=self.added(pk,et,scale)
        before=self.energies(pk);after=None if before is None or add is None else before+[et]*add
        costs=self.costs(pk)
        if before is not None and costs is not None:
            for i,cost in enumerate(costs[:4]):
                b=deficit(cost,before);j=2+4*i;v[j]=b/8;known[j]=1
                if after is not None:
                    z=deficit(cost,after);v[j+1:j+4]=[z/8,(b-z)/8,float(b>0 and z==0)];known[j+1:j+4]=1
        target_card=self.cards.get(pk['id'])
        if before is not None and target_card is not None:
            b=max(0,int(target_card.retreatCost)-len(before));v[18]=b/8;known[18]=1
            if after is not None:
                z=max(0,int(target_card.retreatCost)-len(after));v[19:21]=[z/8,(b-z)/8];known[19:21]=1
        if add is not None:v[28]=add/2;known[28]=1
        # Only actual legal destinations for this exact hand card participate.
        # Do not invent a bench alternative excluded by the native action list.
        destinations={}
        for o in obs['select']['option']:
            if o.get('type')!=8 or o.get('area')!=2 or o.get('index')!=option['index'] or o.get('inPlayArea') not in (4,5):continue
            key=(o['inPlayArea'],o['inPlayIndex'])
            if key==(option['inPlayArea'],option['inPlayIndex']):continue
            try:target=me['active' if key[0]==4 else 'bench'][key[1]]
            except (KeyError,IndexError,TypeError):continue
            if target:destinations[key]=target
        others=[]
        for target in destinations.values():
            cs=self.costs(target);es=self.energies(target);ad=self.added(target,et,scale)
            if cs and es is not None:
                gap=min(deficit(c,es) for c in cs)
                new=min(deficit(c,es+[et]*ad) for c in cs) if ad is not None else None
                others.append((gap,new))
            else:others.append((None,None))
        if others and all(b is not None for b,z in others):
            best=min(b for b,z in others);v[24]=best/8;known[24]=1
            if costs and before is not None:v[27]=(min(deficit(c,before) for c in costs)-best)/8;known[27]=1
        if others and all(b is not None and z is not None for b,z in others):
            v[25:27]=[max(b-z for b,z in others)/8,sum(z==0 for b,z in others)/len(others)];known[25:27]=1
        # Historical cost changes alter actual legality, not printed costs.
        # Fields29/30 intentionally always unknown; known zeros are forbidden.
        return v,known,'supported' if after is not None else 'partial_'+(reason if scale is None else 'target_energy_unverified')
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
