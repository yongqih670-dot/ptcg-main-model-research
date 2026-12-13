"""Frozen-D public-belief search with common operation and time budgets."""
from pathlib import Path
import copy,hashlib,json,math,time
import torch
from .opponent_hand_search import OpponentHandSearchAgent,NativeSearch,Rollout,weighted_outcomes
from .replay_data import actor_observation
from .agents import validate_action
from .io import sha256


class BudgetEnded(Exception):pass


def memory_snapshot(agent):
    tracker=agent.tracker
    if tracker is None:return None,None
    memory=getattr(tracker,'_policy_memory',None)
    return memory.detach().clone() if memory is not None else None,getattr(tracker,'_policy_sequence_index',0)


def assert_memory(left,right):
    assert left[1]==right[1]
    assert (left[0] is None)==(right[0] is None)
    if left[0] is not None:assert torch.equal(left[0],right[0]),'Search changed the real D GRU state'


def public_branch(observation,round_id,series_wins=None):
    obs=actor_observation(observation);current=obs['current']
    # Native searches are one small game; the official BO3 interpreter adds
    # the series round externally. This public label does not affect a branch.
    current['round']=round_id
    if series_wins is not None:
        for player,wins in zip(current['players'],series_wins):player['win']=wins
    # Branch policies use the acting player's view, even if a native payload
    # contains the hypothetical other hand. No policy reads that hidden zone.
    current['players'][1-current['yourIndex']]['hand']=None
    # SearchState exposes its *hypothetical* prize IDs, unlike official actor
    # observations. Retain counts only in all simulated policy/leaf views.
    # Discarding even a public prize ID is conservative and common to S1/S2.
    for player in current['players']:player['prize']=[None]*len(player['prize'])
    return obs


class HS1SearchAgent(OpponentHandSearchAgent):
    def __init__(self,base,spec,seat,seed):
        root=Path(__file__).resolve().parents[1];path=root/spec['hand_model']
        assert sha256(path)==spec['hand_model_sha256'] and spec.get('risk_weight',0)==0
        super().__init__(base,{**spec,'hand_model':str(path)},seat,seed)
        self.mode=spec['posterior_mode'];assert self.mode in ('uniform','learned')
        self.wall_seconds=float(spec['wall_seconds']);assert .01<=self.wall_seconds<=2
        self.shadow=bool(spec.get('profile_shadow',False));self.profile_limit=spec.get('profile_limit',0)
        self.trace=[];self.echo=None
        if spec.get('verify_real_memory'):
            from .tr17_memory_agent import ZoneMemoryAgent
            self.echo=ZoneMemoryAgent(spec['base'],seat,seed)
        self.stats.update(eligible=0,budget_fallbacks=0,root_worlds=0,native_steps=0,leaf_predictions=0,
            posterior_calls=0,echo_checked=0,GRU_branch_mutations=0,profiled_states=0,
            compute_seconds=0.,compute_max_seconds=0.,complete_grid_max_steps=0)
        self.identity={'id':self.name,'kind':'hs1_hand_search','base':base.identity,'predictor_sha256':spec['hand_model_sha256'],
            'posterior_mode':self.mode,'worlds':self.samples,'candidates':self.candidates,'rollout_steps':self.steps,
            'wall_seconds':self.wall_seconds,'risk_weight':0,'D_real_call_once':True}

    def candidate_actions(self,public,baseline,rollout):
        return super().candidate_actions(public,baseline,rollout)[:self.candidates]

    def choose(self,obs):
        began=time.perf_counter();public=actor_observation(obs)
        if public['select'] is not None:self.belief.update(public);self.history.update(public)
        baseline=self.base.choose(public)
        if self.echo is not None:
            assert self.echo.choose(public)==baseline,'Wrapped D differs from the original D action'
            assert_memory(memory_snapshot(self.base),memory_snapshot(self.echo));self.stats['echo_checked']+=1
        real_memory=memory_snapshot(self.base)
        try:
            selection=public['select']
            if selection is None or public['current']['turn']<=0 or len(selection['option'])==selection['minCount']:return baseline
            self.stats['eligible']+=1
            if self.shadow and len(self.trace)>=self.profile_limit:return baseline
            detail={'round':public['current']['round'],'turn':public['current']['turn'],'context':selection['context'],
                'baseline':baseline,'D_sequence_index':real_memory[1],
                'public_sha256':hashlib.sha256(json.dumps(public,sort_keys=True,separators=(',',':')).encode()).hexdigest()}
            start_steps=self.stats['native_steps'];start_worlds=self.stats['root_worlds']
            try:
                selected,diagnostics=self.search(obs,public,baseline,began+self.wall_seconds)
                detail.update(diagnostics,status='complete')
            except BudgetEnded:
                self.stats['budget_fallbacks']+=1;selected=baseline;detail.update(status='budget_fallback')
            detail.update(elapsed_seconds=time.perf_counter()-began,native_steps=self.stats['native_steps']-start_steps,
                root_worlds=self.stats['root_worlds']-start_worlds)
            self.stats['compute_seconds']+=detail['elapsed_seconds'];self.stats['compute_max_seconds']=max(self.stats['compute_max_seconds'],detail['elapsed_seconds'])
            if self.shadow:self.trace.append(detail);self.stats['profiled_states']=len(self.trace)
            validate_action(public,selected)
            return baseline if self.shadow else selected
        finally:assert_memory(real_memory,memory_snapshot(self.base))

    def search(self,obs,public,baseline,deadline):
        def check():
            if time.perf_counter()>=deadline:raise BudgetEnded()
        token=obs.get('search_begin_input')
        if not token:
            self.stats['missing_search_token']+=1;return baseline,{'reason':'missing_token'}
        check();worlds=self.belief.sample(public,self.deck,self.rng,self.samples)
        if not worlds:
            self.stats['incompatible_prior']+=1;return baseline,{'reason':'incompatible_prior'}
        if self.engine is None:self.engine=NativeSearch()
        rollout=Rollout(self.engine);actions=self.candidate_actions(public,baseline,rollout)
        if len(actions)==1:return baseline,{'reason':'one_candidate'}
        check();learned=self.model.posterior(public,self.history.events,worlds);self.stats['posterior_calls']+=1
        # Both modes perform the same predictor call. Only the weights used in
        # the common completed grid differ, isolating hand-belief quality.
        uniform=[1/len(worlds)]*len(worlds)
        leaves=[[] for _ in actions];round_id=public['current']['round'];root_turn=public['current']['turn']
        series_wins=[p['win'] for p in public['current']['players']]
        for world in worlds:
            begun=False
            try:
                check();begun=True;root=self.engine.begin(token.encode('ascii'),world);self.stats['root_worlds']+=1
                visible=public_branch(root['observation'],round_id,series_wins)
                expected=public_branch(public,round_id,series_wins)
                if visible['select']!=expected['select'] or visible['current']!=expected['current']:
                    self.stats['engine_errors']+=1;raise ValueError('Native search root differs from actual public current/select')
                for action,outcomes in zip(actions,leaves):
                    check();state=self.engine.step(root,action);self.stats['native_steps']+=1
                    for _ in range(self.steps):
                        branch=public_branch(state['observation'],round_id,series_wins);current=branch['current']
                        if current['result']>=0 or branch['select'] is None or current['turn']>=root_turn+2:break
                        check();state=self.engine.step(state,rollout.choose(branch));self.stats['native_steps']+=1
                    outcomes.append(public_branch(state['observation'],round_id,series_wins))
            finally:
                if begun:self.engine.end()
        check();probabilities=self.outcome_distributions(leaves)
        self.stats['leaf_predictions']+=sum(o['current']['result']<0 for row in leaves for o in row)
        check()
        def choose(weights):
            scores=[sum(p*v for p,v in zip(weighted_outcomes(row,weights),(0.,.5,1.))) for row in probabilities]
            return max(range(len(actions)),key=lambda i:scores[i]),scores
        first,rule_scores=choose(uniform);second,learned_scores=choose(learned)
        chosen=first if self.mode=='uniform' else second
        self.stats['searched']+=1;self.stats['changed']+=actions[chosen]!=baseline
        return actions[chosen],{'actions':actions,'S1_action':actions[first],'S2_action':actions[second],
            'S1_expected_scores':rule_scores,'S2_expected_scores':learned_scores,'candidate_count':len(actions),
            'weights_sum':sum(learned),'complete_worlds':len(worlds),'rollout_steps_cap':self.steps}

    def close(self):
        if self.echo is not None:self.echo.close()
        super().close()
        if self.shadow:self.diagnostics.append({'HS1_profile_trace':self.trace})
