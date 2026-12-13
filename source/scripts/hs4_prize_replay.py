"""Audit the next opponent turn following the original A EndTurn."""
from collections import Counter
from contextlib import ExitStack
from copy import copy,deepcopy
import json
import os
from pathlib import Path
from random import Random
import sys
import time
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
os.environ['OMP_NUM_THREADS']='1'
os.environ['MKL_NUM_THREADS']='1'
os.environ['CUDA_VISIBLE_DEVICES']=''

import torch
from ptcg_lab.agents import validate_action
from ptcg_lab.hs1_replay_labels import extract_aligned
from ptcg_lab.hs1_search_agent import public_branch
from ptcg_lab.hs2_examples import IndexedHandBelief
from ptcg_lab.hs4_hand_diagnostic import trajectory_sha
from ptcg_lab.hs4_loss_choices import active_card
from ptcg_lab.hs4_replay_audit import action_family,decision_view,exact_world,permuted_world,reconcile_visible
from ptcg_lab.io import append_series,atomic_json,read_json,utcnow
from ptcg_lab.opponent_hand_search import Rollout
from ptcg_lab.tr17_memory_agent import ZoneMemoryAgent
from scripts.hs4_attack_worker import factual_action
from scripts.hs4_diagnostic import source_episode
from scripts.hs4_pressure_probe import load_models
from scripts.hs4_register import priority,ref,verify

JUDGES=('old','rule')
EVENTS={0:'Shuffle',2:'TurnStart',3:'TurnEnd',4:'Draw',6:'MoveCard',8:'Switch',9:'Change',10:'Play',
        11:'Attach',12:'Evolve',14:'MoveAttached',16:'HpChange',22:'Coin'}


def family(view,action,cards):
    select=view['select']; context=select['context']
    if context==4:
        return 'promotion'
    if context==3:
        return 'switch_target'
    if context==22:
        return 'attachment_target'
    if select.get('deck') is not None:
        return 'deck_search_target'
    return action_family(view,action,cards)


def summarize_action(view,action,cards):
    turn=view['current']; seat=turn['yourIndex']; player=turn['players'][seat]
    opts=[view['select']['option'][i] for i in action]
    attacker=active_card(player)
    return {'side':seat,'turn':turn['turn'],'context':view['select']['context'],'turn_action_count':turn['turnActionCount'],
            'family':family(view,action,cards),'indices':list(action),'option_types':[o['type'] for o in opts],
            'attack_ids':[o['attackId'] for o in opts if o['type']==13],
            'active_card':attacker['id'] if attacker else None,'legal_attacks':[o['attackId']
                for o in view['select']['option'] if o['type']==13]}


def action_logs(logs,who):
    result=[]
    for log in logs:
        kind=EVENTS.get(log['type'],log['type'])
        if log.get('playerIndex')==who and kind in EVENTS.values():
            result.append({'type':kind,**{k:log[k] for k in ('cardId','serial','fromArea','toArea','serialTarget',
                'cardIdTarget','cardIdBench','serialBench','cardIdAfter','serialAfter','value') if k in log}})
    return result


def root_resources(line,full,opponent):
    zones=full['players'][opponent]
    source={card['serial']:card['id'] for card in zones['hand']}
    deck={card['serial']:card['id'] for card in zones['deck']}
    used={}; draws=[]; post_shuffle=False; all_events=[]
    for frame in line:
        events=action_logs(frame['logs'],opponent)
        for event in events:
            kind=event['type']; serial=event.get('serial')
            if kind=='Shuffle':
                post_shuffle=True
            if kind=='Draw' and serial in deck and not post_shuffle:
                draws.append(deck[serial])
            if serial in source and (kind in ('Play','Attach','Evolve') or kind=='MoveCard' and event.get('fromArea') in (2,'Hand')):
                used[serial]=source[serial]
        all_events.extend(events)
    return Counter(used.values()),draws,Counter(x['type'] for x in all_events)


def fact_line(replay,aligned,index):
    root,tag=aligned[index]; seat=root['seat']; turn=root['observation']['current']['turn']; steps=[]
    frames=replay['steps'][0][0]['visualize']
    for actor,label in aligned[index:]:
        view=actor['observation']
        if actor['round']!=root['round'] or view['current']['turn']>turn+1:
            break
        after=frames[label['visual_index']+1]
        steps.append({'view':view,'action':factual_action(replay,actor['step'],actor['seat']),'logs':after['logs'],
                      'after':after['current']})
    if not steps or (steps[-1]['after']['turn']<=turn+1 and steps[-1]['after']['result']<0):
        raise ValueError('Factual opponent reply has no boundary')
    raw=frames[tag['visual_index']]['current']
    prizes=len(raw['players'][1-seat]['prize'])-len(steps[-1]['after']['players'][1-seat]['prize'])
    labels={'factual_prizes':prizes,'boundary_turn':steps[-1]['after']['turn'],'boundary_result':steps[-1]['after']['result']}
    return steps,raw,labels


def end_view(view,origin,opp):
    turn=view['current']; seat=origin['current']
    if turn['result']<0 and turn['turn']<=seat['turn']+1:
        return None
    return {'prizes':len(seat['players'][opp]['prize'])-len(turn['players'][opp]['prize']),
            'turn':turn['turn'],'result':turn['result']}


def policy_path(engine,root,origin,opponent,first,policy,base,seed,cfg,check,forced=()):
    engine.reset_branch_rng(seed)
    actor=copy(base); actor.tracker=deepcopy(base.tracker)
    state=root; trace=[]; choices=Counter(); compare=[]
    round_id=origin['current']['round']; wins=[p['win'] for p in origin['current']['players']]
    for i in range(cfg['action_limit']+1):
        if i%16==0:
            check()
        view=public_branch(state['observation'],round_id,wins)
        result=end_view(view,origin,opponent)
        if result is not None:
            return {'status':'complete',**result,'summary':dict(choices),'witnesses':compare,'trace':trace}
        if i==cfg['action_limit'] or not view.get('select'):
            return {'status':'censored','summary':dict(choices),'witnesses':compare,'trace':trace}
        own=view['current']['yourIndex']==opponent
        action=first if i==0 else forced[i] if i<len(forced) else policy.choose(view) if own else actor.choose_with_decision(view)[0]
        validate_action(view,action)
        step=summarize_action(view,action,engine.cards) if own else None
        if step:
            choices[step['family']]+=1
        state=engine.step(state,action)
        if step:
            if step['legal_attacks']:
                compare.append([step['active_card'],step['legal_attacks'],step['attack_ids']])
            trace.append({**step,'events':[e['type'] for e in action_logs(state['observation'].get('logs') or [],opponent)]})
    raise AssertionError('Evaluated opponent turn is outside its action bound')


def teacher_path(engine,root,origin,opponent,line,policies,seed,check):
    engine.reset_branch_rng(seed)
    state=root; matched=0; mapping=({},{}); first={}; failure=None; stochastic=Counter()
    for i,frame in enumerate(line):
        if i%16==0:
            check()
        view=decision_view(state['observation'],origin)
        expected=decision_view(frame['view'],origin)
        status,mapping=reconcile_visible(expected,view,mapping)
        if status!='matched':
            failure={'index':i,'reason':status,'first_opp':expected['current']['yourIndex']==opponent,
                     'expected_family':family(expected,frame['action'],engine.cards),'stochastic':dict(stochastic)}
            break
        action=frame['action']; validate_action(view,action)
        if expected['current']['yourIndex']==opponent:
            for judge,policy in policies.items():
                if judge not in first:
                    response=policy.choose(view)
                    if response!=action:
                        first[judge]={'index':i,'factual':summarize_action(view,action,engine.cards),
                                      'chosen':summarize_action(view,response,engine.cards)}
        state=engine.step(state,action); matched=i+1
        stochastic.update(e['type'] for e in action_logs(state['observation'].get('logs') or [],opponent)
                          if e['type'] in ('Shuffle','Coin','Draw'))
    end=end_view(decision_view(state['observation'],origin),origin,opponent)
    return {'matched':matched,'failure':failure,'boundary':end,'first_opponent_divergence':first}


def run_source(archive,row,previous,assets,cfg,roster,seed,shared,check):
    repair,spec,engine,_,learned=assets
    digest,replay=source_episode([archive],row); aligned,_=extract_aligned(replay,digest,native_archive=True)
    if digest!=row['source_SHA256'] or trajectory_sha(aligned)!=row['public_trajectory_SHA256']:
        raise ValueError('Historical full-source identity differs')
    seat=row['candidate_seat']; other=1-seat; selected=row['selected']; belief=IndexedHandBelief(spec['opponent_deck_priors'])
    base=ZoneMemoryAgent(roster['A'],seat,seed+2*row['series_id']+seat)
    if shared:
        base.model,base.features=shared
    for i,(a,tag) in enumerate(aligned):
        if a['seat']==seat:
            check(); origin=a['observation']; belief.update(origin)
            if base.choose_with_decision(origin)[0]!=factual_action(replay,a['step'],seat):
                raise ValueError('Frozen A replay action mismatch')
            if not shared:
                shared[:]=[base.model,base.features]
            if a['step']==selected['step']:
                break
    first=factual_action(replay,a['step'],seat)
    if (a['step']!=selected['step'] or tag['public_sha256']!=selected['public_sha256'] or first!=selected['A_action']
            or origin['select']['option'][first[0]]['type']!=14):
        raise ValueError('Replay is not the same frozen EndTurn root')
    line,truth,labels=fact_line(replay,aligned,i)
    if labels['factual_prizes']!=previous['fact_A']['prize_windows'][1].get('opponent',0):
        raise ValueError('Independent boundary disagrees with earlier opponent prize labels')
    token=replay['steps'][a['step']][seat]['observation']['search_begin_input'].encode('ascii')
    prior=repair.proposal(belief,origin,a['own_deck'])
    if prior is None:
        raise ValueError('Prior lost the previously verified root')
    worlds=cfg['worlds']; old_key=f'continuity-mechanics:{cfg["original_mechanics_seed"]}:{digest}:{a["step"]}'
    sampled,seeds=prior.bank(old_key,'label-mechanics',worlds)
    needed,draws,events=root_resources(line,truth,other)
    exact=exact_world(origin,truth)
    condition=prior.condition(tag['opponent_hand'])
    conditioned=prior.bank(old_key,'label-mechanics',worlds,condition)[0] if condition is not None else []
    budgets={'public':sampled,'actual_hand':conditioned,
        'exact_cards_shuffled':[permuted_world(exact,Random(f'prize-reply:{digest}:{k}')) for k in range(worlds)],
        'exact_draw_prefix':[permuted_world(exact,Random(f'prize-reply:{digest}:{k}'),(0,len(draws))) for k in range(worlds)],
        'exact':[exact]*worlds}
    original=decision_view(origin,origin)
    policies={'old':learned,'rule':Rollout(engine)}
    record={**{k:row[k] for k in ('source_SHA256','public_trajectory_SHA256','opponent_id','candidate_seat','development_fold','cohort')},
            **labels,'factual_steps':len(line),'factual_events':dict(events),'factual_timeline':[
                {**summarize_action(x['view'],x['action'],engine.cards),
                'events':[event['type'] for event in action_logs(x['logs'],other)]} for x in line],
            'resource_diagnostic':{'needed_root_hand_cards':needed.total(),'used_pre_shuffle_draws':len(draws),
                'current_hand_condition_supported':condition is not None,'public_worlds':len(sampled),
                'worlds_containing_all_used_root_hand_cards':sum(not (needed-Counter(w[4])) for w in sampled)},
            'arms':{},'teacher':[]}
    for arm,bank in budgets.items():
        rows=[]
        for k,world in enumerate(bank):
            check()
            try:
                root=engine.begin(token,world)
                status,_=reconcile_visible(original,decision_view(root['observation'],origin),({},{}))
                if status!='matched':
                    rows.append({'status':'native_root_'+status}); continue
                result={'status':'matched','responders':{}}
                for judge,response in policies.items():
                    path=policy_path(engine,root,origin,other,first,response,base,seeds[k],cfg,check)
                    if arm=='public':
                        earlier=previous['mechanics'][judge][k]
                        target=earlier['A']['prize_windows'][1].get('opponent',0) if earlier['status']=='complete' else None
                        result[judge+'_prior_prizes']=target
                    result['responders'][judge]=path
                if arm in ('exact','exact_draw_prefix') and k<cfg['teacher_worlds']:
                    teacher=teacher_path(engine,root,origin,other,line,policies,seeds[k],check)
                    teacher.update(arm=arm,index=k)
                    if arm=='exact':
                        teacher['first_step_rescue']={}
                        for judge,first_difference in teacher['first_opponent_divergence'].items():
                            end=first_difference['index']+1
                            actions=[frame['action'] for frame in line[:end]]
                            teacher['first_step_rescue'][judge]=policy_path(engine,root,origin,other,first,policies[judge],
                                base,seeds[k],cfg,check,forced=actions)
                    record['teacher'].append(teacher)
                rows.append(result)
            finally:
                engine.end()
        record['arms'][arm]=rows
    base.close()
    return record


def main(path):
    torch.set_num_threads(1)
    params=read_json(path); run=path.parent
    diagnostic=read_json(verify(params['protocol'])); cfg=read_json(verify(diagnostic['continuity_protocol']))
    roster=read_json(verify(cfg['source_roster']))
    prior={r['source_SHA256']:r for r in map(json.loads,verify(diagnostic['previous_pairs']).read_bytes().splitlines())}
    sample=[r for r in map(json.loads,verify(diagnostic['previous_census']).read_bytes().splitlines()) if r['selected']]
    if len(sample)!=192 or set(prior)!={r['source_SHA256'] for r in sample}:
        raise ValueError('Previous immutable panel differs')
    if params.get('engineering'):
        picks=[]
        for seat in (0,1):
            for label in (0,1):
                rows=[r for r in sample if r['candidate_seat']==seat and
                      bool(prior[r['source_SHA256']]['fact_A']['prize_windows'][1].get('opponent',0))==bool(label)]
                picks.extend(sorted(rows,key=lambda r:priority('prize-fixture:'+r['source_SHA256']))[:2])
        sample=picks
    assets=load_models(cfg,roster,roster['windows_native'])
    out=run/'REPLY_AUDIT.jsonl'; out.touch(exist_ok=False)
    shared=[]
    with ExitStack() as stack:
        archives={name:stack.enter_context(ZipFile(verify(entry))) for name,entry in diagnostic['source_archives'].items()}
        seeds={name:read_json(verify(binding))['policy_seed'] for name,binding in diagnostic['source_schedules'].items()}
        def check():
            if time.time()>=params['deadline_unix']-45:
                raise TimeoutError('Bounded offline response audit reached its finishing reserve')
        for i,row in enumerate(sample,1):
            result=run_source(archives[row['cohort']],row,prior[row['source_SHA256']],assets,diagnostic['audit'],
                roster,seeds[row['cohort']],shared,check)
            append_series(out,result)
            if i==1 or i%4==0 or i==len(sample):
                atomic_json(run/'progress.json',{'at':utcnow(),'stage':'next_turn_path_audit','completed':i,'target':len(sample),
                                                  'independent_BO3_opened':0})
    atomic_json(run/'METRICS_INDEX.json',{'at':utcnow(),'protocol':params['protocol'],'complete':True,
                'source_BO3':len(sample),'engineering_only':bool(params.get('engineering')),'journal':ref(out)})


if __name__=='__main__':
    main(Path(sys.argv[1]).resolve())
