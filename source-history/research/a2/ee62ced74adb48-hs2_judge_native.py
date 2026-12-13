"""Native test of draw-order sensitivity and the old rule-judge switch."""
from collections import Counter
from pathlib import Path
import random
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import torch

from ptcg_lab.agents import validate_action
from ptcg_lab.hs4_replay_audit import decision_view, exact_world, reconcile_visible
from ptcg_lab.io import append_series, atomic_json, read_json, utcnow
from ptcg_lab.opponent_hand_search import Rollout
from scripts.damage_counter_mechanics import components
from scripts.decision_opportunity_probe import clone
from scripts.hs2_early_native import looking_options, prepare, scout, select
from scripts.hs2_hand_outcome_data import order, public_digest
from scripts.hs2_hand_outcome_revealed_fit import load_heads
from scripts.hs2_late_action import generate, load_episode
from scripts.hs4_register import ref, verify
from scripts.looking_action_worker import BranchOpponent
from scripts.panel_response_worker import native_root, source_context


def continue_game(engine, state, context, player, opponent, rule, check, limit, historical):
    init = context['origin']['current']
    seat, turn = init['yourIndex'], init['turn']
    switch = (turn+2 if historical else float('inf'))
    boundary = None
    for steps in range(limit+1):
        if steps % 24 == 0:
            check()
        view = decision_view(state['observation'], context['origin'])
        cur = view['current']
        if boundary is None and (cur['turn'] > turn+2 or cur['result'] >= 0):
            boundary = [len(p['prize']) for p in cur['players']]
        if cur['result'] >= 0:
            return {'terminal': .5 if cur['result'] == 2 else int(cur['result'] == seat),
                    'steps': steps+1, 'end_turn': cur['turn'], 'short_window_prizes_remaining': boundary}
        if steps == limit or not view.get('select') or cur['turn'] >= turn+36:
            break
        who = cur['yourIndex']
        if cur['players'][1-who]['hand'] is not None:
            raise ValueError('Nonacting private hand reached a continuation policy')
        policy = (player if who == seat else opponent) if cur['turn'] <= switch else rule
        action = policy.choose(view)
        validate_action(view, action)
        state = engine.step(state, action)
    return {'terminal': None, 'steps': steps+1, 'end_turn': cur['turn'], 'short_window_prizes_remaining': boundary}


def matched_pair(engine, context, task, panel, world, seed, variant, check):
    results = {}
    try:
        root = native_root(engine, context['origin'], context['token'], world, seed)
        view = decision_view(root['observation'], context['origin'])
        candidates = looking_options(view)
        if [candidates[m[0]]['id'] for m in context['moves']] != [c['id'] for c in context['target_cards']]:
            raise ValueError('The registered paired actions are no longer legal and identically ordered')
        for i, move in enumerate(context['moves']):
            opponent = BranchOpponent(task, panel, context['prefix'])
            try:
                engine.reset_branch_rng(seed)
                state = engine.step(root, move)
                results[str(i)] = continue_game(engine, state, context, clone(context['actor']), opponent,
                                                  Rollout(engine), check, 649, variant == 'old')
            finally:
                opponent.close()
    except ValueError as err:
        results = {str(i): {'terminal': None, 'reason': str(err)} for i in range(2)}
    finally:
        engine.end()
    return {'seed': seed, 'arms': results}


def factual_audit(engine, context, source, episode, panel, check):
    aligned, _, _, frames, _ = source_context(episode, source['source']['sha256'])
    step = source['root']['step']
    start = next(i for i,(a,_) in enumerate(aligned) if a['step'] == step)
    frame = aligned[start][1]
    terminal_i = frame['terminal_visual_index']
    turn = context['origin']['current']['turn']
    factual_rows = []
    for actor, label in aligned[start:]:
        if label['terminal_visual_index'] != terminal_i:
            break
        factual_rows.append((actor['observation'], frames[label['visual_index']+1]['selected']))
    # Compare the judge policy directly on authentic information sets, before any
    # future-shuffle mismatch makes a sequential replay uninformative.
    rule = Rollout(engine)
    fallback = Counter()
    first = None
    for view, action in factual_rows:
        now = view['current']
        if now['turn'] <= turn+2:
            continue
        family = 'multi_or_pass' if len(action) != 1 else str(view['select']['option'][action[0]]['type'])
        match = sorted(rule.choose(view)) == sorted(action)
        fallback.update(prompts=1, exact=match)
        fallback[f'type:{family}:total'] += 1
        fallback[f'type:{family}:different'] += not match
        if first is None and not match:
            first = {'turn': now['turn'], 'kind': family, 'acting_seat': now['yourIndex']}
    seed = 20261207
    initial = frames[frame['visual_index']]['current']
    truth = exact_world(context['origin'], initial)
    witnessed = {'factual_original_winner': frames[terminal_i]['current']['result'],
                 'rule_factual_prompt_agreement': dict(fallback), 'first_rule_disagreement': first,
                 'exact_native_prefix': 0, 'fully_reproduced_terminal': False}
    mapping = ({}, {})
    try:
        state = native_root(engine, context['origin'], context['token'], truth, seed)
        for i, (view, action) in enumerate(factual_rows):
            if i % 24 == 0:
                check()
            native = decision_view(state['observation'], context['origin'])
            status, mapping = reconcile_visible(decision_view(view, context['origin']), native, mapping)
            if status != 'matched':
                witnessed.update(stop=status, next_logged_types=[str(x['type']) for x in native.get('logs', [])])
                break
            state = engine.step(state, action)
            witnessed['exact_native_prefix'] += 1
        else:
            cur = decision_view(state['observation'], context['origin'])['current']
            witnessed['fully_reproduced_terminal'] = cur['result'] == witnessed['factual_original_winner']
            witnessed['stop'] = 'transcript_ended'
    except ValueError as err:
        witnessed['stop'] = str(err)
    finally:
        engine.end()
    return witnessed


def audit_case(engine, context, case, cfg, plan, panel, episode, check):
    case = case['case'] if 'case' in case else case
    task = case['source']['task']
    output = {'case': case, 'status': 'scored', 'factual_audit': factual_audit(engine, context, case, episode, panel, check), 'hands': []}
    for h, hand in enumerate(context['hands']):
        # Preassign first four archived confirmation draws. Only the draw-order
        # perturbation changes either deck. Prize identities, hand and native RNG stay fixed.
        original, seeds = context['worlds'].bank(context['key'], f'confirm-independent-terminal-hand-{h}',
                                                 plan['diagnostic_worlds_per_hand'], hand)
        outcomes = []
        for world, seed in zip(original, seeds, strict=True):
            changed = list(world)
            r = random.Random(f'HS2PRECISION-ORDER:{context["key"]}:{h}:{seed}')
            for zone in (0, 2):
                changed[zone] = list(world[zone]); r.shuffle(changed[zone])
                assert Counter(changed[zone]) == Counter(world[zone])
            outcomes.append({'baseline': matched_pair(engine, context, task, panel, world, seed, 'old', check),
                'same_allocations_changed_deck_order': matched_pair(engine, context, task, panel, changed, seed, 'old', check),
                'same_world_full_panel': matched_pair(engine, context, task, panel, world, seed, 'panel', check)})
        output['hands'].append({'hand_digest': order('early-natural-hand', *hand), 'matched_worlds': outcomes})
    return output


def run(path):
    from ptcg_lab.evaluate import load_official

    cfg = read_json(path)
    protocol, plan = read_json(verify(cfg['protocol'])), read_json(verify(cfg['action_binding']))
    for item in plan['runtime']:
        verify(item)
    torch.set_num_threads(1)
    panel = read_json(verify(protocol['official_sorting_panel']))
    cache = []
    mode = cfg['mode']
    if mode == 'survey':
        make = load_official(path.parent)
    else:
        _, engine, _ = components(read_json(verify(protocol['calibration'])))
        if mode == 'rank':
            models = load_heads(read_json(verify(protocol['endpoints'])))

    def check():
        if time.time() > cfg['deadline']-35:
            raise TimeoutError('Owned precision tranche reached the hard deadline')

    dest = path.parent/'JOURNAL.jsonl'
    for i, case in enumerate(cfg['assignments'],1):
        check()
        if mode == 'survey':
            source = generate(make, protocol, panel, case['task'], path.parent, cache)
            episode = load_episode(source)
            aligned, *_ = source_context(episode, source['source']['sha256'])
            result = {**source, 'complete_public_trajectory': public_digest(aligned,episode),
                      **scout(episode, case['task']['seat'])}
        else:
            episode = load_episode(case['source'])
            try:
                x = prepare(case, episode, engine, protocol, panel, cache, False)
                if x['status'] != 'ready':
                    result = {'case': case, **x}
                elif mode == 'judge_audit':
                    result = audit_case(engine, x, case, cfg, plan, panel, episode, check)
                elif mode == 'rank':
                    result = select(case, x, engine, models, plan['selection_worlds'], check)
                else:
                    from scripts.hs2_judge_trial import score
                    result = score(engine, x, case, plan, panel, check)
            except ValueError as exc:
                result = {'case': case, 'status': 'unavailable', 'reason': str(exc)}
        append_series(dest,result)
        atomic_json(path.parent/'PROGRESS.json', {'completed': i, 'scheduled': len(cfg['assignments'])})
    atomic_json(path.parent/'RESULT.json', {'at':utcnow(), 'journal':ref(dest), 'attempted':len(cfg['assignments'])})


if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve())
