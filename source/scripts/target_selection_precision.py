"""Rescore archived target-selection pairs without changing the calibrated judge."""
from collections import Counter
import gzip
import json
from math import sqrt
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.agents import validate_action
from ptcg_lab.hs4_replay_audit import decision_view, exact_world
from ptcg_lab.hs1_replay_labels import canonical_sha
from ptcg_lab.io import append_series, atomic_json, read_json
from scripts.decision_opportunity_probe import clone, rank, verify_factual
from scripts.decision_opportunity_scoring import paired_diff
from scripts.hs4_register import ref, verify
from scripts.looking_action_worker import BranchOpponent, native_grid
from scripts.panel_response_worker import branch, material_check, native_root, source_context
from scripts.target_selection_audit import action_cards


def signature(view):
    menu = view['select']
    effect = menu.get('effect') or {}
    state = view['current']
    return (state['round'],state['turn'],state['yourIndex'],menu['context'],
            effect.get('id'),effect.get('serial'),effect.get('playerIndex'))


class SelectionRoute:
    """Audit all successive choices of this effect while using unmodified DH1."""
    def __init__(self, actor, view, action):
        self.actor = actor
        self.effect = signature(view)
        self.path = []
        self.finished = False
        self.following_state = None
        self.add(view,action)

    def add(self, view, action):
        validate_action(view,action)
        resolved = action_cards(view, action,{})
        self.path.append({'action':action,'remain':view['select']['remainDamageCounter'],
                          'targets':[(x['owner'],x['card'],x['serial'],x['area'],x['index']) for x in resolved]})

    def choose(self, view):
        action = self.actor.choose(view)
        if not self.finished:
            if signature(view)==self.effect:
                self.add(view,action)
            else:
                self.finished = True
                if view['current']['turn']==self.effect[1]:
                    current = {k:v for k,v in view['current'].items() if k!='turnActionCount'}
                    self.following_state = canonical_sha([current,view['select']])
        return action


def target_multiset(route):
    return Counter((owner,card,serial) if serial is not None else (owner,card,zone,index)
                   for step in route for owner,card,serial,zone,index in step['targets'])


def full_grid(engine,origin,token,proposal,worlds,hand,actions,player,task,binding,prefix,rule,check):
    results = []
    for world,seed in zip(*worlds,strict=True):
        check()
        scores = []
        try:
            material_check(world,proposal,hand)
            root = native_root(engine,origin,token,world,seed)
            view = decision_view(root['observation'],origin)
            for first in actions:
                check()
                opponent = BranchOpponent(task,binding,prefix)
                try:
                    actor = SelectionRoute(clone(player),view,first)
                    stat = branch(engine,root,origin,first,actor,opponent,rule,seed,check,True,())
                    scores.append({'terminal':stat['terminal'],'opponent_prize':stat['risk'],'steps':stat['steps'],
                                   'complete_effect_path':actor.path,'following_state':actor.following_state,
                                   'resolved_before_first_post_effect_actor_prompt':actor.finished})
                except ValueError as error:
                    scores.append({'terminal':None,'error':str(error)})
                finally:
                    opponent.close()
        except ValueError as error:
            scores = [{'terminal':None,'error':str(error)} for _ in actions]
        finally:
            engine.end()
        paths = [arm.get('complete_effect_path') for arm in scores]
        reordered = bool(all(paths) and paths[0]!=paths[1] and target_multiset(paths[0])==target_multiset(paths[1])
                         and scores[0]['following_state'] is not None
                         and scores[0]['following_state']==scores[1]['following_state'])
        # A reorder has no distinct target allocation. Keep the native scores for audit.
        results.append({'seed':seed,'arms':scores,'pure_target_reorder':reordered})
    return results


def paired_stats(rows):
    panel = []
    missing = 0
    for row in rows:
        scores = [x['terminal'] for x in row['arms']]
        missing += sum(a is None for a in scores)
        if row['pure_target_reorder'] and None not in scores:
            scores[1] = scores[0]
        panel.append([[x] for x in scores])
    mean,lower,upper = paired_diff(panel,1,0)
    deltas = [(.5 if b[0] is None else b[0])-(.5 if a[0] is None else a[0]) for a,b in panel]
    n = len(deltas)
    sd = sqrt(sum((d-mean)**2 for d in deltas)/(n-1)) if n>1 else 0.
    # Approximate simultaneous Wilson limits for the four half-unit events
    # whose signed sum is the bounded paired utility difference.
    def wilson(count):
        z = 2.4977054744
        p = count/n
        cen = (p+z*z/(2*n))/(1+z*z/n)
        radius = z*sqrt(p*(1-p)/n+z*z/(4*n*n))/(1+z*z/n)
        return max(0.,cen-radius),min(1.,cen+radius)
    positives = [wilson(sum(d>=level for d in deltas)) for level in (.5,1.)]
    negatives = [wilson(sum(d<=-level for d in deltas)) for level in (.5,1.)]
    ci = [.5*(sum(p[0] for p in positives)-sum(q[1] for q in negatives)),
          .5*(sum(p[1] for p in positives)-sum(q[0] for q in negatives))]
    censor = missing/n
    return {'n':n,'paired_point':[mean,lower,upper],
            'conservative_95':[max(-1.,ci[0]-censor),min(1.,ci[1]+censor)],'paired_sd':sd,
            'complete_worlds':sum(all(a['terminal'] is not None for a in row['arms']) for row in rows),
            'allocation_reorders':sum(x['pure_target_reorder'] for x in rows),
            'signed_pairs':dict(Counter('up' if d>0 else 'down' if d<0 else 'tie' for d in deltas))}


def effect_label(values, gap):
    bounds = [v['conservative_95'] for v in values.values()]
    if all(lo>0 and values[key]['paired_point'][1]>=gap
           for key,(lo,hi) in zip(values,bounds,strict=True)):
        return 'positive'
    if all(hi<0 and values[key]['paired_point'][2]<=-gap
           for key,(lo,hi) in zip(values,bounds,strict=True)):
        return 'negative'
    return 'uncertain'


def precision_case(case,runtime,binding,engine,prior,plan,check,progress):
    from ptcg_lab.direct_hand_agent import DirectHandAgent
    from ptcg_lab.opponent_hand_search import Rollout

    start = time.monotonic()
    source = case['source']
    with gzip.open(verify(source),'rt',encoding='utf-8') as stream:
        episode = json.load(stream)
    aligned,header,steps,frames,history = source_context(episode,source['sha256'])
    task = case['task']
    seat,step = task['seat'],case['step']
    player = DirectHandAgent(runtime,seat,task)
    for obs,target in aligned:
        if obs['seat']!=seat:
            continue
        origin = obs['observation']
        act = player.choose(origin)
        if act!=frames[target['visual_index']+1]['selected']:
            raise ValueError('The frozen public learner does not reproduce the historical prefix')
        if obs['step']==step:
            break
    else:
        raise ValueError('Frozen target decision absent from raw source')
    if origin['select']['context']!=case['context'] or act!=case['original']:
        raise ValueError('Source legal menu is not the registered root')
    for action in (case['original'],case['alternate']):
        validate_action(origin,action)
    if sorted(case['original'])==sorted(case['alternate']):
        raise ValueError('Pure reordering of an action list cannot define a correction')
    token = steps[step][seat]['observation']['search_begin_input'].encode('ascii')
    proposal = prior.proposal(player.tracker._pf1_belief,origin,player.deck)
    factual = target['opponent_hand']
    law = None if proposal is None else proposal.condition(factual)
    if law is None:
        return {'case':case,'unavailable':'conditioned_joint_law_no_support','elapsed_seconds':time.monotonic()-start}
    identity = f"{source['sha256']}:{step}"
    sample = proposal.bank(identity+':other-hands','hand-priority',16)
    alt = next((w[4] for w in sample[0] if Counter(w[4])!=Counter(factual) and proposal.condition(w[4]) is not None),None)
    hands = {'factual':factual}
    if alt is not None:
        hands['other'] = alt
    prefix = [(v,a) for k,who,v,a in history if k<step and who==1-seat]
    snapshot = clone(player)
    rule = Rollout(engine)
    seed = rank(source['sha256'],'DH3_factual_route_only',step)&0xffffffff
    native = {}
    actual_round = origin['current']['round']
    guide = [(origin,act),*((v,a) for k,who,v,a in history if k>step and v['current'] and v['current']['round']==actual_round)]
    try:
        root = native_root(engine,origin,token,exact_world(origin,frames[target['visual_index']]['current']),seed)
        native = verify_factual(engine,root,origin,guide,frames[target['terminal_visual_index']]['current'],seed,check)
    except ValueError as exc:
        native = {'error':str(exc)}
    finally:
        engine.end()
    progress('factual_route_checked',{'native':native})
    routes = [case['original'],case['alternate']]
    old = {}
    if case['verify_exact_old_16']:
        for name,hand in hands.items():
            suffix = 'factual' if name=='factual' else 'compatible'
            key = 'score-'+suffix
            bank = proposal.bank(identity+':'+key,key,16,proposal.condition(hand))
            if list(bank[1])!=case['old_score_seeds'][key]:
                raise ValueError('The original DH5 score seeds no longer replay')
            result = native_grid(engine,origin,token,bank,routes,snapshot,task,binding,prefix,rule,None,check,hand)
            points = paired_diff(result['panel'],1,0)
            old[name] = {'pair':points,'expected':case['old_pair_gains'][name],'match':points==case['old_pair_gains'][name]}
        progress('historical_16_checked',{'comparisons':old})
    groups = {name:[] for name in hands}
    seed_history = {seed for s in case['old_score_seeds'].values() for seed in s}
    def sample_batch(batch):
        for name,hand in hands.items():
            key = f'DH6-precision:{case["slot"]}:{batch}:{name}'
            sampled = proposal.bank(identity+':'+key,key,32,proposal.condition(hand))
            if seed_history.intersection(sampled[1]) or len(set(sampled[1]))!=32:
                raise ValueError('Precision and historical world streams collided')
            seed_history.update(sampled[1])
            groups[name].append(full_grid(engine,origin,token,proposal,sampled,hand,routes,snapshot,task,binding,prefix,rule,check))
            progress('independent_bank_complete',{'role':name,'batch':batch,'pairs':groups[name][-1]})
    for batch in range(2):
        sample_batch(batch)
    interim = {k:paired_stats(sum(v,[])) for k,v in groups.items()}
    labels = [effect_label({k:paired_stats(v[i]) for k,v in groups.items()},plan['gap']) for i in range(2)]
    grade = effect_label(interim,plan['gap']) if len(interim)==2 else 'uncertain_missing_hand'
    unstable = (grade=='uncertain' and len(interim)==2 and any(
        v['paired_sd']>=plan['expansion_min_paired_sd'] and abs(v['paired_point'][0])>=plan['expansion_min_abs_point']
        for v in interim.values()))
    if unstable and case['eligible_for_expansion']:
        for batch in range(2,4):
            sample_batch(batch)
    resolved = {k:paired_stats(sum(v,[])) for k,v in groups.items()}
    return {'case':case,'engine_factual_route':native,'historical_16_reproduction':old,'initial_64':interim,
            'initial_batch_labels':labels,'label_64':grade,'expanded':unstable and case['eligible_for_expansion'],
            'final':resolved,'final_label':effect_label(resolved,plan['gap']) if len(resolved)==2 else 'uncertain_missing_hand',
            'batches':groups,'elapsed_seconds':time.monotonic()-start}


def worker(parameters):
    import torch
    from ptcg_lab.direct_hand_agent import DirectHandRuntime
    from ptcg_lab.hs3_hand_reset import paired_native_engine
    from ptcg_lab.own_looking_prior import OwnLookingPrior

    torch.set_num_threads(1)
    params = read_json(parameters)
    plan = read_json(verify(params['protocol']))
    for entry in plan['runtime']:
        verify(entry)
    settings = read_json(verify(plan['calibration_protocol']))
    binding = read_json(verify(settings['official_formal_binding']))
    runtime = DirectHandRuntime(ROOT,binding)
    engine = paired_native_engine(verify(settings['native_windows_paired']))
    previous = read_json(verify(settings['DH1_protocol']))
    metadata = read_json(verify(previous['card_metadata']))
    decks = read_json(verify(previous['training_prior']))['decks']
    prior = OwnLookingPrior(metadata['cards'],[d['cards'] for d in decks])

    def check():
        if time.time()>params['deadline_unix']-20:
            raise TimeoutError('Bound DH6 native precision lane reached its deadline')

    out = parameters.parent/'PRECISION.jsonl'
    for case in params['cases']:
        check()
        def progress(event, data):
            checkpoint = {'slot':case['slot'],'event':event,'source':case['source'],'data':data}
            append_series(parameters.parent/'CHECKPOINTS.jsonl',checkpoint)
            atomic_json(parameters.parent/'PROGRESS.json',{'slot':case['slot'],'event':event})
        append_series(out,precision_case(case,runtime,binding,engine,prior,plan,check,progress))
    atomic_json(parameters.parent/'RESULT.json',{'journal':ref(out),'slots':[c['slot'] for c in params['cases']]})


if __name__=='__main__':
    worker(Path(sys.argv[1]).resolve())
