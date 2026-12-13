"""Summarize HS4 by original BO3 and account for unfinished simulated branches."""
import argparse
from collections import Counter, defaultdict
from itertools import combinations
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.hs3_hand_reset import JUDGE, UNFAIR_STAMP
from ptcg_lab.io import atomic_json, read_json, utcnow
from scripts.hs4_register import AUTONOMY, BASE, OWNER, ref, verify
from scripts.hs4_run_local import save

ARMS = ('current_hand', 'HS2', 'rule', 'A')
BANKS = ('public', 'current_hand')


def pair_differences(root, bank, lhs, rhs, n):
    choices = root['choices']
    results = root['banks'].get(bank, {})
    first = results.get(str(choices[lhs]))
    second = results.get(str(choices[rhs]))
    lower = upper = exact_sum = paired = 0.
    changed = choices[lhs] != choices[rhs]
    for i in range(n):
        a = None if first is None else first[i]['terminal_score']
        b = None if second is None else second[i]['terminal_score']
        if a is not None and b is not None:
            exact_sum += a - b
            paired += 1
        if changed:
            lower += (0. if a is None else a) - (1. if b is None else b)
            upper += (1. if a is None else a) - (0. if b is None else b)
    return lower, upper, exact_sum, paired, changed


def row_metrics(row, n):
    totals = defaultdict(lambda: [0., 0.])

    def add(key, value, denom):
        item = totals[key]
        item[0] += value
        item[1] += denom

    add('coverage/opportunities_per_A_call', row['opportunities'], row['A_calls'])
    add('coverage/BO3_with_an_opportunity', bool(row['opportunities']), 1)
    add('coverage/opportunities_per_BO3', row['opportunities'], 1)
    add('coverage/has_search_token', row['opportunities_with_token'], row['opportunities'])
    for root in row['roots']:
        weight = root['weight']
        status = root['selector_status']
        matched = all(status[arm] == 'complete' for arm in ARMS[:-1])
        groups = ['all', 'family=' + row['family'], 'seat=' + str(row['candidate_seat'])]
        if root['high_pressure_judge']:
            groups.append('pressure_Judge')
        if UNFAIR_STAMP in root['cards']:
            groups.append('Stamp_legal')
        if JUDGE in root['cards'] and UNFAIR_STAMP in root['cards']:
            groups.append('both_legal')
        coverage_events = {'all_selectors_complete': matched, 'rule_selector_complete': status['rule'] == 'complete',
            'HS2_selector_complete': status['HS2'] == 'complete', 'current_hand_selector_complete': status['current_hand'] == 'complete',
            'no_public_prior': status['rule'] == 'no_public_prior', 'HS2_low_ess': status['HS2'] == 'low_ess',
            'current_hand_outside_prior': status['current_hand'] == 'unsupported_hand',
            'native_root_incompatible': status['rule'] == 'native_root_incompatible'}
        if 'HS2_weight_diagnostics' in root:
            hs2 = root['HS2_weight_diagnostics']
            coverage_events.update(raw_HS2_under_3=hs2['raw_ess'] < 3, final_HS2_under_3=hs2['final_ess'] < 3,
                                   public_completion_only=root['completion_mixture_mass'] == 1.)
            add('coverage/mean_raw_HS2_ESS', weight * hs2['raw_ess'], weight)
            add('coverage/mean_final_HS2_ESS', weight * hs2['final_ess'], weight)
            add('coverage/mean_HS2_posterior_fraction', weight * hs2['posterior_fraction'], weight)
        for group in groups:
            prefix = 'coverage/' if group == 'all' else f'{group}/coverage/'
            for name, occurred in coverage_events.items():
                add(prefix + name, weight * occurred, weight)
        for lhs, rhs in combinations(ARMS, 2):
            contrast = lhs + '-' + rhs
            changed = root['choices'][lhs] != root['choices'][rhs]
            for group in groups:
                add(f'{group}/{contrast}/disagreement', weight * changed, weight)
            for bank in BANKS:
                lower, upper, exact_sum, paired, _ = pair_differences(root, bank, lhs, rhs, n)
                for group in groups:
                    key = f'{group}/{contrast}/{bank}'
                    add(key + '/lower_bound', weight * lower, weight * n)
                    add(key + '/upper_bound', weight * upper, weight * n)
                    add(key + '/paired_terminal_coverage', weight * paired, weight * n)
                    add(key + '/complete_case', weight * exact_sum, weight * paired)
                    if matched:
                        add(key + '/matched_selector_complete_case', weight * exact_sum, weight * paired)
                    if changed:
                        add(key + '/disagreement_lower_bound', weight * lower, weight * n)
                        add(key + '/disagreement_upper_bound', weight * upper, weight * n)
                        add(key + '/disagreement_complete_case', weight * exact_sum, weight * paired)
                        add(key + '/disagreement_terminal_coverage', weight * paired, weight * n)
    return totals


def bootstrap(rows, weights, worlds, seed):
    os.environ['OPENBLAS_NUM_THREADS'] = '1'
    import numpy as np

    strata = defaultdict(list)
    metrics = []
    for i, row in enumerate(rows):
        strata[row['opponent_id'], row['candidate_seat']].append(i)
        metrics.append(row_metrics(row, worlds))
    tags = sorted(set().union(*metrics))
    rng = np.random.default_rng(seed)
    resamples = np.zeros((20_000, len(rows)), dtype=np.float32)
    expected = np.zeros(len(rows), dtype=np.float64)
    for (opponent, _), indices in sorted(strata.items()):
        each = weights[opponent] / (len(indices) * 2)
        expected[indices] = each
        resamples[:, indices] = rng.multinomial(len(indices), [1 / len(indices)] * len(indices), size=20_000) * each
    report = {}
    for offset in range(0, len(tags), 80):
        batch = tags[offset:offset + 80]
        values = np.asarray([[v.get(tag, (0, 0)) for tag in batch] for v in metrics], dtype=np.float32)
        point = (expected @ values.reshape(len(rows), -1)).reshape(-1, 2)
        samples = (resamples @ values.reshape(len(rows), -1)).reshape(20_000, -1, 2)
        for index, tag in enumerate(batch):
            numer, denom = point[index]
            if not denom:
                continue
            values_i = samples[:, index, :]
            valid = values_i[:, 1] > 0
            lower, upper = np.quantile(values_i[valid, 0] / values_i[valid, 1], [.025, .975])
            report[tag] = {'mean': float(numer / denom), 'CI95': [float(lower), float(upper)],
                           'valid_bootstrap_draws': int(valid.sum())}
    return report


def prior_source_hashes():
    parent = BASE.parent
    paths = [parent / 'HS3-hand-reset-20261121/TRAINING_PROTOCOL_FROZEN.json',
             parent / 'HS3-cplus-20261121/CPLUS_PROTOCOL_FROZEN.json',
             parent / 'HS3-cplus-20261121/terminal-retest-20261122/TERMINAL_RETEST_PROTOCOL.json',
             parent / 'HS3-cplus-20261121/terminal-retest-20261122/TERMINAL_PAIRS.jsonl']
    training, development, retest = (read_json(path) for path in paths[:3])
    seen = set(training['train_replay_SHAs'])
    seen.update(row['replay']['sha256'] for row in development['development_roster'] + retest['archived_sources'])
    with paths[-1].open(encoding='utf8') as stream:
        for line in stream:
            record = json.loads(line)
            if 'source_BO3' in record:
                seen.add(record['source_BO3'])
    return seen, [ref(path) for path in paths]


def duplicate_filter(rows, fixtures, prior):
    fields = ('source_SHA256', 'public_trajectory_SHA256')
    counts = {field: Counter(row[field] for row in rows + fixtures) for field in fields}
    excluded = [row for row in rows if row.get('duplicate_preexisting_source') or
                any(row[field] in prior or counts[field][row[field]] > 1 for field in fields)]
    excluded_ids = {row['series_id'] for row in excluded}
    return [row for row in rows if row['series_id'] not in excluded_ids], sorted(excluded_ids)


def adjudicate(rows, estimates, gate):
    def estimate(key):
        return estimates.get(key, {'mean': None, 'CI95': [None, None]})

    contrasts = {}
    for lhs, rhs in combinations(ARMS, 2):
        missing_robust = f'all/{lhs}-{rhs}/current_hand/'
        disagree_BO3 = sum(any(root['choices'][lhs] != root['choices'][rhs] for root in row['roots']) for row in rows)
        coverage = estimate(missing_robust + 'disagreement_terminal_coverage')['mean']
        lower = estimate(missing_robust + 'lower_bound')['CI95'][0]
        upper = estimate(missing_robust + 'upper_bound')['CI95'][1]
        complete = estimate(missing_robust + 'complete_case')['mean']
        enough = disagree_BO3 >= gate['minimum_disagreement_source_BO3'] and coverage is not None and coverage >= gate['minimum_paired_terminal_world_coverage']
        contrasts[f'{lhs}-{rhs}'] = {'disagreement_source_BO3': disagree_BO3, 'disagreement_terminal_coverage': coverage,
            'complete_case_effect': complete, 'censoring_and_sampling_interval': [lower, upper], 'enough_disagreement_coverage': enough,
            'positive': bool(enough and lower is not None and lower > 0 and complete is not None and complete >= gate['meaningful_offline_edge'])}
    matched = estimate('coverage/all_selectors_complete')['mean']
    if matched is None or matched < gate['minimum_matched_root_coverage']:
        route = 'public_proposal_or_simulator_coverage_unresolved'
    elif contrasts['HS2-rule']['positive']:
        route = 'action_selection_component'
    elif contrasts['current_hand-rule']['positive'] and contrasts['current_hand-HS2']['positive']:
        route = 'hand_or_tactical_threat_prediction'
    elif all(d['enough_disagreement_coverage'] and d['censoring_and_sampling_interval'][1] is not None and
             d['censoring_and_sampling_interval'][1] < gate['meaningful_offline_edge']
             for d in (contrasts['current_hand-rule'], contrasts['current_hand-HS2'])):
        route = 'opponent_response_and_branch_value'
    else:
        route = 'hand_utility_unresolved'
    return {'route': route, 'matched_selector_coverage': matched, 'contrasts': contrasts, 'formal_play_admitted': False}


def summarize(retest=False):
    begun = time.monotonic()
    with exclusive(AUTONOMY / 'hs4-controller.lock'):
        state = read_json(AUTONOMY / 'state.json')
        original = state['forward_phases']['HS4']
        phase = original['retest'] if retest else original
        if state['controller_thread_id'] != OWNER or state['active_run_id'] or phase['status'] != 'diagnostic_archived':
            raise ValueError('An accepted archived diagnostic is required')
        metrics = read_json(verify(phase['diagnostic_metrics']))
        journal = verify(phase['diagnostic_journal'])
        study = read_json(verify(phase['protocol']))
        protocol = read_json(verify(study['parent_protocol'])) if retest else study
        roster = read_json(verify(phase['roster']))
        rows = [json.loads(line) for line in journal.read_bytes().splitlines()]
        fixtures = [json.loads(line) for line in verify(metrics['linux_engineering']['journal']).read_bytes().splitlines()]
        worlds = protocol['selection_and_evaluation']['worlds_per_bank']
        group = study['retest_group'] if retest else 'diagnostic'
        expected = {row['series_id']: row for row in roster['groups'][group]}
        if len(rows) != len(expected) or {row['series_id'] for row in rows} != set(expected):
            raise ValueError('Incomplete or inconsistent diagnostic source roster')
        for row in rows:
            if any(row[k] != v for k, v in expected[row['series_id']].items()):
                raise ValueError('Unexpected source metadata in diagnostic BO3')
            if row.get('duplicate_preexisting_source'):
                if row['roots']:
                    raise ValueError('An excluded duplicate was used by a selector')
                continue
            roots = row['roots']
            if len({root['step'] for root in roots}) != min(4, row['opportunities']) or len(roots) != min(4, row['opportunities']):
                raise ValueError('Root selection differs from the frozen opportunity sample size')
            if abs(sum(root['weight'] for root in roots) - row['opportunities']) > 1e-8:
                raise ValueError('Sample weights do not reconstruct all eligible opportunities')
            for root in roots:
                if root['banks'] and not root.get('selection_eval_rng_disjoint'):
                    raise ValueError('Unverified split between action-selection and scoring streams')
                if any(len(branch) != worlds for bank in root['banks'].values() for branch in bank.values()):
                    raise ValueError('The paired score bank differs from the frozen world count')
                if any(not 0 <= pick < len(root['candidates']) for pick in root['choices'].values()):
                    raise ValueError('A chosen root action is outside the common candidate list')
        prior, prior_refs = prior_source_hashes()
        if retest:
            prior.update(read_json(verify(phase['exclusion_keys']))['keys'])
            prior_refs.append(phase['exclusion_keys'])
        rows, excluded = duplicate_filter(rows, fixtures, prior)
        estimates = bootstrap(rows, roster['opponent_weights'], worlds, protocol['analysis']['bootstrap_seed'])
        route = adjudicate(rows, estimates, protocol['analysis']['advance_target'])
        counts = Counter(f'{arm}:{status}' for row in rows for root in row['roots'] for arm, status in root['selector_status'].items())
        roots = [root for row in rows for root in row['roots']]
        subgroup_counts = {'pressure_Judge': sum(root['high_pressure_judge'] for root in roots),
                           'Stamp_legal': sum(UNFAIR_STAMP in root['cards'] for root in roots),
                           'both_legal': sum(JUDGE in root['cards'] and UNFAIR_STAMP in root['cards'] for root in roots)}
        engineering_audit = BASE / 'ENGINEERING_PROPOSAL_COVERAGE.json'
        factual_audit = BASE / 'ENGINEERING_FACTUAL_TARGETS.json'
        outcomes = {'at': utcnow(), 'protocol': phase['protocol'], 'diagnostic': phase['diagnostic_journal'],
                    'sources_after_duplicate_filter': len(rows), 'duplicate_source_slots_excluded': excluded,
                    'baseline_prior_exact_native_hash_index': {'unique_hashes': len(prior), 'sources': prior_refs},
                    'independence': 'AC1 original-A native archive as a distinct later experiment. Compare exact native episode hashes against earlier indexed HS3/C+ source artifacts and compare aligned trajectories within the new diagnostic and engineering groups. HS2 used earlier official public episodes. Verify additional HS4 train/holdout trajectory isolation before a component experiment.',
                    'source_scopes': {'component_holdout_opened': 0, 'training_opened': 0, 'previous_failed_runs_used': 0},
                    'A_calls': sum(row['A_calls'] for row in rows), 'legal_opportunities': sum(row['opportunities'] for row in rows),
                    'sampled_roots': len(roots), 'sampled_pressure_subgroups': subgroup_counts, 'root_status_counts': dict(counts),
                    'proposal_failure_engineering_audit': ref(engineering_audit),
                    'factual_A_route_engineering_labels': ref(factual_audit),
                    'estimates': estimates, 'decision': route, 'optimizer_steps': 0, 'new_formal_BO3': 0,
                    'scoring_unit': 'Simulated terminal game score. Source BO3 is the resampling unit.'}
        if retest:
            outcomes.update(previous_diagnostic=original['analysis'], repair_ESS=metrics['ESS'],
                independence='The fixed component-holdout slots and every derived root were separate from the original diagnostic and the repair fixtures. Exact source and public trajectory overlaps were checked against previous development sources.',
                source_scopes={'component_holdout_scheduled': len(expected), 'component_holdout_analyzed': len(rows),
                               'training_opened': 0, 'previous_failed_runs_used': 0})
        path = BASE / 'repair-retest-20261122/INDEPENDENT_RETEST_RESULTS.json' if retest else BASE / 'INDEPENDENT_DIAGNOSTIC_RESULTS.json'
        atomic_json(path, outcomes)
        phase.update(status='diagnostic_analyzed', analysis=ref(path), diagnostic_route=route['route'])
        # The two local fixture audits each have their own elapsed evidence.
        # Round their observed command walls up to the nearest second.
        audit_seconds = 0. if retest else 4.0 + 6.0
        state['budget_used']['cpu_job_wall_hours'] += (time.monotonic() - begun + audit_seconds) / 3600
        artifacts = (path,) if retest else (path, engineering_audit, factual_audit)
        state['budget_used']['new_workspace_artifacts_gib'] += sum(item.stat().st_size for item in artifacts) / 2**30
        state['current_goal_document'] = ref(AUTONOMY / 'CURRENT_GOAL.md')
        state.update(current_phase='HS4_RETEST_ANALYZED' if retest else 'HS4_DIAGNOSTIC_ANALYZED', next_action=route['route'])
        save(state)
        print(json.dumps({k: outcomes[k] for k in ('sources_after_duplicate_filter','legal_opportunities','sampled_roots','decision')}), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--retest', action='store_true')
    summarize(retest=parser.parse_args().retest)
