"""Find outcome-blind split-KO candidates and verify the complete native effect."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.damage_counter_plan import DamageAllocation, allocation, effect_identity
from ptcg_lab.hs4_replay_audit import decision_view
from ptcg_lab.io import read_json
from scripts.decision_opportunity_probe import clone, rank
from scripts.hs4_register import verify
from scripts.panel_response_worker import native_root, source_context


def eligible(episode,task,metadata):
    seat=task['seat']
    prior=None
    picked=[]
    for step,states in enumerate(episode['steps'][:-1]):
        node=states[seat]
        obs=node['observation']
        if node['status']!='ACTIVE' or not obs or not obs.get('select'):
            if any(x['status']=='ACTIVE' for x in states):
                prior=None
            continue
        menu=obs['select']
        if menu['context']!=14:
            prior=None
            continue
        key=effect_identity(obs)
        if key==prior:
            continue
        prior=key
        program=allocation(obs,metadata)
        if program:
            picked.append({'step':step,'counter_budget':menu['remainDamageCounter'],'program_length':len(program),
                           'source_card':(menu.get('effect') or {}).get('id'),
                           'has_native_token':bool(obs.get('search_begin_input'))})
    selected=min(picked,key=lambda q:rank(str(task['policy_seed']),'DH6-split-KO-source',q['step']),default=None)
    return {'eligible_effects':len(picked),'representative':selected,
            'initial_token_coverage':sum(x['has_native_token'] for x in picked)}


def resolve_effect(engine,root,origin,first,actor,seed,max_steps=36):
    """Continue the same effect and its prize selection, then stop before a new tactic."""
    from ptcg_lab.agents import validate_action
    from ptcg_lab.hs4_replay_audit import action_family

    engine.reset_branch_rng(seed)
    seat=origin['current']['yourIndex']
    start=len(origin['current']['players'][seat]['prize'])
    initial=decision_view(root['observation'],origin)
    identity=effect_identity(initial)
    history=[]
    logs=[]
    state=root
    action=first
    cursor='step_cap'
    for _ in range(max_steps):
        view=decision_view(state['observation'],origin)
        validate_action(view,action)
        history.append({'select':view['select']['context'],'remain':view['select']['remainDamageCounter'],
                        'action':action,'family':action_family(view,action,engine.cards)})
        state=engine.step(state,action)
        view=decision_view(state['observation'],origin)
        cur,menu=view['current'],view.get('select')
        logs.extend(view.get('logs') or [])
        if cur['result']>=0:
            cursor='terminal'
            break
        if not menu or cur['yourIndex']!=seat:
            cursor='new_actor_or_boundary'
            break
        same=effect_identity(view)==identity
        is_prize=menu['context']==7 and bool(menu['option']) and all(
            o.get('area')==6 and o.get('playerIndex')==seat for o in menu['option'])
        if not same and not is_prize:
            cursor='next_ordinary_prompt'
            break
        action=actor.choose(view)
    else:
        cur=decision_view(state['observation'],origin)['current']
    counters=Counter(log.get('serial') for log in logs if log['type']==16 and log.get('putDamageCounter'))
    removed=set(log.get('serial') for log in logs if log.get('type')==6 and log.get('fromArea') in (4,5)
                and log.get('toArea')==3 and log.get('playerIndex')==1-seat)
    return {'path':history,'pending_boundary':cursor,'knocked_out_targets':sorted(set(counters)&removed),
            'prizes_taken':start-len(cur['players'][seat]['prize']),'terminal':cur['result'],
            'events':dict(Counter(log['type'] for log in logs))}


def compare(source,task,step,runtime,engine,prior,world_count=2):
    from ptcg_lab.direct_hand_agent import DirectHandAgent

    with gzip.open(verify(source),'rt',encoding='utf-8') as stream:
        episode=json.load(stream)
    aligned,_,steps,frames,_=source_context(episode,source['sha256'])
    seat=task['seat']
    player=DirectHandAgent(runtime,seat,task)
    for row,target in aligned:
        if row['seat']!=seat:
            continue
        origin=row['observation']
        original=player.choose(origin)
        if original!=frames[target['visual_index']+1]['selected']:
            raise ValueError('Frozen DH1 prefix does not equal fact')
        if row['step']==step:
            break
    else:
        raise ValueError('No registered source root')
    if not allocation(origin,engine.cards):
        raise ValueError('Source does not meet pre-action multi-KO eligibility')
    token=steps[step][seat]['observation'].get('search_begin_input')
    proposal=prior.proposal(player.tracker._pf1_belief,origin,player.deck)
    if token is None or proposal is None:
        return {'status':'unavailable','reason':'missing_token_or_prior_support'}
    token=token.encode('ascii')
    worlds,seeds=proposal.bank(f"{source['sha256']}:{step}:DH6-mechanics",'score-mechanics',world_count)
    pairs=[]
    for world,seed in zip(worlds,seeds,strict=True):
        try:
            root=native_root(engine,origin,token,world,seed)
            view=decision_view(root['observation'],origin)
            program=allocation(view,engine.cards)
            changed=DamageAllocation(clone(player),view,engine.cards,program)
            candidate=changed.override(view,original)
            base=resolve_effect(engine,root,origin,original,clone(player),seed)
            split=resolve_effect(engine,root,origin,candidate,changed,seed)
            pairs.append({'seed':seed,'base':base,'split':split})
        except ValueError as exc:
            pairs.append({'seed':seed,'unavailable':str(exc)})
        finally:
            engine.end()
    return {'status':'paired','pairs':pairs}


def components(calibration):
    import torch
    from ptcg_lab.direct_hand_agent import DirectHandRuntime
    from ptcg_lab.hs3_hand_reset import paired_native_engine
    from ptcg_lab.own_looking_prior import OwnLookingPrior

    torch.set_num_threads(1)
    binding=read_json(verify(calibration['official_formal_binding']))
    runtime=DirectHandRuntime(ROOT,binding)
    engine=paired_native_engine(verify(calibration['native_windows_paired']))
    direct=read_json(verify(calibration['DH1_protocol']))
    metadata=read_json(verify(direct['card_metadata']))['cards']
    decks=read_json(verify(direct['training_prior']))['decks']
    prior=OwnLookingPrior(metadata,[d['cards'] for d in decks])
    return runtime,engine,prior
