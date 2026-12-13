"""Evaluate frozen response admission on source-BO3 bootstrap statistics."""
import argparse
from collections import Counter, defaultdict
import json
import os
from pathlib import Path
import sys
import time

os.environ['OPENBLAS_NUM_THREADS'] = '1'
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.hs3_hand_reset import UNFAIR_STAMP
from ptcg_lab.io import atomic_json, read_json, utcnow
from scripts.hs4_register import AUTONOMY, OWNER, ref, verify
from scripts.hs4_report import pair_differences, duplicate_filter
from scripts.hs4_response_dispatch import FOLDER, PRESSURE
from scripts.hs4_run_local import save

BANKS = ('current_hand', 'public')


def blocks(rows, worlds):
    """Record the same numbers per BO3 for resampling every report slice."""
    table = []
    for row in rows:
        out = defaultdict(lambda: np.zeros(6))
        for root in row['roots']:
            weight = root['weight']
            complete = all(status == 'complete' for status in root['selector_status'].values())
            out['coverage'] += [weight * complete, weight, 0., 0., 0., 0.]
            groups = ['all', 'family=' + row['family'], 'seat=' + str(row['candidate_seat'])]
            if root['high_pressure_judge']:
                groups.append('pressure_Judge')
            if UNFAIR_STAMP in root['cards']:
                groups.append('Stamp_legal')
            for bank in BANKS:
                calibration = root.get('calibration', {}).get(bank)
                if calibration and all(len(values) == worlds and None not in values for values in calibration.values()):
                    a, b = (sum(x > 0 for x in calibration[k]) / worlds for k in ('old', 'new'))
                    fact = float(root['factual_opponent_prizes'] > 0)
                    value = weight * np.array([a, b, fact, (a-fact)**2, (b-fact)**2, 1.])
                    for group in groups:
                        out[f'calibration/{bank}/{group}'] += value
                    for name, prob in (('old', a), ('new', b)):
                        out[f'reliability/{bank}/{name}/{min(4, int(5*prob))}'] += weight * np.array([prob, fact, 0., 0., 0., 1.])
                for rhs in ('A', 'old'):
                    lower, upper, exact, paired, changed = pair_differences(root, bank, 'new', rhs, worlds)
                    out[f'action/{bank}/new-{rhs}'] += weight * np.array([lower, upper, exact, paired, worlds, float(changed)])
                    if changed:
                        out[f'action_coverage/{bank}/new-{rhs}'] += weight * np.array([paired, worlds, 0., 0., 0., 0.])
        table.append(out)
    return table


def statistics(rows, roster, settings, worlds):
    table = blocks(rows, worlds)
    tags = sorted(set().union(*table))
    matrices = np.asarray([[series.get(tag, np.zeros(6)) for tag in tags] for series in table])
    strata = defaultdict(list)
    for i, row in enumerate(rows):
        strata[row['opponent_id'], row['candidate_seat']].append(i)
    n = settings['bootstrap_replicates']
    rng = np.random.default_rng(settings['paired_bootstrap_seed'])
    points = np.zeros((len(tags), 6))
    samples = np.zeros((n, len(tags), 6))
    for (opponent, _), indices in sorted(strata.items()):
        count = len(indices)
        weight = roster['opponent_weights'][opponent] / (2 * count)
        matrix = matrices[indices].reshape(count, -1)
        points += weight * matrices[indices].sum(axis=0)
        distribution = rng.multinomial(count, [1/count] * count, size=n)
        samples += (weight * (distribution @ matrix)).reshape(n, -1, 6)

    def measure(p, s):
        s = np.asarray(s)
        finite = np.isfinite(s)
        return {'mean': float(p), 'CI95': np.quantile(s[finite], [.025, .975]).tolist()} if np.isfinite(p) and finite.any() else None

    report = {}
    with np.errstate(divide='ignore', invalid='ignore'):
        for i, tag in enumerate(tags):
            p = points[i]
            s = samples[:, i].T
            if tag == 'coverage' or tag.startswith('action_coverage/'):
                report[tag] = measure(p[0]/p[1], s[0]/s[1])
            elif tag.startswith('action/'):
                center = measure(p[2]/p[3], s[2]/s[3])
                lower, upper = measure(p[0]/p[4], s[0]/s[4]), measure(p[1]/p[4], s[1]/s[4])
                report[tag] = {'point_complete_case': center,
                               'robust_CI95': [lower['CI95'][0], upper['CI95'][1]],
                               'disagreement_rate': measure(p[5]*worlds/p[4], s[5]*worlds/s[4])}
            elif tag.startswith('reliability/'):
                report[tag] = {'forecast': measure(p[0]/p[5], s[0]/s[5]), 'observed': measure(p[1]/p[5], s[1]/s[5]),
                               'weighted_exposure': float(p[5])}
            else:
                old, new, observed, old_brier, new_brier = p[:5]/p[5]
                old_s, new_s, observed_s, old_brier_s, new_brier_s = s[:5]/s[5]
                old_bias, new_bias = old-observed, new-observed
                old_bs, new_bs = old_s-observed_s, new_s-observed_s
                report[tag] = {'old_forecast': measure(old, old_s), 'new_forecast': measure(new, new_s),
                    'observed': measure(observed, observed_s), 'old_bias': measure(old_bias, old_bs),
                    'new_bias': measure(new_bias, new_bs),
                    'abs_bias_gain': measure(abs(old_bias)-abs(new_bias), abs(old_bs)-abs(new_bs)),
                    'old_Brier': measure(old_brier, old_brier_s), 'new_Brier': measure(new_brier, new_brier_s),
                    'Brier_gain': measure(old_brier-new_brier, old_brier_s-new_brier_s),
                    'centered_Brier_gain': measure(old_brier-old_bias**2-new_brier+new_bias**2,
                                                   old_brier_s-old_bs**2-new_brier_s+new_bs**2)}
    return report


def judge(estimates, rows, settings):
    calibration = estimates.get('calibration/current_hand/all', {})
    current, old = calibration.get('new_bias'), calibration.get('old_bias')
    relative = ((abs(old['mean'])-abs(current['mean'])) / abs(old['mean'])) if old and current and old['mean'] else None
    def lower(report):
        return report['CI95'][0] if report else -float('inf')
    gates = settings['calibration_gates']
    pass_bits = {'bias_magnitude_and_interval': relative is not None and relative >= gates['minimum_relative_abs_bias_reduction']
                 and lower(calibration.get('abs_bias_gain')) > gates['bias_improvement_interval_lower_gt'],
                 'Brier_probability_error': lower(calibration.get('Brier_gain')) > gates['Brier_improvement_interval_lower_gt'],
                 'beyond_constant_shift': lower(calibration.get('centered_Brier_gain')) > gates['centered_Brier_improvement_interval_lower_gt'],
                 'joint_root_coverage': estimates['coverage']['mean'] >= settings['minimum_joint_root_coverage']}
    disagreement = {}
    action_gates = settings['action_gates']
    for rhs in ('A', 'old'):
        contrast = 'new-' + rhs
        disagreement[contrast] = sum(any(root['choices']['new'] != root['choices'][rhs] for root in row['roots']) for row in rows)
        result = estimates.get('action/current_hand/' + contrast)
        score_coverage = estimates.get('action_coverage/current_hand/' + contrast)
        pass_bits[contrast + '_coverage'] = bool(score_coverage and score_coverage['mean'] >= settings['minimum_paired_terminal_coverage']
                                                and disagreement[contrast] >= settings['minimum_disagreement_source_BO3'])
        pass_bits[contrast + '_benefit'] = bool(result and result['point_complete_case']
            and result['robust_CI95'][0] > action_gates['required_vs_' + rhs + '_censoring_and_sampling_lower_gt']
            and (rhs != 'A' or result['point_complete_case']['mean'] >= action_gates['required_vs_A_point_ge']))
    return {'passed': all(pass_bits.values()), 'gates': pass_bits, 'relative_abs_bias_reduction': relative,
            'disagreement_source_BO3': disagreement}


def analyze(pressure=False):
    began = time.monotonic()
    with exclusive(AUTONOMY / 'hs4-controller.lock'):
        state = read_json(AUTONOMY / 'state.json')
        phase = state['forward_phases']['HS4']['pressure' if pressure else 'response']
        expected_status = 'pholdout_archived' if pressure else 'holdout_archived'
        if state['controller_thread_id'] != OWNER or state['active_job'] or (AUTONOMY / 'job.lock').exists() or phase['status'] != expected_status:
            raise ValueError('Only a fully archived blind holdout can be analyzed')
        contract_ref = phase['forward_contract'] if pressure else phase['protocol']
        contract = read_json(verify(contract_ref))
        settings = contract['holdout']
        roster = read_json(verify(contract['source_roster']))
        fit_ref, holdout_ref = ((phase['pfit_metrics'], phase['pholdout_metrics']) if pressure
                                else (phase['fit_metrics'], phase['holdout_metrics']))
        fitted = read_json(verify(fit_ref))
        holdout = read_json(verify(holdout_ref))
        corpus = read_json(verify(fitted['corpus']))
        if pressure:
            source = read_json(verify(phase['source_metrics']))
            subjects = read_json(verify(source['slot_manifest']))['subjects']
        else:
            subjects = read_json(verify(contract['component_sources']))['validation']
        frozen = {row['series_id']: row for row in subjects}
        records = list(map(json.loads, verify(holdout['source_journal']).read_bytes().splitlines()))
        if len(records) != settings['sources'] or set(frozen) != {row['series_id'] for row in records}:
            raise ValueError('Holdout source roster differs')
        for row in records:
            if any(row[k] != v for k, v in frozen[row['series_id']].items()):
                raise ValueError('Original source slot metadata differs')
            if not row.get('duplicate_preexisting_source') and (len(row['roots']) != min(4, row['opportunities']) or
                   abs(sum(root['weight'] for root in row['roots']) - row['opportunities']) > 1e-8):
                raise ValueError('Opportunity inclusion weights differ')
            if any(root['banks'] and not root.get('selection_eval_rng_disjoint') for root in row['roots']):
                raise ValueError('Shared selection and validation scoring noise')
        prior = set(read_json(verify(contract['exclusion_index']))['keys'])
        prior.update(row[k] for row in corpus['sources'] for k in ('source_SHA256', 'public_trajectory_SHA256'))
        if pressure:
            original = read_json(verify(contract['original_fit_corpus']))
            prior.update(row[k] for row in original['sources'] for k in ('source_SHA256', 'public_trajectory_SHA256'))
        rows, excluded = duplicate_filter(records, [], prior)
        worlds = read_json(verify(contract['base_diagnostic_protocol']))['selection_and_evaluation']['worlds_per_bank']
        estimates = statistics(rows, roster, settings, worlds)
        decision = judge(estimates, rows, settings)
        target = (PRESSURE if pressure else FOLDER) / 'INDEPENDENT_HOLDOUT_RESULTS.json'
        result = {'at': utcnow(), 'protocol': contract_ref, 'fit': fit_ref, 'holdout': holdout_ref,
                  'source_BO3': len(rows), 'held_excluded_slots': excluded, 'sampled_roots': sum(len(row['roots']) for row in rows),
                  'source_BO3_with_sampled_roots': sum(bool(row['roots']) for row in rows),
                  'roots_by_status': dict(Counter(f'{arm}:{status}' for row in rows for root in row['roots']
                                          for arm, status in root['selector_status'].items())),
                  'estimates': estimates, 'decision': decision, 'new_formal_BO3': 0}
        atomic_json(target, result)
        phase.update(status='holdout_passed' if decision['passed'] else 'holdout_not_passed', analysis=ref(target))
        state['budget_used']['cpu_job_wall_hours'] += (time.monotonic() - began)/3600
        state['budget_used']['new_workspace_artifacts_gib'] += target.stat().st_size / 2**30
        state.update(current_phase='HS4_PRESSURE_HOLDOUT_ANALYZED' if pressure else 'HS4_RESPONSE_HOLDOUT_ANALYZED',
            next_action='Admit formal fresh BO3' if decision['passed'] else 'Archive the measured response component gate result')
        save(state)
        print(json.dumps({'BO3': len(rows), 'sampled_roots': result['sampled_roots'], **decision}), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pressure', action='store_true')
    analyze(parser.parse_args().pressure)
