"""Summarize the frozen HS3 comparison from complete BO3 and their replay archives."""
from collections import Counter, defaultdict
import gzip
import json
import time

import numpy as np

from ptcg_lab import evaluate
from ptcg_lab.hs3_hand_reset import HAND_RESET_CARDS, legal_hand_resets
from ptcg_lab.io import atomic_json, read_json, read_series, utcnow
from ptcg_lab.public_cg.api import AreaType
from scripts.hs3_eval_followthrough import ARMS, AUTONOMY, BASE, LOCK, TARGET, accepted_prefix, get_authority, ref, save


SEEDS = {'C_minus_A': 2026112101, 'C_minus_B': 2026112102, 'B_minus_A': 2026112103}
POINT_SCORES = {'win': 1., 'draw': .5, 'loss': 0.}


def freeze_analysis():
    design = BASE/'FRESH_BO3_COMPARISON_DESIGN.json'
    settings = {'design': ref(design), 'bootstrap_seeds': SEEDS,
                'score': 'BO3 win 1, draw 0.5, loss 0, same as the frozen historical D reference',
                'secondary_unit': 'one legal turn per card per round within a complete BO3',
                'calibration_target': 'real round result after chosen action, descriptive only'}
    path = BASE/'BO3_ANALYSIS_FROZEN.json'
    if not path.exists():
        atomic_json(path, settings)
    assert read_json(path) == settings
    return ref(path)


def strength(rows, design, arms=ARMS, seeds=SEEDS):
    weights = design['weights']
    assert weights and abs(sum(weights.values()) - 1) < 1e-10
    tasks = {t['series_id']: (t['opponent_id'], t['candidate_seat']) for t in design['fresh_tasks']}
    counts = Counter(tasks.values())
    assert set(counts) == {(o, seat) for o in weights for seat in (0, 1)}
    assert all(counts[o, 0] == counts[o, 1] for o in weights)
    strata = {}
    for arm in arms:
        cells = defaultdict(list)
        assert len(rows[arm]) == len(tasks) == TARGET
        for sid, row in enumerate(rows[arm]):
            assert row['series_id'] == sid and (row['opponent_id'], row['candidate_seat']) == tasks[sid]
            cells[row['opponent_id'], row['candidate_seat']].append(POINT_SCORES[row['result']])
        assert set(cells) == {(o, seat) for o in weights for seat in (0, 1)}
        assert all(len(values) == counts[key] for key, values in cells.items())
        strata[arm] = {key: np.asarray(values) for key, values in cells.items()}
    scores = {a: float(sum(.5 * weights[o] * strata[a][o, i].mean() for o in weights for i in (0, 1)))
              for a in arms}
    trials = design['bootstrap_replicates']
    comparisons = {}
    for name, seed in seeds.items():
        left, right = name.split('_minus_')
        rng = np.random.default_rng(seed)
        samples = np.zeros(trials)
        for opponent, weight in weights.items():
            for seat in (0, 1):
                a, b = (strata[arm][opponent, seat] for arm in (left, right))
                for start in range(0, trials, 500):
                    batch = samples[start:start+500]
                    batch += .5 * weight * (a[rng.integers(len(a), size=(len(batch), len(a)))].mean(1)
                                            - b[rng.integers(len(b), size=(len(batch), len(b)))].mean(1))
        point = scores[left] - scores[right]
        interval = np.quantile(samples, [.025, .975]).tolist()
        comparisons[name] = {'gain': point, 'CI95': interval, 'seed': seed, 'bootstrap_replicates': trials,
                             'passes_gate': point >= design['both_require_gain_ge']
                             and interval[0] > design['both_CI95_lower_greater_than']}
    return scores, comparisons


def observed_turns(visualize, seat):
    """Read official turn events, including prize/KO resolution before the next turn starts."""
    turns = {}
    hp = {}
    round_id = 1
    turn = 0
    for frame in visualize:
        current = frame['current']
        for event in frame.get('logs', []):
            kind = event['type']
            if kind == 'TurnStart':
                turn += 1
                assert turn == current['turn']
                turns[round_id, turn] = {'seat': event['playerIndex'], 'prizes_taken': 0,
                                         'confirmed_KO': set(), 'unclassified_departure': set()}
            if not turn:
                continue
            record = turns[round_id, turn]
            serial = event.get('serial')
            if kind == 'HpChange' and serial in hp:
                hp[serial] += event['value']
            elif kind == 'MoveCard' and record['seat'] == 1-seat:
                source, destination = event['fromArea'], event['toArea']
                if event['playerIndex'] == 1-seat and source == AreaType.PRIZE and destination == AreaType.HAND:
                    record['prizes_taken'] += 1
                if event['playerIndex'] == seat and source in (AreaType.ACTIVE, AreaType.BENCH) and destination == AreaType.DISCARD:
                    category = 'confirmed_KO' if hp.get(serial, 1) <= 0 else 'unclassified_departure'
                    record[category].add(serial)
        hp = {p['serial']: p['hp'] for player in current['players'] for p in player['active'] + player['bench'] if p}
        if current['result'] >= 0:
            hp.clear()
            round_id += 1
            turn = 0
    return turns


def replay_counts(row, path, cards, grid, calibration):
    with gzip.open(path, 'rt', encoding='utf-8') as stream:
        episode = json.load(stream)
    assert episode['statuses'] == row['statuses'] and episode['rewards'] == row['rewards']
    seat = row['candidate_seat']
    search = {}
    scores_by_round = {r['round']: .5 if r['winner'] == 2 else float(r['winner'] == seat) for r in row['games']}
    for diagnostic in row['policy_diagnostics'][seat]:
        grid.update(diagnostic.get('HS3', {}))
        for root in diagnostic.get('root_trace', []):
            key = root['round'], root['turn'], root['turn_action_count']
            assert key not in search
            search[key] = root
            for model in ('leaf','head'):
                probability = root.get(f'chosen_{model}_score')
                if probability is not None and root['round'] in scores_by_round:
                    calibration[model].append((probability, scores_by_round[root['round']]))
    legal_turns = defaultdict(set)
    played = defaultdict(set)
    changed = defaultdict(set)
    steps = episode['steps']
    for before, after in zip(steps, steps[1:]):
        source, following = before[seat], after[seat]
        if source['status'] != 'ACTIVE':
            continue
        obs = source['observation']
        legal = legal_hand_resets(obs)
        if not legal:
            continue
        current = obs['current']
        turn_key = current['round'], current['turn']
        root = search.pop((*turn_key, current['turnActionCount']), None)
        action = following['action']
        if root:
            assert action == root['chosen']
        for card in set(legal.values()):
            legal_turns[card].add(turn_key)
            if root and root['chosen'] != root['original_D']:
                changed[card].add(turn_key)
        if len(action) == 1 and action[0] in legal:
            played[legal[action[0]]].add(turn_key)
    assert not search, 'A native grid has no corresponding actual decision in the replay'
    turns = observed_turns(steps[0][0]['visualize'], seat)
    for card, eligible in legal_turns.items():
        counts = cards[card]
        counts['legal_turns'] += len(eligible)
        counts['played_turns'] += len(played[card])
        counts['turns_with_D_disagreement'] += len(changed[card])
        for round_id, turn in eligible:
            label = 'played' if (round_id, turn) in played[card] else 'declined'
            following = turns.get((round_id, turn+1))
            if following is None:
                counts[label+'_next_turn_absent'] += 1
                continue
            assert following['seat'] == 1-seat
            counts[label+'_observed_next_turn'] += 1
            counts[label+'_prizes_taken'] += following['prizes_taken']
            counts[label+'_turns_with_confirmed_KO'] += bool(following['confirmed_KO'])
            counts[label+'_turns_with_unclassified_board_departure'] += bool(following['unclassified_departure'])


def secondary(rows, folder):
    cards = {card: Counter() for card in sorted(HAND_RESET_CARDS)}
    grid = Counter()
    calibration = defaultdict(list)
    for row in rows:
        replay_counts(row, folder/f"episode-{row['series_id']:05d}.json.gz", cards, grid, calibration)
    return {'cards': cards, 'grid_diagnostics': grid,
            'card_unit': 'one observed eligible turn per card, conditional counts are descriptive',
            'KO_observation': 'confirmed when public HP reaches zero and the Pokémon moves from the board to discard',
            'calibration': {model: {'count': len(values),
                                    'mean_prediction': float(np.mean([p for p, _ in values])),
                                    'mean_actual_round_score': float(np.mean([y for _, y in values])),
                                    'mean_squared_error': float(np.mean([(p-y)**2 for p, y in values]))}
                            for model, values in calibration.items()}}


def report():
    began = time.monotonic()
    state = read_json(AUTONOMY/'state.json')
    phase = get_authority(state)
    assert not state['active_run_id'] and not LOCK.exists()
    analysis = freeze_analysis()
    design = read_json(BASE/'FRESH_BO3_COMPARISON_DESIGN.json')
    records = {a: accepted_prefix(phase, a) for a in ARMS}
    assert all(count == TARGET for _, count, _ in records.values())
    endpoints = {a: ref(records[a][0]/'metrics.json') for a in ARMS}
    path = BASE/'HS3_COMPARISON_RESULTS.json'
    if path.exists():
        result = read_json(path)
        assert result['analysis'] == analysis and result['frozen_endpoints'] == endpoints
        conclude(state, path, result)
        return
    rows = {a: sorted(read_series(record[2]/'series.jsonl'), key=lambda r: r['series_id']) for a, record in records.items()}
    scores, comparisons = strength(rows, design)
    passed = all(comparisons[name]['passes_gate'] for name in design['primary'])
    classification = ('improved_on_known_panel' if passed else 'regressed' if comparisons['C_minus_A']['CI95'][1] < 0
                      else 'inconclusive')
    summaries = {a: {**evaluate.summarize(series), 'scope': 'official Linux BO3 on a fixed known opponent panel'}
                 for a, series in rows.items()}
    details = {a: secondary(rows[a], records[a][2]) for a in ARMS}
    cpu_seconds = time.monotonic() - began
    result = {'at': utcnow(), 'analysis': analysis, 'classification': classification, 'passes_both_gates': passed,
        'complete_fresh_BO3': 3*TARGET, 'known_panel_only': True, 'native_environment_pairing_claimed': False,
        'training': phase['training_archived'], 'weighted_scores': scores, 'summaries': summaries, 'comparisons': comparisons,
        'secondary': details, 'frozen_endpoints': endpoints,
        'analysis_CPU_seconds': cpu_seconds, 'prior_failures_retained': True}
    atomic_json(path, result)
    conclude(state, path, result)
    print(json.dumps({'classification': classification, 'complete_fresh_BO3': 3*TARGET,
                      'weighted_scores': scores, 'comparisons': comparisons}), flush=True)


def conclude(state, path, result):
    phase = state['forward_phases']['HS3']
    binding = ref(path)
    if 'comparison_result' in phase:
        assert phase['comparison_result'] == binding
        return
    phase.update(status='complete_'+result['classification'], comparison_result=binding,
                 scientific_training_admitted=False)
    state['budget_used']['cpu_job_wall_hours'] += result['analysis_CPU_seconds']/3600
    state['budget_used']['new_workspace_artifacts_gib'] += path.stat().st_size/2**30
    state.update(current_phase='HS3_COMPLETE', next_action='Report the fixed comparison and stop.')
    save(state)
