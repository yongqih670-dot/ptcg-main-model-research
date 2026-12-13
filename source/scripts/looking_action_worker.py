"""Separate action-opportunity development under the calibrated DH4 judge."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))

from ptcg_lab.io import append_series,atomic_json,read_json,utcnow
from scripts.decision_opportunity_probe import candidate_actions,clone
from scripts.decision_opportunity_scoring import action_choice,paired_diff
from scripts.hs4_register import ref,verify
from scripts.panel_response_worker import (branch,frozen_full_transcript,frozen_opponent,live_source,material_check,
                                          native_root,pick_blind_root,replay_prefix,source_context)


class BranchOpponent:
    """Restore the unchanged official opponent when a branch first needs it."""
    def __init__(self,task,binding,prefix):
        self.task,self.binding,self.prefix=task,binding,prefix
        self.policy=None

    def choose(self,view):
        if self.policy is None:
            self.policy=frozen_opponent(self.task,self.binding)
            lifted=replay_prefix(self.policy,self.prefix)
            if lifted['first_difference'] is not None or lifted['deck_calls']==0:
                raise ValueError('Fresh branch opponent failed its authentic observed prefix')
        return self.policy.choose(view)

    def close(self):
        if self.policy is not None:self.policy.close()


def native_grid(engine,origin,token,worlds,actions,snapshot,task,binding,prefix,rule,learned,check,conditioned_hand=None):
    panels=[]; old=[]; trained=[]; misses=Counter()
    for index,(world,seed) in enumerate(zip(*worlds,strict=True)):
        check()
        try:
            root=native_root(engine,origin,token,world,seed)
            if conditioned_hand is not None and Counter(world[4])!=Counter(conditioned_hand):
                raise ValueError('Conditioned sample changes the requested multiset')
        except ValueError as exc:
            misses[type(exc).__name__]+=1
            panels.append([[None,None,0] for _ in actions]);engine.end();continue
        try:
            scores=[]
            for action in actions:
                subject=BranchOpponent(task,binding,prefix)
                try:
                    outcome=branch(engine,root,origin,action,clone(snapshot),subject,rule,seed,check,True,())
                    scores.append([outcome['terminal'],outcome['risk'],outcome['steps']])
                except ValueError as exc:
                    misses[type(exc).__name__]+=1;scores.append([None,None,0])
                finally:subject.close()
            panels.append(scores)
            # Same-world paired diagnostic on one fixed independent scoring
            # world. The two older policies never choose the new correction.
            if learned is not None and index==0:
                for responder,output in ((rule,old),(learned,trained)):
                    for action in actions:
                        try:
                            result=branch(engine,root,origin,action,clone(snapshot),responder,rule,seed,check,True,())
                            output.append([result['terminal'],result['risk'],result['steps']])
                        except ValueError:output.append([None,None,0])
        finally:engine.end()
    return {'panel':panels,'same_world_old':old,'same_world_learned':trained,'unavailable_branches':dict(misses)}


def score_actions(origin,target,token,actions,player,task,binding,history,prior,engine,learned,identity,check,plan):
    from ptcg_lab.hs1_replay_labels import canonical_sha
    from ptcg_lab.opponent_hand_search import Rollout
    from ptcg_lab.hs4_replay_audit import action_family

    root_player=origin['current']['yourIndex']; rule=Rollout(engine); prefix=[(obs,act) for k,seat,obs,act in history if k<target['step'] and seat==1-root_player]
    proposal=prior.proposal(player.tracker._pf1_belief,origin,player.deck);actual=target['hand']
    if proposal is None or proposal.condition(actual) is None:
        return {'status':'unavailable','reason':'conditioned_joint_law_no_support'}
    settings=plan['worlds_per_bank']; n=settings['n']; gap=plan['minimum_practical_difference']
    conditional=proposal.condition(actual)
    hand_draws,_=proposal.bank(identity+':other-hands','hand-priority',settings['counterhand_draws'])
    alt_hand=next((w[4] for w in hand_draws if Counter(w[4])!=Counter(actual) and proposal.condition(w[4]) is not None),None)
    alternative=proposal.condition(alt_hand) if alt_hand is not None else None
    changed={}

    def compute(role, name,law=None,hand=None):
        key=f'{identity}:{role}:{name}'; stream=proposal.bank(key,role,n,law)
        if hand is not None:
            for w in stream[0]:material_check(w,proposal,hand)
        value=native_grid(engine,origin,token,stream,actions,player,task,binding,prefix,rule,learned if role=='score' else None,check,hand)
        changed[role+':'+name]={'rng':stream[1],'unavailable':value['unavailable_branches']}
        return value

    public=compute('select','public'); public_choice=action_choice({'panel':public['panel']},actions,gap)
    selected_truth=compute('select','factual_hand',conditional,actual); truth_choice=action_choice({'panel':selected_truth['panel']},actions,gap)
    score_truth=compute('score','factual_hand',conditional,actual)
    other_choice=None; score_other=None; reversal=False; public_gain=False
    if alternative is not None:
        selected_other=compute('select','independent_compatible_hand',alternative,alt_hand)
        other_choice=action_choice({'panel':selected_other['panel']},actions,gap)
        score_other=compute('score','independent_compatible_hand',alternative,alt_hand)
        original_better=all(paired_diff(group['panel'],candidate,0)[2]<=0 for group in (score_truth,score_other) for candidate in range(1,len(actions)))
        reversal=(truth_choice!=other_choice and paired_diff(score_truth['panel'],truth_choice,other_choice)[1]>=gap
                  and paired_diff(score_other['panel'],other_choice,truth_choice)[1]>=gap
                  and paired_diff(score_truth['panel'],truth_choice,public_choice)[1]>=gap)
        public_gain=(public_choice!=0 and all(paired_diff(group['panel'],public_choice,0)[1]>=gap for group in (score_truth,score_other)))
    else:original_better=False
    all_streams=[s for row in changed.values() for s in row['rng']]
    if len(set(all_streams))!=len(all_streams):raise ValueError('Independent selection and score seed streams intersect')
    cls='hand_flip' if reversal else 'public_gain' if public_gain else 'original_empirical' if original_better else 'uncertain'
    return {'status':'scored','classification':cls,'actions':actions,'action_families':[action_family(origin,a,engine.cards) for a in actions],
            'actual_hand_condition_id':canonical_sha(sorted(actual)),
            'compatible_hand_condition_id':canonical_sha(sorted(alt_hand)) if alt_hand is not None else None,
            'pick_public':public_choice,'pick_factual_hand':truth_choice,'pick_other_hand':other_choice,
            'public_vs_off':paired_diff(score_truth['panel'],public_choice,0),
            'hand_vs_public':paired_diff(score_truth['panel'],truth_choice,public_choice),
            'hand_vs_off':paired_diff(score_truth['panel'],truth_choice,0),
            'independent_actual_bank':score_truth,'independent_alternative_bank':score_other,'world_streams':changed}


def calculate_source(subject,episode,runtime,binding,engine,learned,prior,frozen_A,plan,check):
    from ptcg_lab.direct_hand_agent import DirectHandAgent
    from ptcg_lab.opponent_hand_search import Rollout
    from ptcg_lab.tr17_memory_agent import ZoneMemoryAgent
    aligned,header,steps,frames,history=source_context(episode,subject['source']['sha256']); task=subject['task'];seat=task['seat']
    official=frozen_full_transcript(task,binding,history)
    if official['first_difference'] is not None:raise ValueError('Independent source did not reproduce all frozen opponent actions')
    roots,n=pick_blind_root(aligned,steps,seat,subject['source']['sha256']); representative=roots[0]['step'] if roots else None
    player=DirectHandAgent(runtime,seat,task); A=ZoneMemoryAgent(frozen_A,seat,task['policy_seed']+seat); rule=Rollout(engine); result=None; legal_count=0
    for item,target in aligned:
        if item['seat']!=seat:continue
        check(); obs=item['observation']; official_action=frames[target['visual_index']+1]['selected']; baseline=player.choose(obs); alt=A.choose(obs)
        if baseline!=official_action:raise ValueError('Learner action replay changed')
        options=candidate_actions(obs,baseline,alt,rule) if obs['current']['turn']>0 and len(obs['select']['option'])>1 else [baseline]
        legal_count+=len(options)>1
        if item['step']!=representative:continue
        token=steps[item['step']][seat]['observation'].get('search_begin_input')
        if len(options)<2 or token is None:
            result={'status':'unavailable','reason':'missing_native_root_or_alternative'}
        else:
            result=score_actions(obs,{'step':item['step'],'hand':target['opponent_hand']},token.encode('ascii'),options,clone(player),task,binding,history,
                                 prior,engine,learned,f'{subject["source"]["sha256"]}:{item["step"]}',check,plan)
        result.update(step=item['step'],round=item['round'],representative_inclusion_probability=1/n)
    return {**subject,'root':result,'eligible_prompts':n,'prompts_with_full_alternative':legal_count,
            'fact_opponent_actions':official,'completed_games':len(header['complete_games'])}


def worker(parameters):
    import torch
    from ptcg_lab.direct_hand_agent import DirectHandRuntime
    from ptcg_lab.evaluate import load_official
    from ptcg_lab.hs3_hand_reset import paired_native_engine
    from ptcg_lab.hs4_response_policy import ResponseModel,ResponsePolicy
    from ptcg_lab.own_looking_prior import OwnLookingPrior

    start=time.monotonic(); p=read_json(parameters); torch.set_num_threads(1)
    for item in p['runtime']:verify(item)
    plan=read_json(verify(p['protocol'])); settings=read_json(verify(plan['unchanged_calibration_protocol'])); binding=read_json(verify(settings['official_formal_binding']))
    for component in read_json(verify(settings['native_windows_official']))['files'].values():verify(component)
    runtime=DirectHandRuntime(ROOT,binding); engine=paired_native_engine(verify(settings['native_windows_paired']))
    protocol=read_json(verify(settings['DH1_protocol'])); metadata=read_json(verify(protocol['card_metadata']));decks=read_json(verify(protocol['training_prior']))['decks']
    prior=OwnLookingPrior(metadata['cards'],[d['cards'] for d in decks]); model=ResponseModel()
    model.load_state_dict(torch.load(verify(settings['response_model']),map_location='cpu',weights_only=True)['model'],strict=True)
    learned=ResponsePolicy(model,engine.cards,engine.attacks); out=parameters.parent; make=load_official(out);journal=out/'ACTION_DEVELOPMENT.jsonl'
    slice=read_json(verify(p['source_slice'])); seen=set(slice['excluded_trace_sha256']);tasks=slice['tasks']
    def check():
        if time.time()>p['deadline_unix']-10:raise TimeoutError('Bound action diagnostic reached its wall time')
    for index,task in enumerate(tasks,1):
        check(); tick=time.monotonic(); source=live_source(out,task,binding,runtime,make)
        if source['source_trace_sha256'] in seen:raise ValueError('Dependent development BO3')
        seen.add(source['source_trace_sha256'])
        with gzip.open(verify(source['source']),'rt',encoding='utf-8') as stream:episode=json.load(stream)
        result=calculate_source(source,episode,runtime,binding,engine,learned,prior,plan['A'],plan,check)
        result['elapsed_source_seconds']=time.monotonic()-tick;append_series(journal,result)
        atomic_json(out/'PROGRESS.json',{'at':utcnow(),'mode':'action_dev','accepted_complete_sources':index,'target_sources':len(tasks)})
    receipt=out/'CALIBRATION_RESULT.json'
    atomic_json(receipt,{'at':utcnow(),'journal':ref(journal),'accepted_complete_sources':len(tasks),'source_slice':p['source_slice'],
        'seconds':time.monotonic()-start,'training_steps':0,'formal_BO3':0})
    print(ref(receipt),flush=True)


if __name__=='__main__':worker(Path(sys.argv[1]).resolve())
