"""The original D guard restricted to the independently confirmed condition."""
from hashlib import sha256

from ptcg_lab.agents import validate_action
from ptcg_lab.damage_counter_plan import DamageAllocation, enemy_targets
from ptcg_lab.direct_hand_agent import append_prompt
from ptcg_lab.replay_data import actor_observation
from scripts.pb2_d_rule_overlay import RuleOverlay
from scripts.pb2_d_tight_power import pre_root_features


def offered(proof):
    if proof['status']!='covered' or not proof['programs'].get('guarded'):
        return False
    a,b=(proof['arms'][x] for x in ('base','guarded'))
    original=set(a['KO'])
    return bool(original and original.issubset(b['KO']) and b['prizes']>a['prizes'])


class TightD(RuleOverlay):
    def __init__(self,spec,seat,policy_seed,arm,shared):
        super().__init__(spec,seat,policy_seed,'D',shared)
        if arm not in ('D','TIGHT'):
            raise ValueError('Only frozen D and its one narrowed guard are registered')
        self.arm=arm
        self.name='PB2-D' if arm=='D' else 'PB2-D+tight-KO'
        self.identity={**self.identity,'rule_arm':arm,'tight_public_ko_only':True}
        self.first_eligible=None
        self.actual_trace=sha256()
        self.mark_archive=None

    def choose(self,obs):
        before=len(self.events)
        action=super().choose(obs)
        if not obs.get('select'):
            return action
        public=actor_observation(obs)
        for event in self.events[before:]:
            if event['kind']!='KO' or not offered(event['proof']):
                continue
            event['tight_eligible']=True
            self.stats['tight_eligible_effects']+=1
            if self.first_eligible is None:
                self.first_eligible={'at':event['at'],'features':pre_root_features(public)}
            if self.arm!='TIGHT':
                continue
            self.plan=DamageAllocation(self,public,self.engine.cards,event['proof']['programs']['guarded'])
            present={t.serial for t in enemy_targets(public,self.engine.cards)}
            if self.plan.program[0] not in present:
                self.stats['ko_live_fallback']+=1
                event['unavailable_target_prompts']=1
            before_override=action
            action=self.plan.override(public,action)
            if action!=before_override:
                self.stats['ko_changed_effects']+=1
                self.stats['ko_changed_prompts']+=1
                event['overrides'].append({'at':event['at'],'D':before_override,'sent':action})
        validate_action(public,action)
        append_prompt(self.actual_trace,{'view':public,'action':action})
        return action

    def close(self):
        super().close()
        d,=self.diagnostics
        d['actor_action_trace_sha256']=self.actual_trace.hexdigest()
        d['first_eligible_guard']=self.first_eligible
        if self.mark_archive:
            self.mark_archive(bool(self.first_eligible or self.invalid))
