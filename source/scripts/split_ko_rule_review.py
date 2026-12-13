"""Check two retrospective public guards without relabeling unscored sources."""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ptcg_lab.io import atomic_json, read_json, utcnow
from scripts.damage_counter_expansion import collected, ledger
from scripts.hs4_register import AUTONOMY, ref, verify
from scripts.split_ko_trace_analysis import source_bootstrap
from scripts.split_ko_trace_binding import STUDY

BINDING = STUDY / 'RULE_REVIEW_BINDING.json'
RESULT = STUDY / 'RULE_REVIEW_RESULT.json'
HANDS = ('factual', 'compatible')


def bind():
    if BINDING.exists():
        raise FileExistsError(BINDING)
    atomic_json(BINDING, {
        'at': utcnow(), 'scope': 'Exploratory comparisons on already-viewed DH6 source BO3 only.',
        'public_shadow': ref(STUDY / 'PUBLIC_SHADOW_PROTOCOL.json'),
        'route_analysis': ref(STUDY / 'ROUTE_ANALYSIS.json'),
        'roster': ref(STUDY / 'ORIGINAL_WORLD_ROSTER.json'),
        'runtime': ref(Path(__file__).resolve()),
        'rules': {
            'retain_and_gain': 'Use the split only when the two unconditional public-world native forecasts agree on both KO serial sets, prizes and terminal for both arms, the split keeps every original KO, and the split takes more prizes.',
            'retain_and_win_now': 'Apply retain_and_gain only when the split produces our immediate terminal win in both forecasts and the original does not.',
        },
        'comparators': ['never_split', 'always_split'],
        'no_hidden_inputs': 'Construct the two worlds from permitted observations with no factual hand or future cards. The gate consumes their native KO sets, visible prize outcomes and immediate terminal flags. Refuse on absent or disagreeing forecasts.',
        'denominators': 'All 66 original development sources measure public coverage. Only the 23 originally assayed roots contribute terminal estimates. The eight immediate prize gains have full historical scores. Report weighted terminal point sensitivity over the original 2050 damage-counter effects, with original sampling weights and no independent validation credit.',
        'unchanged_admission': {'robust_directional_sources': 12, 'opponents': 4, 'minimum_per_seat': 4,
                                'changed_action_gain': .025, 'all_opportunities_gain': .0025,
                                'requires_positive_conservative_95_lower': True},
    })
    print(ref(BINDING), flush=True)


def public_flags(row):
    worlds = row.get('worlds', [])
    valid = len(worlds) == 2 and all('base' in w and 'split' in w for w in worlds)
    if not valid:
        return {'covered': False, 'stable': False, 'retain_and_gain': False, 'retain_and_win_now': False}
    snapshots = [tuple((tuple(w[arm]['KO']), w[arm]['prizes_taken'], w[arm]['terminal'])
                       for arm in ('base', 'split')) for w in worlds]
    (base_ko, base_prizes, base_end), (split_ko, split_prizes, split_end) = snapshots[0]
    stable = snapshots[0] == snapshots[1]
    retains = stable and set(base_ko) <= set(split_ko)
    gains = retains and split_prizes > base_prizes
    return {'covered': True, 'stable': stable, 'retains': retains,
            'projected_extra_prizes': split_prizes - base_prizes if stable else None,
            'retain_and_gain': gains,
            'retain_and_win_now': gains and split_end == row['seat'] and base_end != row['seat']}


def review():
    if RESULT.exists():
        raise FileExistsError(RESULT)
    spec = read_json(BINDING)
    verify(spec['runtime'])
    roster = read_json(verify(spec['roster']))
    routes = read_json(verify(spec['route_analysis']))
    state = read_json(AUTONOMY / 'state.json')['forward_phases']
    shadow = read_json(verify(state['DH6_REPLAY']['public_shadow_result']))
    if shadow['binding'] != spec['public_shadow']:
        raise ValueError('Public forecast binding changed')
    flags = {}
    legacy_mechanics = {v['case']['task']['id']: v['mechanical_reference'] for v in roster['cases']}
    legacy_mechanics.update({v['task']['id']: v for v in roster['tied_development_controls']})
    for row in ledger(shadow['journal']):
        source = row['task']['id']
        old = legacy_mechanics[source]
        qc = public_flags(row)
        same_KO = qc['covered'] and all(
            sorted(w[arm]['KO']) in [sorted(targets) for targets in old[old_key]]
            for w in row['worlds'] for arm, old_key in (('base', 'baseline_KO'), ('split', 'split_KO')))
        if source in flags:
            raise ValueError('Duplicate development BO3')
        flags[source] = {'group': row['group'], 'seat': row['task']['seat'],
                         'opponent': row['task']['opponent'], 'match_archived_KO': same_KO, **qc}
    if set(flags) != set(legacy_mechanics):
        raise ValueError('Missing original development sources')
    old_labels = read_json(verify(state['DH6']['split_label_review']))
    old_impact = read_json(verify(state['DH6']['terminal_impact_analysis']))
    effects = {r['task']['id']: r['eligible_effects'] for r in collected(state['DH6'])}
    denominator = old_impact['tracking']['all_damage_counter_effects']
    comparisons = {}
    for rule in (*spec['comparators'], *spec['rules']):
        admitted = {i for i, row in flags.items() if rule == 'always_split' or row.get(rule, False)}
        assayed = [row for row in old_labels['case_metrics'] if row['case']['task']['id'] in admitted]
        bookkeeping = {group: sorted(i for i in admitted if flags[i]['group'] == group)
                       for group in ('additional_prize', 'immediate_tie')}
        oppr = list({flags[i]['opponent'] for i in admitted})
        comparisons[rule] = {
            'changed_sources': bookkeeping, 'assayed_changed_sources': len(assayed),
            'changed_opponents': sorted(oppr),
            'changed_seats': {s: sum(flags[i]['seat'] == s for i in admitted) for s in (0, 1)},
            'directionally_positive_sources': sum(v['full_label'] == 'positive' for v in assayed),
            'equal_source_gain_in_eight_including_kept_original': {
                h: source_bootstrap([v['archived_score'][h]['paired_point'] if v['case']['task']['id'] in admitted
                                     else [0., 0., 0.] for v in routes['cases']]) for h in HANDS},
            'weighted_gain_among_all_original_effects_point_sensitivity': {
                h: sum(v['metrics'][h]['paired_point'][0] * effects[v['case']['task']['id']]
                       * v['case']['sampling_weight'] for v in assayed) / denominator for h in HANDS},
        }
    atomic_json(RESULT, {
        'at': utcnow(), 'binding': ref(BINDING), 'forecast': state['DH6_REPLAY']['public_shadow_result'],
        'terminal_scores': state['DH6']['split_label_review'], 'impact': state['DH6']['terminal_impact_analysis'],
        'coverage': {g: {k: sum(x['group'] == g and x[k] for x in flags.values())
                         for k in ('covered', 'stable', 'match_archived_KO')}
                     for g in ('additional_prize', 'immediate_tie')},
        'flags': flags, 'comparisons': comparisons, 'terminal_effect_denominator': denominator,
        'new_BO3': 0, 'limits': 'Development-only, with the same eight cases informing both guard design and outcome evaluation. Fifty-eight original tie controls are included in the mechanics audit, fifteen have prior terminal labels. The eight-source intervals resample full sources and do not estimate unseen BO3 strength.',
    })
    print(ref(RESULT), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('bind', 'review'))
    action = parser.parse_args().action
    (bind if action == 'bind' else review)()
