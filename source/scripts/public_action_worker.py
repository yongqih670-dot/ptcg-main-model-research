"""Evaluate crossed candidate coverage and selection precision with the DH4 judge."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ptcg_lab.agents import validate_action
from ptcg_lab.hs4_replay_audit import action_family
from ptcg_lab.io import append_series, atomic_json, read_json, utcnow
from scripts.decision_opportunity_probe import candidate_actions, clone
from scripts.decision_opportunity_scoring import action_choice
from scripts.hs4_register import ref, verify
from scripts.looking_action_worker import native_grid
from scripts.panel_response_worker import (frozen_full_transcript, live_source, material_check,
                                           pick_blind_root, source_context)

ARMS = ('legacy_8', 'wide_8', 'legacy_16', 'wide_16')


def expanded_menu(obs, old, rule, additions):
    """Keep the original ordered menu and add first family-diverse, then ranked edits."""
    selection = obs['select']
    base = old[0]
    signatures = {tuple(sorted(a)) for a in old}
    available = []

    def add(action):
        validate_action(obs, action)
        signature = tuple(sorted(action))
        if signature not in signatures:
            signatures.add(signature)
            available.append((action, action_family(obs, action, rule.engine.cards)))

    add(rule.choose(obs))
    ranked = sorted(range(len(selection['option'])),
                    key=lambda i:(-rule.score(obs, selection['option'][i]), i))
    if len(base) > selection['minCount']:
        for i in range(len(base)):
            add(base[:i]+base[i+1:])
    for i in ranked:
        if i in base:
            continue
        if len(base) < selection['maxCount']:
            add(base+[i])
        for j in reversed(range(len(base))):
            add(base[:j]+[i]+base[j+1:])
    existing = {action_family(obs,a,rule.engine.cards) for a in old}
    unseen = []
    for action,family in available:
        if family not in existing:
            unseen.append(action)
            existing.add(family)
    ranked_actions = unseen+[a for a,_ in available if a not in unseen]
    return old+ranked_actions[:additions], len(old)+len(available)


def choices(select, actions, n_old, gap):
    return dict(zip(ARMS, [
        action_choice({'panel':[w[:size] for w in select[:worlds]]}, actions[:size], gap)
        for worlds,size in ((8,n_old), (8,len(actions)), (16,n_old), (16,len(actions)))
    ],strict=True))


def assess(origin, target, token, old, player, task, binding, history, prior, engine, identity, check, plan):
    from ptcg_lab.opponent_hand_search import Rollout

    rule = Rollout(engine)
    actions, enumerable = expanded_menu(origin,old,rule,plan['extra_alternatives'])
    families = [action_family(origin,a,engine.cards) for a in actions]
    prefix = [(obs,act) for k,seat,obs,act in history if k<target['step'] and seat==1-task['seat']]
    proposal = prior.proposal(player.tracker._pf1_belief,origin,player.deck)
    factual = target['hand']
    factual_law = None if proposal is None else proposal.condition(factual)
    if factual_law is None:
        return {'status':'unavailable', 'reason':'conditioned_joint_law_no_support'}
    seeds = {}
    misses = {}
    before = time.monotonic()

    def grid(name, count, candidates, law=None, hand=None):
        worlds = proposal.bank(identity+':'+name,name,count,law)
        if hand is not None:
            for world in worlds[0]:
                material_check(world,proposal,hand)
        seeds[name] = worlds[1]
        data = native_grid(engine,origin,token,worlds,candidates,player,task,binding,prefix,rule,None,check,hand)
        misses[name] = data['unavailable_branches']
        return data['panel']

    selection = grid('public-select',16,actions)
    nominees = choices(selection,actions,len(old),plan['gap'])
    material = sorted({0,*nominees.values()})
    # Even rejected nominees have two shadow routes when independently selected
    # by a crossed treatment. There is no selection from the score banks.
    hands = proposal.bank(identity+':other-hands','hand-priority',plan['compatible_hand_draws'])
    seeds['hand-draws'] = hands[1]
    alternative = next((w[4] for w in hands[0] if Counter(w[4]) != Counter(factual)
                        and proposal.condition(w[4]) is not None),None)
    banks = {}
    if len(material)>1:
        to_score = [actions[i] for i in material]
        banks['factual'] = grid('score-factual',16,to_score,factual_law,factual)
        if alternative is not None:
            banks['other'] = grid('score-compatible',16,to_score,proposal.condition(alternative),alternative)
    all_seeds = [seed for group in seeds.values() for seed in group]
    if len(set(all_seeds)) != len(all_seeds):
        raise ValueError('Public selection and independent world streams intersect')
    return {'status':'scored','actions':actions,'families':families,'old_candidates':len(old),
            'enumerated_candidates':enumerable,'nominees':nominees,'score_action_indices':material,
            'has_compatible_hand':alternative is not None,'selection':selection,'scores':banks,
            'world_seeds':seeds,'unavailable_branches':misses,'score_seconds':time.monotonic()-before}


def replay(subject,episode,runtime,binding,engine,prior,frozen_A,plan,check):
    from ptcg_lab.direct_hand_agent import DirectHandAgent
    from ptcg_lab.opponent_hand_search import Rollout
    from ptcg_lab.tr17_memory_agent import ZoneMemoryAgent

    digest = subject['source']['sha256']
    aligned, header, steps, frames, history = source_context(episode,digest)
    task = subject['task']
    seat = task['seat']
    official = frozen_full_transcript(task,binding,history)
    if official['first_difference'] is not None or official['deck_calls']==0:
        raise ValueError('Frozen opponent did not reproduce the authentic full series')
    roots, n = pick_blind_root(aligned,steps,seat,digest)
    if not roots:
        return {**subject,'root':None,'eligible_prompts':0,'fact_opponent_actions':official}
    representative = roots[0]['step']
    player = DirectHandAgent(runtime,seat,task)
    alternative = ZoneMemoryAgent(frozen_A,seat,task['policy_seed']+seat)
    rule = Rollout(engine)
    for item,target in aligned:
        if item['seat'] != seat:
            continue
        check()
        obs = item['observation']
        base = player.choose(obs)
        alt = alternative.choose(obs)
        if base != frames[target['visual_index']+1]['selected']:
            raise ValueError('Frozen learner did not reproduce the actual prefix')
        if item['step'] != representative:
            continue
        token = steps[representative][seat]['observation'].get('search_begin_input')
        old = candidate_actions(obs,base,alt,rule)
        if len(old)<2 or token is None:
            root = {'status':'unavailable','reason':'missing_native_root_or_alternative'}
        else:
            root = assess(obs,{'step':representative,'hand':target['opponent_hand']},token.encode('ascii'),old,
                          clone(player),task,binding,history,prior,engine,f'{digest}:{representative}',check,plan)
        root.update(step=representative,round=item['round'],representative_inclusion_probability=1/n)
        return {**subject,'root':root,'eligible_prompts':n,'fact_opponent_actions':official,
                'completed_games':len(header['complete_games'])}
    raise ValueError('Representative root did not occur in its raw episode')


def worker(parameters):
    import torch
    from ptcg_lab.direct_hand_agent import DirectHandRuntime
    from ptcg_lab.evaluate import load_official
    from ptcg_lab.hs3_hand_reset import paired_native_engine
    from ptcg_lab.own_looking_prior import OwnLookingPrior

    start = time.monotonic()
    params = read_json(parameters)
    torch.set_num_threads(1)
    plan = read_json(verify(params['protocol']))
    for receipt in plan['runtime']:
        verify(receipt)
    settings = read_json(verify(plan['frozen_calibration_protocol']))
    binding = read_json(verify(settings['official_formal_binding']))
    for component in read_json(verify(settings['native_windows_official']))['files'].values():
        verify(component)
    runtime = DirectHandRuntime(ROOT,binding)
    engine = paired_native_engine(verify(settings['native_windows_paired']))
    protocol = read_json(verify(settings['DH1_protocol']))
    metadata = read_json(verify(protocol['card_metadata']))
    decks = read_json(verify(protocol['training_prior']))['decks']
    prior = OwnLookingPrior(metadata['cards'],[d['cards'] for d in decks])
    out = parameters.parent
    make = load_official(out)
    journal = out/'PUBLIC_ACTION.jsonl'
    slice_ = read_json(verify(params['source_slice']))
    seen = set(slice_['excluded_trace_sha256'])

    def check():
        if time.time()>params['deadline_unix']-15:
            raise TimeoutError('Bound public action scoring reached its wall time')

    for index,task in enumerate(slice_['tasks'],1):
        check()
        tick = time.monotonic()
        source = live_source(out,task,binding,runtime,make)
        if source['source_trace_sha256'] in seen:
            raise ValueError('A public action source repeats an excluded BO3')
        seen.add(source['source_trace_sha256'])
        with gzip.open(verify(source['source']),'rt',encoding='utf-8') as stream:
            episode = json.load(stream)
        row = replay(source,episode,runtime,binding,engine,prior,plan['A'],plan,check)
        row['elapsed_source_seconds'] = time.monotonic()-tick
        append_series(journal,row)
        atomic_json(out/'PROGRESS.json',{'at':utcnow(),'accepted_complete_sources':index,
                                        'target_sources':len(slice_['tasks'])})
    atomic_json(out/'WORKER_RESULT.json',{'journal':ref(journal),'source_slice':params['source_slice'],
                                         'complete_sources':len(slice_['tasks']),'seconds':time.monotonic()-start})


if __name__ == '__main__':
    worker(Path(sys.argv[1]).resolve())
