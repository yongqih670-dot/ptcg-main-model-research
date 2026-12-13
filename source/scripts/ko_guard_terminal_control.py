"""Freeze capacity-limited outcome-blind label rosters and summarize paired endpoints."""
from collections import Counter, defaultdict
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
import psutil

from ptcg_lab.io import atomic_json, read_json, utcnow
from scripts.damage_counter_expansion import ledger
from scripts.decision_opportunity_probe import rank
from scripts.hs4_register import ref, verify
from scripts.ko_guard_control import GIB, records, run_lanes, publish
from scripts.ko_guard_fixture import STUDY
from scripts.ko_guard_visible_proof import run_reproof, visible_records
from scripts.target_selection_precision import effect_label, paired_stats


MECHANISMS = ('pivot_exposed', 'charged_front_exposed', 'same_prize_single_target_swap')
ENDPOINTS = ('guard_vs_base_changed', 'guard_vs_base_all', 'prize_vs_base_changed',
             'guard_vs_prize_disagreement', *MECHANISMS)
DIAGNOSTIC_AMENDMENT = STUDY / 'MECHANISM_SAMPLING_AMENDMENT.json'


def grouping(root):
    programs = root.get('programs', {})
    if programs.get('guarded'):
        return 'guarded_change'
    if programs.get('prize_only'):
        return 'protection_only'
    return None


def comparison_membership(root):
    if not root.get('guard_refuses_or_redirects'):
        return set()
    root_base = root['arms']['base']
    generic = root['arms']['prize_only']
    guarded = root['arms'].get('guarded', root_base)
    lost_critical = set(root['critical_removed_by_original_left_by_prize_only'])
    members = {'guard_vs_prize_disagreement'}
    if lost_critical.intersection(map(int, root['pressure']['evolution_pivots'])):
        members.add(MECHANISMS[0])
    if root['gust_exposed_front_retained_by_prize_only'] and not lost_critical:
        members.add(MECHANISMS[1])
    left, right = set(guarded['KO']), set(generic['KO'])
    if guarded['prizes'] == generic['prizes'] and len(left - right) == len(right - left) == 1:
        members.add(MECHANISMS[2])
    return members


def protection_stratum(root):
    members = comparison_membership(root)
    return next((name for name in MECHANISMS[:2] if name in members), 'other')


def bind_labels(state, phase):
    if phase['status'] != 'visible_proof_complete':
        raise ValueError('Require the complete balanced census before locking terminal seeds')
    plan = read_json(verify(phase['protocol']))
    smoke = STUDY / 'TERMINAL_CODE_FIXTURE.json'
    smoke_result = read_json(smoke)
    verify(smoke_result['terminal'])
    verify(smoke_result['visible_proof'])
    if len(smoke_result['pairs']) != 2 or smoke_result['new_BO3'] != 0:
        raise ValueError('The current branch implementation lacks its two-bank technical acceptance')
    diagnostic = read_json(DIAGNOSTIC_AMENDMENT)
    if diagnostic['protocol'] != phase['protocol']:
        raise ValueError('Wrong source-only diagnostic roster revision')
    scan = visible_records(phase)
    rows = []
    specs = [('guarded_change', None, plan['scoring']['candidate_scheduled_max'])]
    specs += [('protection_only', key, amount) for key, amount in diagnostic['caps'].items()]
    if sum(diagnostic['caps'].values()) != plan['scoring']['comparison_only_scheduled_max']:
        raise ValueError('The exposure refinement changed the total comparator score budget')
    for category, subgroup, limit in specs:
        pools = defaultdict(list)
        for source in scan:
            candidates = [r for r in source['audit'] if grouping(r) == category
                          and (subgroup is None or protection_stratum(r) == subgroup)]
            task = source['task']
            if candidates:
                pick = min(candidates, key=lambda r: rank(str(task['policy_seed']), (subgroup or category) + '-root', r['step']))
                key = (task['opponent'] if subgroup is None else 'all_opponents', task['seat'])
                pools[key].append({'task': task, 'source': source['source'], 'source_trace_sha256': source['source_trace_sha256'],
                                   'step': pick['step'], 'proof': pick, 'stratum': category, 'mechanism_sampling_stratum': subgroup,
                                   'root_count': len(candidates)})
        selected = []
        for pool in pools.values():
            pool.sort(key=lambda r: rank(str(r['task']['policy_seed']), (subgroup or category) + '-source', 0))
        for depth in range(max(map(len, pools.values()), default=0)):
            for cell in sorted(pools):
                if len(selected) == limit:
                    break
                if depth < len(pools[cell]):
                    selected.append(pools[cell][depth])
        def cell_key(row):
            return (row['task']['opponent'] if subgroup is None else 'all_opponents', row['task']['seat'])

        selected_counts = Counter(cell_key(row) for row in selected)
        for row in selected:
            key = cell_key(row)
            row['source_selection_weight'] = len(pools[key]) / selected_counts[key]
            row['score_weight'] = row['source_selection_weight'] * row['root_count']
            rows.append(row)
    rows.sort(key=lambda r: rank(str(r['task']['policy_seed']), 'KO-guard terminal work order', r['step']))
    protocol = STUDY / 'LABEL_PROTOCOL.json'
    atomic_json(protocol, {'at': utcnow(), 'protocol': phase['protocol'], 'census': phase['visible_census'],
                           'mechanism_sampling_amendment': ref(DIAGNOSTIC_AMENDMENT),
                           'terminal_code_fixture': ref(smoke),
                           'cases': rows, 'case_counts': dict(Counter(r['stratum'] for r in rows)),
                           'runtime': [ref(ROOT / name) for name in ('scripts/ko_guard_terminal.py',
                                       'scripts/ko_guard_terminal_control.py', 'scripts/looking_action_worker.py')],
                           'endpoint_report_order': ENDPOINTS,
                           'intervention': 'Compare the public selector to DH1-off and the matched prize-only comparator. Conditional diagnoses do not establish that the target alone caused a game to turn unless all other KOs and immediate prizes are accounted for. No overlap with the score mechanics wells.'})
    phase['label_protocol'] = ref(protocol)
    state['budget_used']['new_workspace_artifacts_gib'] += (protocol.stat().st_size + smoke.stat().st_size) / GIB
    state['budget_used']['cpu_job_wall_hours'] += smoke_result['elapsed_seconds'] / 3600
    publish(state, phase, 'label_ready', 'Apply only the prospectively fixed KO programs and score independent terminal worlds')
    print(phase['label_protocol'], dict(Counter(r['stratum'] for r in rows)), flush=True)


def run_terminal(state, phase, mode):
    label_protocol = phase['label_protocol'] if mode == 'label' else phase['confirm_protocol']
    assignment = read_json(verify(label_protocol))
    lanes = 6 if psutil.virtual_memory().available >= 13 * GIB else 4
    cases = assignment['cases']
    while phase[mode + '_cursor'] < len(cases):
        first = phase[mode + '_cursor']
        batch = cases[first:first + lanes * (3 if mode == 'label' else 1)]
        num_workers = min(lanes, len(batch))
        run_lanes(state, phase, mode, [{'cases': batch[i::num_workers], 'label_protocol': label_protocol}
                                       for i in range(num_workers)], 7200,
                  mode + '_complete' if first + len(batch) == len(cases) else mode + '_partial')
    if not cases:
        publish(state, phase, mode + '_complete', 'No outcome-bearing roots were admitted to the fixed label roster')


def load_banks(phase, mode):
    groups = defaultdict(list)
    for attempt in phase['runs']:
        if attempt['mode'] != mode or 'receipt' not in attempt:
            continue
        for lane in read_json(verify(attempt['receipt']))['lanes']:
            if lane['banks']:
                for row in ledger(lane['banks']):
                    groups[(row['task_id'], row['step'], row['hand'])].append(row)
    return groups


def paired(rows, left, right):
    return paired_stats([{'arms': [row['arms'][right], row['arms'][left]], 'pure_target_reorder': False} for row in rows])


def panel_intervals(matrix, keys):
    rng = np.random.default_rng(202612052013)
    bootstrap = np.zeros((20_000, len(ENDPOINTS), 4), dtype=np.float64)
    for group in sorted(set(keys)):
        indices = [i for i, k in enumerate(keys) if group == k]
        drawn = rng.choice(indices, size=(len(bootstrap), len(indices)), replace=True)
        bootstrap += matrix[drawn].sum(axis=1)
    total = matrix.sum(axis=0)
    out = {}
    for i, name in enumerate(ENDPOINTS):
        point, lower, upper, denominator = total[i]
        values = bootstrap[bootstrap[:, i, 3] > 0, i]
        if denominator <= 0 or not len(values):
            out[name] = None
            continue
        out[name] = {'point': point / denominator, 'all_counted_roots': int(denominator),
                     'sources_with_opportunity': int((matrix[:, i, 3] > 0).sum()),
                     'censoring_inclusive_95': [float(np.quantile(values[:, 1] / values[:, 3], .025)),
                                              float(np.quantile(values[:, 2] / values[:, 3], .975))]}
    return out


def scan_matrix(scan):
    mat = np.zeros((len(scan), len(ENDPOINTS), 4), dtype=np.float64)
    lookup = {row['task']['id']: index for index, row in enumerate(scan)}
    for index, row in enumerate(scan):
        for effect in row['audit']:
            members = comparison_membership(effect)
            members.add('guard_vs_base_all')
            if grouping(effect) == 'guarded_change':
                members.add('guard_vs_base_changed')
            if effect.get('programs', {}).get('prize_only'):
                members.add('prize_vs_base_changed')
            for name in members:
                mat[index, ENDPOINTS.index(name), 3] += 1
    return mat, lookup


def review_public(state, phase):
    if phase['status'] != 'label_complete':
        raise ValueError('All scheduled scoring blocks must be in receipts')
    plan = read_json(verify(phase['protocol']))
    scheduled = read_json(verify(phase['label_protocol']))['cases']
    scored = sorted(records(phase, 'label'), key=lambda row: (row['case']['task']['id'], row['case']['step']))
    if [row['case'] for row in scored] != sorted(scheduled, key=lambda row: (row['task']['id'], row['step'])):
        raise ValueError('Labels do not account for the complete assigned roster')
    scan = visible_records(phase)
    matrix, indices = scan_matrix(scan)
    banks = load_banks(phase, 'label')
    rows = []
    double_positive = []
    counts = Counter()
    severity = defaultdict(Counter)
    mechanics = Counter()
    for entry in scored:
        case = entry['case']
        effect = case['proof']
        task = case['task']
        logs = sorted(banks[(task['id'], case['step'], 'public')], key=lambda bank: bank['batch'])
        draws = [p for log in logs for p in log['pairs']]
        if [len(log['pairs']) for log in logs] != [plan['scoring']['worlds_per_public_bank']] * 2 or len({p['seed'] for p in draws}) != len(draws):
            raise ValueError('Public scoring bank is incomplete or repeated')
        both = {'guard_vs_base': paired(draws, 'guarded', 'base'), 'guard_vs_prize': paired(draws, 'guarded', 'prize_only'),
                'prize_vs_base': paired(draws, 'prize_only', 'base')}
        changed = grouping(effect) == 'guarded_change'
        complete = both['guard_vs_base']['complete_worlds'] if changed else both['guard_vs_prize']['complete_worlds']
        counts['worlds'] += len(draws)
        counts['complete'] += complete
        if changed:
            counts['actual_change_worlds'] += len(draws)
            counts['actual_change_complete'] += complete
            points = both['guard_vs_base']
            if points['paired_point'][0] >= plan['gates']['changed_action_min'] and points['conservative_95'][0] > 0 and all(
                paired(log['pairs'], 'guarded', 'base')['paired_point'][0] > 0 for log in logs):
                double_positive.append(case)
        wanted = comparison_membership(effect)
        if changed:
            wanted.update(('guard_vs_base_changed', 'guard_vs_base_all'))
        if effect.get('programs', {}).get('prize_only'):
            wanted.add('prize_vs_base_changed')
        for world in draws:
            for arm in ('base', 'prize_only', 'guarded'):
                if arm != 'base' and not effect['programs'].get(arm):
                    continue
                ledger_proof = effect['arms'][arm]
                observed = world['arms'][arm].get('immediate')
                mechanics[f'{arm}_opportunities'] += 1
                if observed and all(ledger_proof[key] == observed[key] for key in ('KO', 'prizes', 'result')):
                    mechanics[f'{arm}_exact'] += 1
        for name in wanted:
            left_name, right_name, stat_id = ('prize_only', 'base', 'prize_vs_base') if name == 'prize_vs_base_changed' else (
                ('guarded', 'base', 'guard_vs_base') if name.startswith('guard_vs_base') else ('guarded', 'prize_only', 'guard_vs_prize'))
            stats = both[stat_id]
            matrix[indices[task['id']], ENDPOINTS.index(name), :3] += case['score_weight'] * np.array(stats['paired_point'])
            for world in draws:
                first, second = (world['arms'][arm]['opponent_prize'] for arm in (right_name, left_name))
                severity[name][f'{first}->{second}'] += 1
        rows.append({'task': task, 'step': case['step'], 'comparison': both, 'membership': sorted(wanted),
                     'score_weight': case['score_weight']})
    locations = [(row['task']['opponent'], row['task']['seat']) for row in scan]
    effects = panel_intervals(matrix, locations)
    for name, endpoint in effects.items():
        if endpoint is not None:
            endpoint['scored_sources'] = len({r['task']['id'] for r in rows if name in r['membership']})
            if not endpoint['scored_sources']:
                endpoint['point'] = None
                endpoint['censoring_inclusive_95'] = None
    per_cell = []
    for opponent, seat in sorted(set(locations)):
        cell_indices = [index for index, item in enumerate(locations) if item == (opponent, seat)]
        totals = matrix[cell_indices].sum(axis=0)
        cell_scores = [row for row in rows if (row['task']['opponent'], row['task']['seat']) == (opponent, seat)]
        scored_in_cell = {name for row in cell_scores for name in row['membership']}
        per_cell.append({'opponent': opponent, 'seat': seat, 'complete_sources': len(cell_indices),
                         'scored_roots': len(cell_scores),
                         'weighted_points': {name: float(totals[i, 0] / totals[i, 3]) if name in scored_in_cell and totals[i, 3] else None
                                             for i, name in enumerate(ENDPOINTS)}})
    gates = plan['gates']
    seats = Counter(case['task']['seat'] for case in double_positive)
    census = read_json(verify(phase['visible_census']))
    coverage = census['root_status'].get('covered', 0) / max(1, sum(census['root_status'].values()))
    decision = {'public_coverage': coverage >= gates['coverage_floor'],
                'world_coverage': counts['actual_change_worlds'] > 0 and counts['actual_change_complete'] / counts['actual_change_worlds'] >= gates['terminal_completion_floor'],
                'directional_source_floor': len(double_positive) >= gates['minimum_robust_positive_sources']
                and len({case['task']['opponent'] for case in double_positive}) >= gates['minimum_opponents']
                and min(seats[0], seats[1]) >= gates['minimum_per_seat']}
    for name, key in [('guard_vs_base_changed', 'changed_action_min'), ('guard_vs_base_all', 'all_candidate_opportunities_min')]:
        stat = effects[name]
        decision[name] = bool(stat and stat['point'] is not None and stat['point'] >= gates[key]
                              and stat['censoring_inclusive_95'][0] > 0)
    admitted = all(decision.values())
    artifact = STUDY / 'TERMINAL_DEVELOPMENT_RESULT.json'
    atomic_json(artifact, {'at': utcnow(), 'protocol': phase['label_protocol'], 'source_census': phase['visible_census'],
                           'sampled_effects': len(rows), 'source_count_with_scores': len({r['task']['id'] for r in rows}),
                           'world_accounting': dict(counts), 'weights': 'Inverse known root and cell sampling rates. Resample complete source BO3 within each balanced panel cell. Denominators include all surveyed feasible roots and measured abstentions. Separate conservative truncation bounds.',
                           'endpoints': effects, 'per_opponent_and_seat': per_cell, 'independent_native_mechanics': mechanics,
                           'world_payout_counts_unweighted': severity, 'case_details': rows,
                           'both_public_banks_robust_positive': len(double_positive), 'positive_seats': dict(seats),
                           'decision': decision, 'admitted_to_conditional_hand_confirmation': admitted,
                           'confirmation_candidates_if_admitted': double_positive if admitted else []})
    phase['development_result'] = ref(artifact)
    state['budget_used']['new_workspace_artifacts_gib'] += artifact.stat().st_size / GIB
    publish(state, phase, 'public_admitted' if admitted else 'development_not_admitted',
            'Confirm frozen action in offline hand banks' if admitted else 'Archive measured terminal effect, mechanism limits, and coverage')
    print(phase['development_result'], effects, decision, flush=True)


def terminal_stage(state, phase, mode):
    if mode == 'labels':
        if phase['status'] == 'survey_complete':
            run_reproof(state, phase)
        if phase['status'] == 'visible_proof_complete':
            bind_labels(state, phase)
        if phase['status'] not in ('label_ready', 'label_partial'):
            raise ValueError('The scoped scoring roster does not permit new labels now')
        run_terminal(state, phase, 'label')
    elif mode == 'review':
        review_public(state, phase)
