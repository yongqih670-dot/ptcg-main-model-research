"""Absolute-seat native BO3 comparison of three hash-bound DM3 arms."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import gzip
import hashlib
import json
import os
from pathlib import Path
import random
import tarfile
import time

import numpy as np
from dm3_common import (AUTONOMY, D1, DM1, DM2, DM2_RELEASE, HOLDOUT, KEY, PANEL_A, PARENT_BUNDLE,
                        PARENT_MODEL, ROOT, STAGE, deck, deck_hash, load, ref, save, utcnow, verify)
from dm2_evaluate import actor_for, counts, interval, load_energy, resample

ARMS = ('DM2_INCUMBENT', 'DM3_D1', 'DM3_D1_ENERGY_V2')
INCUMBENT = ARMS[0]
PLAN = STAGE / 'FROZEN_EVALUATION_SCHEDULE.json'
RULES = {INCUMBENT: DM2 / 'ENERGY_RULE_FROM_LIVE_ENTRY.py', ARMS[2]: STAGE / 'energy_rule_v2.py'}


def opponent_id(prefix, evaluation_panel):
    if prefix == D1[:12]:
        return 'dm2-D1-selfplay-anchor'
    if prefix == HOLDOUT[-1]:
        return 'dm2-B-grass-prime-catcher'
    return ('dm3-B-' if evaluation_panel == 'B' else 'dm3-v2-') + prefix


def schedule(panel, exact_prefixes, arms, repetitions, offset):
    tasks = []
    for number, prefix in enumerate(exact_prefixes):
        name = INCUMBENT if panel == 'C' else opponent_id(prefix, panel)
        for seat in (0, 1):
            for repeat in range(repetitions):
                for arm in arms:
                    index = offset + len(tasks) * 2 + seat
                    tasks.append(dict(id=index, panel=panel, opponent=name, opponent_prefix=prefix, arm=arm, seat=seat,
                                      replicate=repeat, policy_seed=202612103000 + offset + number*1200 + seat*500 + repeat*2))
    random.Random(2026121005 + offset).shuffle(tasks)
    return tasks


def freeze():
    if PLAN.exists():
        return load(PLAN)
    meta_path = DM1 / 'TOP100_META_AND_DECKS.json'
    stats = load(meta_path)['rank_bands']['Top-30']
    archetypes = {r['archetype']: r for r in stats['distribution']}
    dragon = {r['variant']: r['appearances'] for r in archetypes['多龙巴鲁托 ex']['variants']}
    counts_A = {D1[:12]: dragon['多龙巴鲁托 ex'] / 2, '43e36f74babd': dragon['多龙巴鲁托 ex'] / 2,
                '6237e143a5c3': dragon['火焰鸡 ex 混合']}
    roster_file = STAGE / 'FROZEN_EXACT_DECK_ROSTER.json'
    roster = load(roster_file)['decks_by_prefix']
    for prefix in PANEL_A:
        if prefix not in counts_A:
            counts_A[prefix] = archetypes[roster[prefix]['archetype']]['appearances']
    plan = {
        'at': utcnow(), 'A': schedule('A', PANEL_A, ARMS, 40, 13000000),
        'B': schedule('B', HOLDOUT, ARMS, 40, 14000000),
        'strength': schedule('strength', ('5f11d3b72fed',), (INCUMBENT,), 20, 15000000),
        'C_placeholder_arm': schedule('C', (D1[:12],), ('SELECTED',), 200, 16000000),
        'A_counts': counts_A, 'A_total_Top30_appearances': stats['sample']['appearances'],
        'Top30_statistics': ref(meta_path), 'exact_deck_roster': ref(roster_file), 'native_seed_exposed': False,
        'holdout_zero_overlap': ref(STAGE / 'DOUBLE_HOLDOUT_BEFORE_TRAINING.json'),
        'incumbent_archive': ref(DM2_RELEASE / 'submission.tar.gz'),
        'incumbent_exact_parity': ref(DM2_RELEASE / 'PACKAGE_PARITY.json'),
        'bootstrap_repeats': 20000, 'bootstrap_unit': 'whole BO3 within arm, opponent, physical seat',
        'selection_rule': 'Energy V2 iff literal A+B equal-weight score advantage is at least 0.003',
        'package_replay_rule': '30 chosen-arm BO3 covering both physical seats for each of 14 A/B opponent cells and C',
    }
    if tuple(len(plan[k]) for k in ('A', 'B', 'strength', 'C_placeholder_arm')) != (1920, 1440, 40, 400):
        raise ValueError('DM3 predeclared sample sizes differ')
    save(PLAN, plan)
    return plan


def incumbent(plan):
    with tarfile.open(verify(plan['incumbent_archive']), 'r:gz') as tar:
        if (hashlib.sha256(tar.extractfile('bundle/model.pt').read()).hexdigest() != PARENT_MODEL
                or tar.extractfile('deck.csv').read() != (PARENT_BUNDLE / 'deck.csv').read_bytes()
                or tar.extractfile('energy_rule.py').read() != RULES[INCUMBENT].read_bytes()):
            raise ValueError('Incumbent archive no longer binds exact model, D1 or official energy rule')
    return {'actor': {**load(PARENT_BUNDLE / 'spec.json'), 'id': INCUMBENT}, 'deck_sha256': D1, 'energy': True}


def init_worker(folder, specs, opponents):
    import torch
    from ptcg_lab.evaluate import load_official
    torch.set_num_threads(1)
    global WORK
    WORK = (Path(folder), specs, opponents, load_official(folder, suffix=f'-{os.getpid()}'),
            {key: load_energy(path) for key, path in RULES.items()}, {})


def evaluate(task):
    from ptcg_lab.direct_hand_agent import DirectHandOpponent
    from ptcg_lab.evaluate import play_series

    folder, specs, opponents, engine, rules, cache = WORK
    identifier, seat = task['id'], task['seat']
    accepted = folder / 'accepted' / f'{identifier}.json'
    result = folder / 'results' / f'{identifier}.json'
    replay = folder / f'episode-{identifier}.json.gz'
    if accepted.exists():
        row = load(accepted)
        if row['task'] != task:
            raise ValueError('A frozen resumed slot changed')
        verify(row['series'])
        verify(row['replay'])
        return row
    if time.time() + 120 >= float(os.environ['DM3_CPU_DEADLINE']):
        raise TimeoutError('No remaining hard wall for another official BO3')
    start = folder / 'started' / f'{identifier}.json'
    if start.exists() and not result.exists():
        raise ValueError('Formerly started slot requires original failure reconciliation')
    if not start.exists():
        save(start, dict(task=task, at=utcnow(), pid=os.getpid()))
    candidate = specs[task['arm']]
    direct = task['panel'] == 'C'
    opposing = specs[INCUMBENT]['actor'] if direct else opponents[task['opponent_prefix']]
    if not result.exists():
        actor = actor_for(candidate, seat, task['policy_seed'] + seat, cache, rules.get(task['arm']))
        if direct or opposing.get('kind') == 'zone_memory_rl':
            other_spec = specs[INCUMBENT] if direct else {
                'actor': opposing, 'deck_sha256': opposing['exact_deck_sha256'], 'energy': False,
            }
            other = actor_for(other_spec, 1-seat, task['policy_seed'] + 1-seat, cache, rules.get(INCUMBENT) if direct else None)
        else:
            other = None
        cfg = dict(candidate=candidate['actor'], reference=opposing, policy_seed=task['policy_seed'] - 2*identifier,
                   cell_id=task['opponent'], PF1_stream_replay=True, save_all_replays=True)
        output = play_series(engine, cfg, identifier, folder, candidate_factory=lambda *_: actor,
                             reference_factory=(lambda *_: other) if other is not None else DirectHandOpponent)
        for item in (actor, other):
            if item is not None and item.model is not None:
                cache.setdefault(item.spec['model_sha256'], (item.model, item.features))
    else:
        output = load(result)
    actor, other = output['identities'][seat], output['identities'][1-seat]
    if (output['candidate_seat'] != seat or output['cell_id'] != task['opponent']
            or output['statuses'] != ['DONE', 'DONE'] or output['error'] or output['policy_invalid_count']
            or output['internal_random_fallback_count'] or len(output['games']) not in (2, 3)
            or output['result'] not in ('win', 'loss', 'draw') or other['id'] != opposing['id']
            or actor['id'] != task['arm'] or actor['model_sha256'] != candidate['actor']['model_sha256']
            or actor['exact_deck_sha256'] != D1 or actor['energy_rule'] is not candidate['energy']
            or (opposing.get('model_sha256') and other['model_sha256'] != opposing['model_sha256'])
            or (other.get('exact_deck_sha256') and other['exact_deck_sha256'] != opposing['exact_deck_sha256'])):
        raise ValueError(f'Official protocol or immutable arm binding failed for {identifier}')
    receipt = dict(task=task, outcome=output['result'], replay=ref(replay), series=ref(result),
                   framework_round_seconds=max(output['framework_round_seconds_max_observed'].values(), default=0))
    save(accepted, receipt)
    return receipt


def run_grid(tasks, specs, opponents, folder, workers):
    target = folder / 'RESULT_INDEX.json'
    if target.exists():
        rows = load(target)
        if [r['task'] for r in rows] != tasks:
            raise ValueError('Existing native result index differs from the frozen schedule')
        for row in rows:
            verify(row['series'])
            verify(row['replay'])
        return rows
    folder.mkdir(parents=True, exist_ok=True)
    start = time.monotonic()
    rows = []
    with ProcessPoolExecutor(max_workers=workers, initializer=init_worker, initargs=(str(folder), specs, opponents)) as pool:
        for row in pool.map(evaluate, tasks):
            rows.append(row)
            if len(rows) % 32 == 0 or len(rows) == len(tasks):
                progress = dict(completed=len(rows), scheduled=len(tasks), seconds=time.monotonic() - start)
                save(folder / 'PROGRESS.json', progress)
                print(progress, flush=True)
    save(target, rows)
    return rows


def measure_strength(entries, seed):
    outcomes = defaultdict(list)
    for e in entries:
        seat = e['task']['seat']
        series = load(verify(e['series']))
        with gzip.open(verify(e['replay']), 'rt', encoding='utf-8') as stream:
            replay = json.load(stream)
        observations = replay['steps'][0][0]['visualize']
        attack = 0
        games = []
        for view in observations:
            attack += sum(log['type'] == 'Attack' and log['playerIndex'] == 1-seat for log in view['logs'])
            if any(log['type'] == 'Result' for log in view['logs']):
                games.append(attack)
                attack = 0
        if len(games) != len(series['games']):
            raise ValueError('Native Result events disagree with official small-game count')
        values = [(a, 6 - g['remaining_prizes'][1-seat]) for a, g in zip(games, series['games'], strict=True)]
        outcomes[seat].append(values)

    def summary(segments):
        values = list(pair for group in segments for pair in group)
        return dict(BO3=len(segments), small_games=len(values), mean_attacks=float(np.mean([x[0] for x in values])),
                    mean_prizes=float(np.mean([x[1] for x in values])))

    rng = np.random.default_rng(seed)
    simulated = np.zeros((20000, 2))
    for seat in (0, 1):
        source = np.array([(sum(p[1] for p in group), len(group)) for group in outcomes[seat]])
        indices = rng.integers(len(source), size=(20000, len(source)))
        simulated += source[indices].sum(axis=1)
    return ({**summary(outcomes[0] + outcomes[1]), 'physical_seat_incumbent': {
        str(seat): summary(outcomes[seat]) for seat in (0, 1)}}, simulated[:, 0] / simulated[:, 1])


def strength_summary(rows):
    historical_file = DM2 / 'formal/A/RESULT_INDEX.json'
    baseline = [x for x in load(historical_file) if x['task']['arm'] == 'DM2_D1_ENERGY'
                and x['task']['opponent'] == 'shared-5f11d3b72fed']
    before, sim_before = measure_strength(baseline, 2026121011)
    after, sim_after = measure_strength(rows, 2026121012)
    if (before['BO3'], after['BO3']) != (80, 40):
        raise ValueError('Original historical or new independent series count differs')
    measured = after['mean_prizes']
    return {'at': utcnow(), 'historical': before, 'new': after, 'historical_expected_from_user': .49,
            'prize_gain_per_small_game': measured - before['mean_prizes'], 'passes_strength_gate': measured >= 2.0,
            'clustered_prize_gain_CI95': interval(sim_after - sim_before),
            'official_source_result_index': ref(historical_file),
            'method': 'Terminal engine prize state and official Attack log events, opponent physical seat',
            'zero_illegal_actions_errors_random_fallbacks': True}


def summarize(panel, rows, plan):
    rng = np.random.default_rng(2026121006 + ord(panel))
    scopes = defaultdict(list)
    for row in rows:
        task = row['task']
        scopes[task['arm'], task['opponent_prefix'], task['seat']].append(row)
    prefixes = PANEL_A if panel == 'A' else HOLDOUT if panel == 'B' else (D1[:12],)
    arms = ARMS if panel in ('A', 'B') else (rows[0]['task']['arm'],)
    summary, draws = {}, {}
    for arm in arms:
        per, simulated = {}, {}
        for prefix in prefixes:
            groups = [scopes[arm, prefix, seat] for seat in (0, 1)]
            byseat = [counts(g) for g in groups]
            expected = 200 if panel == 'C' else 40
            if [item['BO3'] for item in byseat] != [expected, expected]:
                raise ValueError('One formal DM3 arm/opponent/seat count differs')
            empirical = counts(groups[0] + groups[1])
            simulated[prefix] = np.mean([resample(g, rng) for g in byseat], axis=0)
            win_simulations = [resample(g, rng, strict=True) for g in byseat]
            per[prefix] = {'all_seats': {**empirical, 'score_CI95': interval(simulated[prefix]),
                                         'strict_win_rate_CI95': interval(np.mean(win_simulations, axis=0))},
                           'by_physical_seat': {str(seat): {**value, 'strict_win_rate_CI95': interval(win_simulations[seat])}
                                                for seat, value in enumerate(byseat)}}
        draws[arm] = {'equal': np.mean(list(simulated.values()), axis=0)}
        summary[arm] = dict(opponents=per, equal_weight_score=float(np.mean([x['all_seats']['score'] for x in per.values()])),
                            equal_weight_score_CI95=interval(draws[arm]['equal']))
        if panel == 'A':
            weights = plan['A_counts']
            total = sum(weights.values())
            draws[arm]['weighted'] = sum(weights[k]*simulated[k] for k in prefixes) / total
            summary[arm].update(weighted_score=sum(weights[k]*per[k]['all_seats']['score'] for k in prefixes)/total,
                                weighted_score_CI95=interval(draws[arm]['weighted']))
    if panel in ('A', 'B'):
        for arm in ARMS[1:]:
            for tag, member in [('equal', 'equal_weight_score')] + ([('weighted', 'weighted_score')] if panel == 'A' else []):
                summary[arm][tag + '_delta_vs_incumbent'] = summary[arm][member] - summary[INCUMBENT][member]
                summary[arm][tag + '_delta_CI95'] = interval(draws[arm][tag] - draws[INCUMBENT][tag])
    return {'at': utcnow(), 'panel': panel, 'BO3': len(rows), 'summaries': summary, 'bootstrap': 20000,
            'plan': ref(PLAN), 'zero_protocol_failures': True}


def main(case, workers):
    plan = freeze()
    if case == 'freeze':
        return
    phase = load(AUTONOMY / 'state.json')['forward_phases'][KEY]
    opponents = load(verify(phase['opponent_policy_bindings']))['opponents_by_exact_prefix']
    required = {'strength': ('5f11d3b72fed',), 'A': PANEL_A, 'B': HOLDOUT, 'C': ()}[case]
    roster = load(verify(plan['exact_deck_roster']))['decks_by_prefix']
    for prefix in required:
        opponent = opponents[prefix]
        path = ROOT / opponent['path']
        exact = roster[prefix]['exact_deck_sha256']
        if deck_hash(deck(path / 'deck.csv')) != exact or opponent['exact_deck_sha256'] != exact:
            raise ValueError(f'Panel {case} exact opponent deck differs')
        for name, sha in opponent['files'].items():
            verify({'path': (path / name).relative_to(ROOT).as_posix(), 'sha256': sha})
    specs = {INCUMBENT: incumbent(plan)}
    if case != 'strength':
        endpoint = load(verify(phase['arms']['D']['exported_endpoint']['spec']))
        for name in ARMS[1:]:
            specs[name] = dict(actor={**endpoint, 'id': name}, deck_sha256=D1, energy=name in RULES)
    tasks = plan.get(case)
    if case == 'C':
        existing = [load(STAGE / f'PANEL_{panel}.json')['summaries'] for panel in ('A', 'B')]
        scores = {arm: sum(panel[arm]['equal_weight_score'] for panel in existing) for arm in ARMS[1:]}
        gap = scores[ARMS[2]] - scores[ARMS[1]]
        selected = ARMS[2] if gap >= .003 - 1e-12 else ARMS[1]
        save(STAGE / 'PANEL_C_SELECTION.json', {'at': utcnow(), 'sums': scores, 'energy_advantage': gap, 'selected': selected})
        tasks = [{**item, 'arm': selected} for item in plan['C_placeholder_arm']]
    folder = STAGE / 'formal' / case
    rows = run_grid(tasks, specs, opponents, folder, workers)
    output = STAGE / ('OPPONENT_BC_STRENGTH_AUDIT.json' if case == 'strength' else f'PANEL_{case}.json')
    summary = strength_summary(rows) if case == 'strength' else summarize(case, rows, plan)
    save(output, {**summary, 'result_index': ref(folder / 'RESULT_INDEX.json')})
    print(ref(output), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('case', choices=('freeze', 'strength', 'A', 'B', 'C'))
    parser.add_argument('workers', type=int, default=8, nargs='?')
    args = parser.parse_args()
    main(args.case, args.workers)
