"""Close the early HS2 diagnostic using paired, independent confirmation only."""
from collections import Counter

import numpy as np
from scipy.stats import beta

from ptcg_lab.io import read_json
from scripts.hs2_early_experiment import bind, cell, collect, identifier, load
from scripts.hs2_hand_outcome_sort_control import read_lanes
from scripts.hs4_register import verify

N_RESAMPLES = 20_000


def exact_low(k, n, alpha):
    return float(beta.ppf(alpha, k, n - k + 1)) if k else 0.


def exact_high(k, n, alpha):
    return float(beta.ppf(1 - alpha, k + 1, n - k)) if k < n else 1.


def paired_arrays(worlds, a=0, b=1):
    a = [w['arms'][str(a)]['terminal'] for w in worlds]
    b = [w['arms'][str(b)]['terminal'] for w in worlds]
    x = np.array([.5 if v is None else v for v in a])
    y = np.array([.5 if v is None else v for v in b])
    a_missing = np.array([v is None for v in a])
    b_missing = np.array([v is None for v in b])
    return x-y, (a_missing + b_missing.astype(int))*.5, ~(a_missing | b_missing)


def hand_interval(data):
    values, err, complete = data
    lo, hi = values-err, values+err
    # Four tails per hand, two hands, two confidence sides. The extra
    # interaction bound below gets its own pre-allocated .025 alpha.
    alpha = .025/16
    lower = upper = 0.
    for t in (.5, 1.):
        lower += .5*(exact_low(int(np.count_nonzero(lo >= t)), len(lo), alpha)
                     - exact_high(int(np.count_nonzero(lo <= -t)), len(lo), alpha))
        upper += .5*(exact_high(int(np.count_nonzero(hi >= t)), len(hi), alpha)
                     - exact_low(int(np.count_nonzero(hi <= -t)), len(hi), alpha))
    return [max(-1., lower), min(1., upper)]


def sign(interval, margin):
    lo, hi = interval
    return int(lo > margin) - int(hi < -margin)


def estimate_pair(data, a, b):
    if a == b:
        return np.zeros(3)
    if not len(data[0]):
        return np.array([0., -1., 1.])
    d, err, _ = data
    result = d.mean() if a == 0 else -d.mean()
    e = err.mean()
    return np.array([result, result-e, result+e])


def summarize_root(case, model, screen, conf, extra, thresholds, n_assigned, extended):
    groups = [r['banks'] for r in (conf, extra) if r and r['status'] == 'scored']
    matrices = [[w for g in groups for w in g[i]] for i in range(2)]
    expected = n_assigned[0]+extended*n_assigned[1]
    model_ok = model['status'] == 'both_hands_scored'
    eligible = model['status'] in ('both_hands_scored', 'leaf_mapping_unavailable')
    if any(len(m) > expected for m in matrices):
        raise ValueError('Completed more independent terminal worlds than the assigned budget')
    actual = [len(m) for m in matrices]
    missing = {'arms': {'0': {'terminal': None}, '1': {'terminal': None}}}
    padded = [m + [missing]*(expected-len(m)) for m in matrices] if eligible else [[], []]
    data = [paired_arrays(m) for m in padded]
    intervals = [hand_interval(d) for d in data] if eligible else [[-1., 1.], [-1., 1.]]
    directions = [sign(v, thresholds['per_hand_direction']) for v in intervals]
    intervals_diff = [intervals[0][0]-intervals[1][1], intervals[0][1]-intervals[1][0]]
    diff_upper = 2.
    if eligible:
        d0, _, c0 = data[0]
        d1, _, c1 = data[1]
        differ = (d0 != d1) | ~(c0 & c1)
        diff_upper = min(diff_upper, 2.*exact_high(int(differ.sum()), len(differ), .025))
    small = (max(abs(v) for v in intervals_diff) < thresholds['small_interaction']
             or diff_upper < thresholds['small_interaction'])
    margin = thresholds['per_hand_direction']
    def possible(i, j):
        return intervals[i][1] > margin and intervals[j][0] < -margin
    excluded = (not possible(0, 1) and not possible(1, 0)) or small
    reference_flip = directions[0]*directions[1] == -1
    if reference_flip and excluded:
        raise ValueError('Internally inconsistent reference confidence classifications')
    a = model.get('A_choice')
    off = model['public_choice'] if model_ok else a
    truth = [h['choice'] for h in model['conditions']] if model_ok else [a, a]
    model_flip = model_ok and truth[0] != truth[1]
    reference = [int(v < 0) if v else None for v in directions]
    capture = reference_flip and truth == reference
    missed = reference_flip and not capture
    verified_wrong = model_flip and (excluded or (reference_flip and not capture)
                                      or any(r is not None and act != r for r, act in zip(reference, truth, strict=True)))
    shifts = None
    public_scores = None
    if model_ok:
        v0, v1 = [np.mean([row['values'] for row in h['selection']], axis=0) for h in model['conditions']]
        shift = v1-v0
        public_scores = np.mean([r['values'] for r in model['public_grid']], axis=0).tolist()
        shifts = {'condition_scores': [v0.tolist(), v1.tolist()], 'public_scores': public_scores,
                  'both_scores_common_shift': float(shift.mean()), 'action_margin_shift': float(shift[0]-shift[1])}
    policy = {}
    for name, left, right in (('current_hand_minus_public', truth, [off, off]),
                              ('current_hand_minus_A', truth, [a, a]),
                              ('public_minus_A', [off, off], [a, a])):
        used = [x != y for x, y in zip(left, right, strict=True)]
        scores = [estimate_pair(d, x, y) for d, x, y in zip(data, left, right, strict=True)]
        policy[name] = {'changed_hand_conditions': sum(used), 'differs_in_either_hand': any(used),
                        'beneficial_in_hand_verified': sum(bool(flag and direction and x == target)
                            for flag, direction, x, target in zip(used, directions, left, reference, strict=True)),
                        'harmful_in_hand_verified': sum(bool(flag and direction and x != target)
                            for flag, direction, x, target in zip(used, directions, left, reference, strict=True)),
                        'score_pair_center_low_high': np.mean(scores, axis=0).tolist(),
                        'changed_condition_center_low_high': (np.mean([r for flag, r in zip(used, scores, strict=True) if flag], axis=0).tolist()
                                                              if any(used) else [0., 0., 0.])}
    return {'source_id': identifier(case), 'original_source': case['source'], 'root': case['root'], 'weight': case['weight'],
            'model_status': model['status'], 'model_unavailable_reason': model.get('reason'), 'native_conditionable': eligible,
            'candidate_card_ids_in_score_order': model.get('action_card_ids'), 'known_opponent_cards_count': model.get('known_cards'),
            'natural_draw_collision_first_two': model.get('first_two_equal'), 'extended': extended,
            'expected_confirmation_pairs_per_hand': expected if eligible else 0, 'reconstructed_confirmation_per_hand': actual,
            'match_completed_pairs_per_hand': [int(d[2].sum()) for d in data], 'both_hands_have_completed_pairs': all(d[2].any() for d in data),
            'both_hands_both_action_cells_finish': all(any(w['arms'][arm]['terminal'] is not None for w in m)
                  for m in matrices for arm in ('0', '1')),
            'fully_paired_confirmation_budget_completed': eligible and all(d[2].sum() == expected for d in data),
            'screen_pairs_completed': [int(paired_arrays(b)[2].sum()) for b in screen.get('banks', ())],
            'reference_A_choice': a, 'public_choice': off, 'current_hand_choices': truth, 'model_score_changes': shifts,
            'hand_delta_action0_minus1_censor_neutral': [float(d[0].mean()) if len(d[0]) else None for d in data],
            'hand_delta_exact_conservative_intervals': intervals, 'reliable_directions': directions,
            'interaction_interval_from_hand_bounds': intervals_diff, 'interaction_absolute_exact_nonzero_bound': diff_upper,
            'both_directions_practically_resolved': all(directions), 'small_hand_action_interaction_certified': small,
            'reference_practical_reversal_excluded': excluded, 'reference_verified_practical_reversal': reference_flip,
            'reference_unresolved_practical_reversal': not excluded and not reference_flip,
            'model_reversal': model_flip, 'model_captured_verified_reversal': capture, 'model_missed_verified_reversal': missed,
            'model_verified_wrong_reversal': verified_wrong, 'policy': policy}


class SourceBootstrap:
    def __init__(self, rows, strata):
        group = lambda r: cell(r['original_source']['task'])
        rng = np.random.default_rng(202612063714)
        self.cells = []
        for stratum in strata:
            n, k = stratum['sources'], stratum['eligible_sources']
            items = [i for i, r in enumerate(rows) if group(r) == (stratum['opponent'], stratum['seat'])]
            if not items and k:
                raise ValueError('An eligible source cell has no sampled root')
            if items:
                idx = np.array(items)[rng.integers(len(items), size=(N_RESAMPLES, len(items)))]
                self.cells.append((k/n, items, rng.binomial(n, k/n, N_RESAMPLES)/n, idx))
        self.pool_n = len(strata)

    def means(self, val):
        values = np.asarray(val, dtype=float)
        # First resample all official-source eligibility indicators. Then
        # resample independent selected source BO3s within each fixed cell.
        # Each latter source contributes its one registered random root.
        points = sum(rate*values[items].mean(axis=0) for rate, items, _, _ in self.cells)
        samples = sum(rr[:, None]*values[idx].mean(axis=1) for _, _, rr, idx in self.cells)
        return points, samples

    def rate(self, val):
        a = np.column_stack((val, np.ones(len(val))))
        p, s = self.means(a)
        y = np.divide(s[:, 0], s[:, 1], out=np.zeros(len(s)), where=s[:, 1] > 0)
        return {'point': float(p[0]/p[1]), 'CI95': np.quantile(y, [.025, .975]).tolist(),
                'per_full_source_point': float(p[0]/self.pool_n),
                'per_full_source_CI95': np.quantile(s[:, 0]/self.pool_n, [.025, .975]).tolist()}

    def score(self, val, condition):
        p, s = self.means(np.column_stack((val, condition)))
        if not p[3]:
            return {'point': None, 'CI95_with_censor': [-1., 1.], 'resamples_defined': 0}
        keep = s[:, 3] > 0
        score = s[keep, :3]/s[keep, 3, None]
        return {'point': float(p[0]/p[3]), 'worst_censor_point_bounds': (p[1:3]/p[3]).tolist(),
                'CI95_with_censor': [float(np.quantile(score[:, 1], .025)), float(np.quantile(score[:, 2], .975))],
                'CI95_censor_neutral': np.quantile(score[:, 0], [.025, .975]).tolist(), 'resamples_defined': int(keep.sum())}


def archive(state, phase):
    plan = load(phase, 'action_binding')
    roster = load(phase, 'roster')
    for item in plan['runtime']:
        verify(item)
    model = {identifier(r['case']): r for r in read_lanes(phase['selection'])}
    screened, confirmed, extension = (collect(phase, name) for name in ('screen', 'confirm', 'extension'))
    assigned_extension = set(load(phase, 'extension_roster')['exact_extended_source_ids'])
    reconstructible = {i for i, r in model.items() if r['status'] in ('both_hands_scored', 'leaf_mapping_unavailable')}
    if set(screened) != reconstructible or set(confirmed) != reconstructible or set(extension) != assigned_extension:
        raise ValueError('An independently assigned screening or confirmation row is missing')
    n = plan['pairs_per_hand']
    cases = [summarize_root(c, model[i], screened.get(i, {}), confirmed.get(i), extension.get(i), plan['thresholds'],
                           (n['confirm'], n['extension']), i in assigned_extension)
             for c in roster['cases'] for i in (identifier(c),)]
    boot = SourceBootstrap(cases, roster['strata'])
    indicators = ['both_hands_have_completed_pairs', 'both_hands_both_action_cells_finish', 'fully_paired_confirmation_budget_completed',
                  'both_directions_practically_resolved', 'small_hand_action_interaction_certified', 'reference_practical_reversal_excluded',
                  'reference_verified_practical_reversal', 'reference_unresolved_practical_reversal', 'model_reversal',
                  'model_captured_verified_reversal', 'model_missed_verified_reversal', 'model_verified_wrong_reversal']
    frequency = {k: {'count': sum(r[k] for r in cases), **boot.rate([r[k] for r in cases])} for k in indicators}
    possible = boot.rate([not r['reference_practical_reversal_excluded'] for r in cases])
    verified = frequency['reference_verified_practical_reversal']
    comparisons = {}
    for k in cases[0]['policy']:
        rows = [r['policy'][k] for r in cases]
        changes = [r['differs_in_either_hand'] for r in rows]
        count = np.array([r['changed_hand_conditions'] for r in rows])
        per_cond = np.array([r['changed_condition_center_low_high'] for r in rows])
        comparisons[k] = {'changed_roots': sum(changes), 'changed_hand_conditions': int(count.sum()),
                          'verified_beneficial_changed_hand_conditions': sum(r['beneficial_in_hand_verified'] for r in rows),
                          'verified_harmful_changed_hand_conditions': sum(r['harmful_in_hand_verified'] for r in rows),
                          'unresolved_changed_hand_conditions': int(count.sum())-sum(r['beneficial_in_hand_verified']+r['harmful_in_hand_verified'] for r in rows),
                          'root_change_rate': boot.rate(changes),
                          'all_eligible_root_scores': boot.score([r['score_pair_center_low_high'] for r in rows], np.ones(len(rows))),
                          'changed_root_scores_averaging_both_hands': boot.score(np.array([r['score_pair_center_low_high'] for r in rows]) * np.array(changes)[:, None], changes),
                          'changed_hand_condition_scores': boot.score(per_cond*count[:, None], count)}
    paired = sum(sum(r['match_completed_pairs_per_hand']) for r in cases)
    attempted = 2*sum(r['expected_confirmation_pairs_per_hand'] for r in cases)
    model_count = sum(r['model_status'] == 'both_hands_scored' for r in cases)
    reasons = dict(Counter(r['model_unavailable_reason'] or r['model_status'] for r in cases))
    verdicts = {
        'verified_reversals': verified['count'],
        'certified_negligible_hand_interaction': frequency['small_hand_action_interaction_certified']['count'],
        'verified_reversals_missed_by_HS2': frequency['model_missed_verified_reversal']['count'],
        'unresolved': frequency['reference_unresolved_practical_reversal']['count'],
    }
    truth_gain = comparisons['current_hand_minus_public']
    all_ci = truth_gain['all_eligible_root_scores']['CI95_with_censor']
    gain_ci = truth_gain['changed_hand_condition_scores']['CI95_with_censor']
    coverage = model_count/len(cases) >= plan['thresholds']['model_coverage'] and paired/max(1, attempted) >= plan['thresholds']['terminal_pair_coverage']
    if coverage and all_ci[0] > plan['thresholds']['practical_all_eligible_gain'] and gain_ci[0] > plan['thresholds']['practical_changed_policy_gain']:
        finding = 'practical_simulated_HS2_action_gain_supported'
    elif (coverage and max(map(abs, all_ci)) < plan['thresholds']['practical_all_eligible_gain']
          and max(map(abs, gain_ci)) < plan['thresholds']['practical_changed_policy_gain']):
        finding = 'two_sided_policy_equivalence_within_registered_bands'
    else:
        finding = 'practical_policy_gain_inconclusive'
    consumed = {k: v-phase['initial_budget'].get(k, 0) for k, v in state['budget_used'].items()
                if isinstance(v, (float, int)) and not isinstance(v, bool)}
    result = {'plan': phase['action_binding'], 'official_sources': phase['survey'], 'locked_roots': phase['roster'],
              'confirmation_extension_roster': phase['extension_roster'], 'prediction_context': phase['decomposition'],
              'bound_run_receipts': phase['runs'], 'whole_BO3': roster['full_sources'],
              'eligible_BO3': sum(r['eligible_sources'] for r in roster['strata']),
              'eligible_decisions_in_whole_census': sum(r['eligible_roots'] for r in roster['strata']),
              'strata': roster['strata'], 'sampled_root_count': len(cases), 'scoreable_HS2_roots': model_count,
              'mapping_and_no_two_hands': reasons, 'terminal_complete_confirmation_pairs': paired,
              'terminal_scheduled_confirmation_pairs': attempted, 'confirmation_root_judge_coverage_passed': coverage,
              'screening_completed_pairs': sum(sum(r['screen_pairs_completed']) for r in cases),
              'n_disjoint_screen_worlds': sum(len(h) for r in screened.values() for h in r.get('banks', ())),
              'root_frequencies': frequency, 'reversal_conservative_frequency_region':
                  [verified['CI95'][0], possible['CI95'][1]],
              'reversal_conservative_per_full_BO3_region': [verified['per_full_source_CI95'][0], possible['per_full_source_CI95'][1]],
              'verified_or_unresolved_reversal_rate': possible, 'three_way_reference_readout': verdicts,
              'policy_comparisons': comparisons, 'practical_policy_readout': finding,
              'wrong_flip_scope': 'A truth-head flip is verified wrong if confidence excludes a practical reversal or disproves either chosen direction. Other unconfirmed predicted reversals remain unresolved.',
              'attribution': 'Only verified practical opposite directions support a reversal. Excluding reversal does not prove zero hand-action interaction. Per-root bounds are for that root; no field-wide multiple testing discovery claim. Completion and nets refer to one small game from reconstructed branching worlds under the frozen continuation, not gains in complete BO3.',
              'new_training_or_formal_strength_started': False, 'actual_cost_through_result': consumed,
              'roots': cases}
    bind(state, phase, 'result', 'FINAL_RESULT.json', result, 'archived',
         'The preregistered early two-hand and two-action experiment has reached its fixed stopping rule')
    print({'roots': len(cases), 'four_cells': frequency['both_hands_both_action_cells_finish']['count'],
           'pairs': [paired, attempted], 'reference': verdicts, 'policy': finding,
           'primary': truth_gain['all_eligible_root_scores']}, flush=True)
