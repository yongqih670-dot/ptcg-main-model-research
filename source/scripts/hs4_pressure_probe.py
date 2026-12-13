"""Separate A-turn drift, opponent decisions, and leaf-value error in pressure roots."""
from collections import Counter, defaultdict
from contextlib import ExitStack
import json
from pathlib import Path
import random
import sys
import time
from zipfile import ZipFile

import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ptcg_lab.agents import validate_action
from ptcg_lab.hs1_replay_labels import extract_aligned
from ptcg_lab.hs1_search_agent import public_branch
from ptcg_lab.hs2_examples import IndexedHandBelief
from ptcg_lab.hs2_predictor import load
from ptcg_lab.hs3_hand_reset import JUDGE, IncompatiblePublicRoot, legal_hand_resets, paired_native_engine, score_leaves
from ptcg_lab.hs4_hand_diagnostic import terminal_bank, trajectory_sha
from ptcg_lab.hs4_repaired_prior import PublicDeckPrior
from ptcg_lab.hs4_response_policy import ResponseModel, ResponsePolicy
from ptcg_lab.io import append_series, atomic_json, read_json, utcnow
from ptcg_lab.opponent_hand_search import Rollout, rollout_choice
from scripts.hs4_diagnostic import source_episode
from scripts.hs4_register import ref, verify
from scripts.hs4_response_fit import finalize, worker_inputs


def actual_action(replay, step, seat):
    action = replay['steps'][step+1][seat]['action']
    return action['action'] if isinstance(action, dict) else action


def as_root(engine, public, token, world):
    turn = public['current']['round']
    wins = [p['win'] for p in public['current']['players']]
    root = engine.begin(token.encode('ascii'), world)
    visible = public_branch(root['observation'], turn, wins)
    expected = public_branch(public, turn, wins)
    if visible['select'] != expected['select'] or visible['current'] != expected['current']:
        raise IncompatiblePublicRoot('Native pressure root projection differs')
    return root, turn, wins


def anchored_turn(engine, public, token, worlds, seeds, responder, teacher, prefix_prizes, limit, check):
    """Act at the factual first opponent choice without running the A-turn tail."""
    seat, turn = (public['current'][k] for k in ('yourIndex', 'turn'))
    prizes = len(public['current']['players'][seat]['prize'])
    base = Rollout(engine)
    results = {name: [] for name in ('heuristic', 'trained', 'first_teacher')}
    for world, seed in zip(worlds, seeds, strict=True):
        check()
        try:
            root, round_id, wins = as_root(engine, public, token, world)
            for name, policy, first_action in (('heuristic', base, None), ('trained', responder, None),
                                                ('first_teacher', responder, teacher)):
                engine.reset_branch_rng(seed)
                state = root
                for i in range(limit + 1):
                    view = public_branch(state['observation'], round_id, wins)
                    pos = view['current']
                    if pos['result'] >= 0 or pos['turn'] > turn:
                        taken = prefix_prizes + prizes - len(pos['players'][seat]['prize'])
                        results[name].append(taken)
                        break
                    if i == limit or view['select'] is None:
                        results[name].append(None)
                        break
                    actor = policy if pos['yourIndex'] == seat else base
                    action = first_action if i == 0 and first_action is not None else actor.choose(view)
                    state = engine.step(state, action)
        finally:
            engine.end()
    return results


def branch_values(engine, public, token, worlds, seeds, candidates, responder, predictor, key, limits, check):
    """Score a fixed short leaf and extend it with fresh terminal RNG."""
    seat, root_turn = (public['current'][k] for k in ('yourIndex', 'turn'))
    heuristic = Rollout(engine)
    leaves, records = [[] for _ in candidates], [[] for _ in candidates]
    for w, (world, seed) in enumerate(zip(worlds, seeds, strict=True)):
        check()
        suffix_seed = random.Random(f'HS4-PRESSURE-SUFFIX:{key}:{w}').getrandbits(32)
        if suffix_seed == seed:
            raise ValueError('Leaf and continuation seed collided')
        try:
            root, rd, wins = as_root(engine, public, token, world)
            for c, action in enumerate(candidates):
                engine.reset_branch_rng(seed)
                state = engine.step(root, list(action))
                leaf = None
                for step in range(1, limits['terminal_steps'] + 1):
                    view = public_branch(state['observation'], rd, wins)
                    pos = view['current']
                    done = pos['result'] >= 0
                    if leaf is None and (pos['turn'] >= root_turn + 2 or done):
                        leaf = view
                        engine.reset_branch_rng(suffix_seed)
                    if (done or step == limits['terminal_steps'] or pos['turn'] >= root_turn + limits['terminal_turns']
                            or view['select'] is None or (leaf is None and step >= limits['short_steps'])):
                        break
                    if step % 64 == 0:
                        check()
                    state = engine.step(state, rollout_choice(heuristic, view, seat, root_turn, responder))
                if leaf is None:
                    leaves[c].append(None)
                else:
                    leaves[c].append(leaf)
                records[c].append({'short_terminal': leaf is not None and leaf['current']['result'] >= 0,
                                  'terminal': (.5 if pos['result'] == 2 else float(pos['result'] == seat)) if done else None})
        finally:
            engine.end()
    scored = iter(score_leaves(predictor, [[leaf for row in leaves for leaf in row if leaf is not None]], seat)[0])
    for c, group in enumerate(records):
        for i, value in enumerate(group):
            value['HS2_leaf'] = next(scored) if leaves[c][i] is not None else None
    return records


def run_source(archives, subject, repair, spec, engine, predictor, responder, limits, check):
    digest, replay = source_episode(archives, subject)
    aligned, _ = extract_aligned(replay, digest, native_archive=True)
    if digest != subject['source_SHA256'] or trajectory_sha(aligned) != subject['public_trajectory_SHA256']:
        raise ValueError('Development source differs from the authenticated prior trial')
    a_seat = subject['candidate_seat']
    history = [IndexedHandBelief(spec['opponent_deck_priors']) for _ in (0, 1)]
    indexed = {actor['step']: (actor, target) for actor, target in aligned}
    first_response = {}
    for actor, target in aligned:
        if actor['seat'] != a_seat and actor['observation']['current']['turn'] > 0:
            first_response.setdefault((actor['round'], actor['observation']['current']['turn']), actor['step'])
    target_steps = {root['step'] for root in subject['pressure_roots']}
    for root in subject['pressure_roots']:
        step = first_response.get((root['round'], root['turn'] + 1))
        if step is not None:
            target_steps.add(step)
    proposals = {}
    for actor, target in aligned:
        step, who, view = (actor[k] for k in ('step', 'seat', 'observation'))
        if step > max(target_steps):
            break
        history[who].update(view)
        if step not in target_steps:
            continue
        proposal = repair.proposal(history[who], view, actor['own_deck'])
        if proposal:
            true = proposal.condition(target['opponent_hand'])
            if true:
                proposals[step] = (proposal, true)
    rows = []
    frames = replay['steps'][0][0]['visualize']
    for root in subject['pressure_roots']:
        check()
        step = root['step']
        actor, target = indexed[step]
        view = actor['observation']
        if target['public_sha256'] != root['public_root_sha256'] or not any(card == JUDGE for card in legal_hand_resets(view).values()):
            raise ValueError('Pressure root differs from original frozen sample')
        token = replay['steps'][step][a_seat]['observation'].get('search_begin_input')
        action = actual_action(replay, step, a_seat)
        if action != root['candidates'][root['choices']['A']]:
            raise ValueError('Archived A action differs from original scoring')
        st, end = (target[k] for k in ('visual_index', 'terminal_visual_index'))
        initial = frames[st]['current']
        final = next(frames[i]['current'] for i in range(st+1, end+1)
                     if i == end or frames[i]['current']['turn'] >= root['turn'] + 2)
        prior_prizes = len(initial['players'][1-a_seat]['prize'])
        observed = prior_prizes - len(final['players'][1-a_seat]['prize'])
        report = {'step': step, 'weight': root['weight'], 'observed': observed, 'A_action': action,
                  'candidates': root['candidates']}
        if step not in proposals or not token:
            report['status'] = 'A_root_unavailable'
            rows.append(report)
            continue
        key = f'{digest}:{step}'
        proposal, truth = proposals[step]
        worlds, seeds = proposal.bank('pressure-full:' + key, 'score-current-hand', limits['worlds'], truth)
        try:
            forecast = {}
            for label, policy in (('heuristic', None), ('trained', responder)):
                grid, _ = terminal_bank(engine, view, token, worlds, seeds, [action], limits['short_steps'], 2,
                                        check, responder=policy)
                forecast[label] = [item['opp_prizes_collected'] for item in grid[0]]
            report['from_A_root'] = forecast
            report['value_branches'] = branch_values(engine, view, token, worlds, seeds, root['candidates'],
                                                     responder, predictor, key, limits, check)
            report['status'] = 'no_factual_opponent_entry'
            nxt = first_response.get((root['round'], root['turn'] + 1))
            if nxt is not None and nxt > step:
                nxt_actor, nxt_target = indexed[nxt]
                token2 = replay['steps'][nxt][1-a_seat]['observation'].get('search_begin_input')
                if nxt in proposals and token2:
                    nxt_view = nxt_actor['observation']
                    start_prizes = len(nxt_view['current']['players'][1-a_seat]['prize'])
                    real = actual_action(replay, nxt, 1-a_seat)
                    validate_action(nxt_view, real)
                    model_view = public_branch(nxt_view, nxt_actor['round'])
                    report['factual_first_action'] = real
                    report['model_first_action'] = responder.choose(model_view)
                    report['heuristic_first_action'] = Rollout(engine).choose(model_view)
                    report['factual_first_action_types'] = [nxt_view['select']['option'][i]['type'] for i in real]
                    report['model_first_action_types'] = [nxt_view['select']['option'][i]['type'] for i in report['model_first_action']]
                    prop, cond = proposals[nxt]
                    w2, s2 = prop.bank('pressure-anchor:' + key, 'score-current-hand', limits['worlds'], cond)
                    report['from_factual_entry'] = anchored_turn(engine, nxt_view, token2, w2, s2, responder, real,
                                                                  prior_prizes-start_prizes, limits['short_steps'], check)
                    report['status'] = 'complete'
                else:
                    report['status'] = 'factual_entry_world_unavailable'
        except IncompatiblePublicRoot as exc:
            report['status'] = 'native_public_root_incompatible'
            report['error'] = str(exc)
        rows.append(report)
    return {**{k: subject[k] for k in ('series_id', 'family', 'opponent_id', 'candidate_seat', 'cohort')},
            'source_SHA256': digest, 'roots': rows}


def load_models(contract, roster, library):
    meta = read_json(verify(contract['card_metadata']))
    spec = read_json(verify(roster['HS3_search_schedule']))['policies']['C']
    cfg = read_json(verify(contract['repair_protocol']))['repair']
    repair = PublicDeckPrior(meta['cards'], spec['opponent_deck_priors'], cfg['compatible_prior_completion_mass'], cfg['catalog_mass'])
    checkpoint = torch.load(verify(contract['response_model']), weights_only=True, map_location='cpu')
    model = ResponseModel()
    model.load_state_dict(checkpoint['model'], strict=True)
    learned = ResponsePolicy(model, {x['cardId']: x for x in meta['cards']}, {x['attackId']: x for x in meta['attacks']})
    predictor = load(verify(roster['HS2_predictor']))
    return repair, spec, paired_native_engine(verify(library).resolve()), predictor, learned


def run_probe(contract, roster, sources, output, progress, deadline):
    tools = load_models(contract, roster, roster['linux_native'])
    cohort = read_json(verify(contract['development_cohort']))['sources']
    journal = output / 'PRESSURE_PROBE.jsonl'
    counts = Counter()

    def check():
        if time.time() >= deadline:
            raise TimeoutError('Pressure diagnosis reached its finishing reserve')

    with ExitStack() as stack:
        archives = [stack.enter_context(ZipFile(path)) for path in sources]
        for i, subject in enumerate(cohort, 1):
            check()
            record = run_source(archives, subject, *tools, contract['probe'], check)
            append_series(journal, record)
            counts.update(root['status'] for root in record['roots'])
            progress({'stage': 'paired_pressure_diagnosis', 'sources_done': i, 'sources_target': len(cohort),
                      'roots_processed': sum(counts.values()), 'roots_anchored': counts['complete'], 'optimizer_steps': 0})
    return {'complete': True, 'source_BO3': len(cohort), 'roots': sum(counts.values()), 'root_status': dict(counts),
            'source_journal': ref(journal), 'optimizer_steps': 0, 'fresh_holdout_BO3_opened': 0}


def main():
    torch.set_num_threads(1)
    _, job, output, contract, roster, sources, deadline = worker_inputs('HS4_pressure_probe')

    def progress(row):
        atomic_json(job / 'progress.json', {'at': utcnow(), **row})

    finalize(job, output, run_probe(contract, roster, sources, output, progress, deadline))


if __name__ == '__main__':
    main()
