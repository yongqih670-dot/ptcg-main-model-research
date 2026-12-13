"""Run the frozen HS4 engineering check or independent source-BO3 diagnosis."""
import argparse
from collections import Counter
from contextlib import ExitStack
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import time
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ptcg_lab.hs1_replay_labels import extract_aligned
from ptcg_lab.hs2_examples import IndexedHandBelief
from ptcg_lab.hs2_predictor import load
from ptcg_lab.hs3_hand_reset import (JUDGE, UNFAIR_STAMP, IncompatiblePublicRoot, IncompleteGrid,
    legal_hand_resets, paired_native_engine, root_candidates, score_leaves, simulate_common_grid)
from ptcg_lab.hs4_hand_diagnostic import condition_on_current_hand, selected_action, terminal_bank, trajectory_sha, world_bank
from ptcg_lab.hs4_repaired_prior import PublicDeckPrior, regularize_posterior
from ptcg_lab.io import append_series, atomic_json, read_json, utcnow
from ptcg_lab.learned_hand import PublicHistory
from ptcg_lab.replay_data import actor_observation
from ptcg_lab.tr17_memory_agent import ZoneMemoryAgent
from scripts.hs4_register import PROTOCOL, ROSTER, priority, ref, verify


def source_episode(archives, subject):
    member = subject['replay']
    found = [archive for archive in archives if member in archive.NameToInfo]
    if len(found) != 1:
        raise ValueError(f'Source member must be present in exactly one authenticated archive: {member}')
    with found[0].open(member) as stream:
        encoded = stream.read(16 * 2**20 + 1)
    if len(encoded) > 16 * 2**20:
        raise ValueError('Compressed source BO3 exceeds the diagnostic read bound')
    source_sha = hashlib.sha256(encoded).hexdigest()
    with gzip.GzipFile(fileobj=io.BytesIO(encoded)) as stream:
        raw = stream.read(96 * 2**20 + 1)
    if len(raw) > 96 * 2**20:
        raise ValueError('Native replay exceeds the bounded one-series memory envelope')
    return source_sha, json.loads(raw)


def opportunity_rows(replay, seat):
    for step, row in enumerate(replay['steps'][:-1]):
        event = row[seat]
        if event.get('status') != 'ACTIVE':
            continue
        obs = event['observation']
        reset = legal_hand_resets(obs)
        if not reset or len(reset) == len(obs['select']['option']):
            yield step, obs, None
            continue
        current = obs['current']
        if current['yourIndex'] != seat:
            raise ValueError('Original A opportunity has inconsistent physical seat')
        own, other = (current['players'][i] for i in (seat, 1 - seat))
        cards = sorted(set(reset.values()))
        yield step, obs, {'step': step, 'round': current['round'], 'turn': current['turn'], 'cards': cards,
                          'high_pressure_judge': JUDGE in cards and len(own['prize']) > len(other['prize']) >= 1
                          and len(other['prize']) <= 2, 'has_search_token': bool(obs.get('search_begin_input'))}


def select_grid(engine, public, token, worlds, seeds, actions, baseline, weights, predictor, check, name, result):
    try:
        leaves, nsteps = simulate_common_grid(engine, public, token, worlds, actions, 128, seeds, check)
    except IncompleteGrid:
        for arm in weights:
            result['selector_status'][arm] = 'incomplete'
        return
    result['steps'][name] = nsteps
    values = score_leaves(predictor, leaves, public['current']['yourIndex'])
    for arm, probabilities in weights.items():
        choice = selected_action(actions, values, probabilities, baseline, .025, 3)
        result['choices'][arm] = choice['index']
        result['selector_status'][arm] = 'complete' if choice['ess'] >= 3 else 'low_ess'
        result['selection_scores'][arm] = choice


def score_root(engine, public, token, candidates, baseline, proposal, history, hand, root_key,
               predictor, protocol, check, engineering, repaired=False):
    policy = protocol['selection_and_evaluation']
    n = policy['worlds_per_bank']
    choices = {arm: candidates.index(baseline) for arm in ('A', 'rule', 'HS2', 'current_hand')}
    selector_status = {arm: 'no_public_prior' for arm in ('rule', 'HS2', 'current_hand')}
    result = {'choices': choices, 'selector_status': selector_status, 'selection_scores': {}, 'banks': {}, 'steps': {}}
    if not token or proposal is None:
        if not token:
            result['selector_status'] = dict.fromkeys(selector_status, 'missing_token')
        return result
    def bank(purpose, conditional=None):
        if repaired:
            return proposal.bank(root_key, purpose, n, conditional)
        return world_bank(proposal, root_key, purpose, n, conditional)

    public_select, seeds_select = bank('select-public')
    public_score, seeds_score = bank('score-public')
    if set(seeds_select) & set(seeds_score):
        raise ValueError('Selection and scoring branch RNG streams intersected')
    posterior = predictor.posterior(public, history, public_select)
    if repaired:
        posterior, result['HS2_weight_diagnostics'] = regularize_posterior(posterior, protocol['repair']['HS2_ess_floor'])
        result['completion_mixture_mass'] = proposal.repair_mass
    select_grid(engine, public, token, public_select, seeds_select, candidates, baseline,
                {'rule': [1.] * n, 'HS2': posterior}, predictor, check, 'select-public', result)
    banks = {'public': (public_score, seeds_score)}
    conditioned = proposal.condition(hand) if repaired else condition_on_current_hand(proposal, hand)
    result['oracle_supported'] = conditioned is not None
    if conditioned is not None:
        truth_select, truth_seeds = bank('select-current-hand', conditioned)
        truth_score, truth_score_seeds = bank('score-current-hand', conditioned)
        if not all(Counter(w[4]) == Counter(hand) for w in truth_select + truth_score):
            raise ValueError('An oracle world disagrees with the current hand multiset')
        select_grid(engine, public, token, truth_select, truth_seeds, candidates, baseline,
                    {'current_hand': [1.] * n}, predictor, check, 'select-current-hand', result)
        banks['current_hand'] = truth_score, truth_score_seeds
    else:
        result['selector_status']['current_hand'] = 'unsupported_hand'
    # Simulate each selected action once in each independent world. The fixture
    # also exercises the unselected candidates to verify root action coverage.
    evaluated = list(range(len(candidates))) if engineering else sorted(set(choices.values()))
    for name, (worlds, seeds) in banks.items():
        values, steps = terminal_bank(engine, public, token, worlds, seeds, [candidates[i] for i in evaluated],
            policy['max_actions_per_terminal_branch'], policy['max_turns_per_terminal_branch'], check, engineering)
        result['banks'][name] = {str(i): row for i, row in zip(evaluated, values, strict=True)}
        result['steps']['score-' + name] = steps
    result['selection_eval_rng_disjoint'] = True
    return result


def analyze_source(archives, subject, roster, search_spec, engine, predictor, protocol, check, engineering, shared_model,
                   repair=None, excluded_source_keys=(), root_scorer=score_root, factual_labels=False, root_seed=None,
                   pressure_only=False):
    started = time.monotonic()
    source_sha, replay = source_episode(archives, subject)
    seat = subject['candidate_seat']
    calls = list(opportunity_rows(replay, seat))
    opportunities = [opportunity for _, _, opportunity in calls if opportunity is not None
                     and (not pressure_only or opportunity['high_pressure_judge'])]
    summary = {**subject, 'source_SHA256': source_sha, 'A_calls': len(calls), 'opportunities': len(opportunities),
               'opportunities_with_token': sum(row['has_search_token'] for row in opportunities), 'roots': [], 'parity_calls': 0}
    aligned, audit = extract_aligned(replay, source_sha, native_archive=True)
    summary['public_trajectory_SHA256'] = trajectory_sha(aligned)
    summary['aligned_decisions'] = audit['aligned_decisions']
    if source_sha in excluded_source_keys or summary['public_trajectory_SHA256'] in excluded_source_keys:
        summary['duplicate_preexisting_source'] = True
        summary['wall_seconds'] = time.monotonic() - started
        return summary
    if not opportunities:
        summary['wall_seconds'] = time.monotonic() - started
        return summary
    seed_key = f'HS4:{root_seed or 2026112209}'
    sampled = sorted(opportunities, key=lambda row: priority(f'{seed_key}:{source_sha}:{row["step"]}'))[:4]
    shortlist = {row['step']: row for row in sampled}
    targets = {a['step']: target for a, target in aligned if a['seat'] == seat and a['step'] in shortlist}
    last = max(shortlist)
    baseline = ZoneMemoryAgent(roster['A'], seat, roster['policy_seed'] + subject['series_id'] * 2 + seat)
    if shared_model:
        baseline.model, baseline.features = shared_model
    history = PublicHistory()
    belief = IndexedHandBelief(search_spec['opponent_deck_priors'])
    try:
        for step, obs, opportunity in calls:
            if step > last:
                break
            check()
            public = actor_observation(obs)
            action, decision = baseline.choose_with_decision(public)
            if action != replay['steps'][step + 1][seat]['action']:
                raise ValueError(f'Archived A action parity failed at source slot {subject["series_id"]}, step {step}')
            if baseline.model is not None and not shared_model:
                shared_model[:] = [baseline.model, baseline.features]
            summary['parity_calls'] += 1
            if public['select'] is None:
                continue
            belief.update(public)
            history.update(public)
            if step not in shortlist:
                continue
            target = targets[step]
            if decision is None:
                raise ValueError('A did not expose a decision at an eligible root')
            if any(public['current']['players'][1-seat].get('hand') or ()):
                raise ValueError('Actor visibility check found opponent hidden cards')
            candidates = root_candidates(public, action, decision['steps'][0]['old_full_logp'])
            proposal = repair.proposal(belief, public, baseline.deck) if repair else belief.proposal(public, baseline.deck)
            root = {**opportunity, 'public_root_sha256': target['public_sha256'], 'candidates': candidates,
                    'weight': len(opportunities) / len(shortlist)}
            try:
                result = root_scorer(engine, public, obs.get('search_begin_input'), candidates, tuple(action), proposal,
                    history.events, target['opponent_hand'], f'{target["public_sha256"]}:{source_sha}:{step}',
                    predictor, protocol, check, engineering, repaired=repair is not None)
            except IncompatiblePublicRoot:
                original = candidates.index(tuple(action))
                arms = protocol.get('selector_arms', ('rule', 'HS2', 'current_hand'))
                result = {'choices': dict.fromkeys(('A', *arms), original), 'banks': {},
                          'selector_status': dict.fromkeys(arms, 'native_root_incompatible')}
            if factual_labels:
                frames = replay['steps'][0][0]['visualize']
                begin, end = target['visual_index'], target['terminal_visual_index']
                first = frames[begin]['current']
                response_end = next(frames[i]['current'] for i in range(begin + 1, end + 1)
                                    if i == end or frames[i]['current']['turn'] >= first['turn'] + 2)
                result['factual_opponent_prizes'] = len(first['players'][1-seat]['prize']) - len(response_end['players'][1-seat]['prize'])
            summary['roots'].append({**root, **result})
    finally:
        baseline.close()
    if len(summary['roots']) != len(shortlist):
        raise ValueError('Did not analyze every root selected by the preregistered sampling rule')
    summary['wall_seconds'] = time.monotonic() - started
    return summary


def run(mode, output, deadline, archive_paths=None, on_progress=None, repair_protocol=None, excluded_source_keys=()):
    import torch
    torch.set_num_threads(1)
    roster, protocol = read_json(ROSTER), read_json(PROTOCOL)
    verify(roster['protocol'])
    spec = read_json(verify(roster['HS3_search_schedule']))['policies']['C']
    repair = None
    if repair_protocol:
        protocol_path = verify(repair_protocol)
        contract = read_json(protocol_path)
        metadata = read_json(verify(contract['card_metadata']))['cards']
        protocol['repair'] = contract['repair']
        repair = PublicDeckPrior(metadata, spec['opponent_deck_priors'],
                                 protocol['repair']['compatible_prior_completion_mass'], protocol['repair']['catalog_mass'])
    library = verify(roster['windows_native'] if os.name == 'nt' else roster['linux_native'])
    predictor = load(verify(roster['HS2_predictor']))
    engine = paired_native_engine(library.resolve())
    output.mkdir(parents=True, exist_ok=True)
    group = 'engineering' if mode == 'engineering' else 'component_holdout' if repair else 'diagnostic'
    journal = output / 'BO3_DIAGNOSTIC.jsonl'
    previous = [json.loads(line) for line in journal.read_bytes().splitlines()] if journal.exists() else []
    seen = {r['series_id']: r['source_SHA256'] for r in previous}
    if len(seen) != len(previous):
        raise ValueError('Duplicate source slot in diagnostic journal')

    def check():
        if time.time() >= deadline:
            raise TimeoutError('HS4 CPU ticket reached its finishing reserve')

    shared_model = []
    progress = read_json(output / 'progress.json') if previous else {}
    with ExitStack() as stack:
        if archive_paths is None:
            archive_paths = [verify({'path': item['path'], 'sha256': item['sha256']}) for item in roster['source_archives']]
        for item, path in zip(roster['source_archives'], archive_paths, strict=True):
            if path.stat().st_size != item['bytes']:
                raise ValueError('Source archive size differs from transfer receipt')
        archives = [stack.enter_context(ZipFile(path)) for path in archive_paths]
        for subject in roster['groups'][group]:
            check()
            if subject['series_id'] in seen:
                continue
            source = analyze_source(archives, subject, roster, spec, engine, predictor, protocol, check,
                                    mode == 'engineering', shared_model, repair, excluded_source_keys)
            append_series(journal, source)
            previous.append(source)
            progress = {'at': utcnow(), 'mode': mode, 'series_done': len(previous), 'series_target': len(roster['groups'][group]),
                'opportunities': sum(r['opportunities'] for r in previous), 'sampled_roots': sum(len(r['roots']) for r in previous),
                'paired_roots': sum(bool(root['banks']) for r in previous for root in r['roots']),
                'last_source': {k: source[k] for k in ('series_id', 'opportunities', 'wall_seconds')}}
            atomic_json(output / 'progress.json', progress)
            if on_progress is not None:
                on_progress(progress)
    roots = [root for group in previous for root in group['roots']]
    counts = Counter((arm, value) for root in roots for arm, value in root['selector_status'].items())
    report = {**progress, 'parity_calls': sum(row['parity_calls'] for row in previous),
              'aligned_decisions': sum(row['aligned_decisions'] for row in previous),
              'root_status_counts': {f'{arm}:{status}': n for (arm, status), n in counts.items()},
              'truth_bank_roots': sum('current_hand' in root['banks'] for root in roots),
              'terminal_scoring_worlds': dict(Counter(name for root in roots for name, bank in root['banks'].items()
                  for branch in bank.values() for world in branch if world['terminal_score'] is not None)),
              'native': ref(library), 'journal': ref(journal), 'protocol': ref(PROTOCOL),
              'archive_members_consistent': True, 'independent_fixture_scientific_BO3': 0 if mode == 'engineering' else None}
    if repair:
        report['repair_protocol'] = repair_protocol
        weights = [root['HS2_weight_diagnostics'] for root in roots if 'HS2_weight_diagnostics' in root]
        report['ESS'] = {'roots': len(weights), 'raw_under_3': sum(w['raw_ess'] < 3 for w in weights),
                         'repaired_under_3': sum(w['final_ess'] < 3 for w in weights),
                         'min_final': min((w['final_ess'] for w in weights), default=None),
                         'public_completion_only_roots': sum(root.get('completion_mixture_mass') == 1. for root in roots)}
        report['joint_selector_fixture_coverage'] = sum(
            all(status == 'complete' for status in root['selector_status'].values()) for root in roots) / len(roots)
    if mode == 'engineering' and (not report['parity_calls'] or not report['truth_bank_roots']
                                  or not report['terminal_scoring_worlds'].get('current_hand')):
        raise ValueError('The fixture did not exercise matched current-hand terminal scoring')
    atomic_json(output / 'summary.json', report)
    print(json.dumps(report), flush=True)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode', choices=('engineering', 'diagnostic'), required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--deadline', type=float, required=True)
    parser.add_argument('--repair-protocol', type=Path)
    args = parser.parse_args()
    run(args.mode, args.output.resolve(), args.deadline,
        repair_protocol=ref(args.repair_protocol.resolve()) if args.repair_protocol else None)
