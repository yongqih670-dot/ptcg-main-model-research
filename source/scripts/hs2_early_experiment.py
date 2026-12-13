"""One controller for the early HS2 two-hand native diagnostic."""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json, read_json, utcnow
from scripts.hs2_early_control import LOCK, PARENT, STAGE, STUDY, book, publish, state_for_study
from scripts.hs2_early_native import scout
from scripts.hs2_hand_outcome_control import launch
from scripts.hs2_hand_outcome_data import order, public_digest
from scripts.hs2_hand_outcome_sort_control import read_lanes
from scripts.hs2_late_action import load_episode
from scripts.hs4_action_loss_control import authorize
from scripts.hs4_register import ref, verify
from scripts.panel_response_worker import source_context

WORKER = 'scripts/hs2_early_native.py'
RUNTIME = (WORKER, 'scripts/hs2_late_action.py', 'scripts/hs2_hand_outcome_sort.py',
           'scripts/hs2_hand_outcome_revealed_fit.py', 'scripts/panel_response_worker.py',
           'ptcg_lab/own_looking_prior.py', 'ptcg_lab/hand_belief.py', 'ptcg_lab/tr17_memory_agent.py',
           'ptcg_lab/hs4_boss.py')


def bind(state, phase, key, filename, data, status, message):
    path = STUDY / filename
    if path.exists():
        raise ValueError(f'Cannot replace immutable registration {filename}')
    atomic_json(path, {'at': utcnow(), **data})
    phase[key] = ref(path)
    book(state, path)
    publish(state, phase, status, message)
    print(phase[key], flush=True)


def load(phase, key):
    return read_json(verify(phase[key]))


def cell(task):
    return task['opponent'], task['seat']


def locator(row, episode=None):
    source = {k: row[k] for k in ('task', 'source', 'source_trace_sha256')}
    if episode is None:
        digest = row['complete_public_trajectory']
    else:
        aligned, *_ = source_context(episode, source['source']['sha256'])
        digest = public_digest(aligned, episode)
    return {**source, 'complete_public_trajectory': digest}


def job(state, phase, mode, assignments, binding, limit):
    return launch(state, phase, mode, assignments, WORKER, limit,
                  {'action_binding': phase[binding]}, publisher=publish)


def old_coverage(state, phase):
    old_phase = state['forward_phases'][PARENT]
    old = [row for row in read_lanes(old_phase['survey']) if row['task']['replicate'] < 4]
    cells = Counter(cell(row['task']) for row in old)
    if len(cells) != 16 or set(cells.values()) != {4}:
        raise ValueError('The old menu survey must cover each of the 16 opponent/seat groups equally')
    counts = defaultdict(Counter)
    examples = {}
    for row in sorted(old, key=lambda r: order('old-early-menu-coverage', r['source_trace_sha256'])):
        ep = load_episode(row)
        task = row['task']
        group = cell(task)
        menus = scout(ep, task['seat'])
        counts[group].update(menus['geometry'])
        counts[group].update(sources=1, eligible_sources=bool(menus['eligible_roots']))
        options = [r for r in menus['eligible_roots'] if r['opaque_token_present']]
        counts[group].update(rebuild_token_sources=bool(options), token_roots=len(options))
        if options and group not in examples:
            root = min(options, key=lambda r: order('old-early-native-fixture', row['source_trace_sha256'], r['step']))
            examples[group] = {'source': locator(row, ep), 'root': root, 'old_development_only': True}
    bind(state, phase, 'mapping_binding', 'NATIVE_DEVELOPMENT_BINDING.json', {
        'early_forecast_decomposition': phase['decomposition'], 'old_late_sources': old_phase['survey'],
        'runtime': [ref(ROOT / f) for f in RUNTIME], 'sources': len(old),
        'coverage': [{'opponent': o, 'seat': s, **value} for (o, s), value in sorted(counts.items())],
        'family': 'Same-turn Drakloak Recon Directive. Pick one of exactly two distinct visible cards in own looking area. Each native branch must move the selected physical card into own hand and preserve the current opponent hand and the acting seat.',
        'definition': 'Eligibility, strata and fixture priority use pre-action visible menus and an independent hash; subsequent behavior/win/loss, heads and terminal outcomes play no part.',
        'fixtures': list(examples.values()), 'selection_worlds': 2,
    }, 'mapping_ready', 'Run blinded-to-outcome legacy native leaf and paired-terminal fixtures')
    print(dict(sum(counts.values(), Counter())), flush=True)


def old_exclusions(state):
    all_phases = state['forward_phases']
    previous = all_phases[PARENT]
    inv = load(previous, 'inventory')
    except_public = set(inv['protected_public_trajectories'])
    late_report = load(previous, 'forecast')
    with gzip.open(verify(late_report['raw_paired_forecasts']), 'rt', encoding='utf-8') as handle:
        except_public.update(row['fingerprint'] for row in map(json.loads, handle))
    old_action = load(previous, 'action_binding')
    except_actor = set(old_action['excluded_actor_traces'])
    for row in read_lanes(previous['survey']):
        except_public.add(row['complete_public_trajectory'])
        except_actor.add(row['source_trace_sha256'])
    return sorted(except_public), sorted(except_actor)


def freeze(state, phase):
    mapping = load(phase, 'mapping_binding')
    pilot = read_lanes(phase['mapping'])
    ready = [r for r in pilot if r['status'] == 'both_hands_scored']
    paired = [w for r in ready for h in r['development_banks'] for w in h]
    complete = [w['arms']['0']['terminal'] - w['arms']['1']['terminal'] for w in paired
                if all(a['terminal'] is not None for a in w['arms'].values())]
    groups = {cell(r['case']['source']['task']) for r in ready}
    print('Native development pairs', len(ready), len(complete), len(paired),
          Counter(r.get('reason', r['status']) for r in pilot), flush=True)
    if len(ready) < 8 or len({o for o, _ in groups}) < 4 or {s for _, s in groups} != {0, 1} or len(complete) < .6 * len(paired):
        raise ValueError('The old two-card pilot did not pass the native or terminal coverage floor')
    metadata = load(phase, 'protocol')
    opponents = read_json(verify(metadata['official_sorting_panel']))['opponents']
    per_cell = 8
    tasks = [(o, s, r) for o in opponents for s in (0, 1) for r in range(per_cell)]
    random.Random(202612063707).shuffle(tasks)
    schedule = [{'task': {'id': 1040000 + i, 'matched_slot': 1040000 + i, 'opponent': o, 'seat': s,
                          'replicate': r, 'mode': 'off', 'policy_seed': 202612063700 + 2 * i}}
                for i, (o, s, r) in enumerate(tasks)]
    forbidden_public, forbidden_actor = old_exclusions(state)
    budget = authorize(state, 8, 18 * 3600)
    bind(state, phase, 'action_binding', 'ACTION_PREREGISTRATION.json', {
        'development': phase['mapping_binding'], 'native_fixture_result': phase['mapping'],
        'runtime': [ref(ROOT / f) for f in (*RUNTIME, 'scripts/hs2_early_experiment.py', 'scripts/hs2_early_report.py')],
        'development_basis': {'usable_native_fixtures': len(ready), 'sampled_fixture_pairs': len(paired),
                              'terminal_fixture_pairs': len(complete), 'positive_negative_tied_finished':
                              [sum(v > 0 for v in complete), sum(v < 0 for v in complete), complete.count(0)]},
        'schedule': schedule, 'sources_per_opponent_seat': per_cell, 'root_cap_per_opponent_seat': 4,
        'excluded_full_BO3_trajectories': forbidden_public, 'excluded_actor_traces': forbidden_actor,
        'selection_worlds': 8, 'pairs_per_hand': {'screen': 8, 'confirm': 24, 'extension': 48},
        'extension_count': 12, 'maximum_native_terminal_pairs': 5248,
        'budget': budget, 'source_rules': 'One root per source chosen uniformly by fixed hash over all eligible exact prompts. At most four eligible sources per cell by independent hash. Each source stays intact. No source replacement, count or roster changes based on model or outcomes.',
        'estimand': 'Primary: equal opponent and physical seat among fixed 16 cells, each contributing the empirical eligible-source rate times its root mean when considering coverage; conditional effects weight each cell by its eligible-source rate. A uniform eligible root per eligible source. No extrapolation to the entire action menu. Natural observed eligibility separate from simulated effects.',
        'world_rules': 'Two distinct natural current hands, first exact-deck draw plus next different among 16. Condition unknown prizes and future decks on that hand and public history. Same native seed/initial world within action pair. Hash-keyed independent hand proposal, choice/model, screen, confirmation and extension streams. Frozen official opponent and A replayed from their own visible prefixes to the same short-rollout window, then previous frozen rule continuation; one small game terminal, timeout stays missing.',
        'arms': 'Both card options for both hands at all supported sources regardless of HS2 recommendations. Models use either publicly known cards or known cards plus sampled current truth, identical budget. Unscorable model falls back to A; if native worlds exist, still score both actions for both hands.',
        'extension_rules': 'Lock before opening base confirm. From independent screen only, up to six largest opposite-sign separations, then three least separated remaining (both points near zero), then three fixed hash sample from all remaining; fill vacancies by hash. Fixed counts, no confirm-dependent batch or decision. All supported roots get base confirm; only the preassigned 12 get extension.',
        'thresholds': {'per_hand_direction': .05, 'small_interaction': .10, 'practical_changed_policy_gain': .025,
                       'practical_all_eligible_gain': .0025, 'model_coverage': .75, 'terminal_pair_coverage': .85},
        'inference': 'Per root, confirm-only opposite directions must independently clear ±.05 with joint conservative 95% bounds for both hands. Exact binomial tail bounds decompose paired differences including draws, charge uncompleted arms their possible [0,1]; use all assigned pairs. Small interaction requires the combined per-hand difference bound inside ±.10, or a conservative exact bound exploiting the frequency of nonzero cross-hand world difference; allocate .025 family alpha to each method. Report practical reversal excluded separately from small interaction. Source-stratified 20,000 replica bootstraps and censor bounds for net utility and all frequency/ambiguity counts. Practical policy gain and exclusion are judged against registered margins; inconclusive remains distinct. Policy estimands use the common score of both actions in each hidden hand, not each arm’s internal scores.',
        'no_new_training_or_formal_strength': True,
    }, 'survey_ready', 'Generate fresh fixed-schedule official A versus panel full BO3')


def enroll(state, phase, plan):
    survey = read_lanes(phase['survey'])
    expected = {r['task']['id']: r['task'] for r in plan['schedule']}
    if len(survey) != len(expected) or {r['task']['id']: r['task'] for r in survey} != expected:
        raise ValueError('Fresh completed source roster differs from the exact fixed schedule')
    for field, excluded in (('complete_public_trajectory', 'excluded_full_BO3_trajectories'),
                            ('source_trace_sha256', 'excluded_actor_traces')):
        digests = {r[field] for r in survey}
        if len(digests) != len(survey) or digests.intersection(plan[excluded]):
            raise ValueError(f'Fresh full-BO3 provenance overlaps another source by {field}')
    pools = defaultdict(list)
    all_counts = defaultdict(Counter)
    for r in survey:
        group = cell(r['task'])
        options = r['eligible_roots']
        all_counts[group].update(sources=1, eligible_sources=bool(options), eligible_roots=len(options),
                                 native_tokens=sum(o['opaque_token_present'] for o in options))
        if options:
            root = min(options, key=lambda o: order('HS2-early-fresh-root', r['source_trace_sha256'], o['step']))
            pools[group].append({'source': locator(r), 'root': root, 'eligible_root_count': len(options)})
    cases = []
    for group, roster in sorted(pools.items()):
        picks = sorted(roster, key=lambda r: order('HS2-early-fresh-source', r['source']['source_trace_sha256']))[:plan['root_cap_per_opponent_seat']]
        cases.extend({**r, 'eligible_sources_in_cell': len(roster), 'sources_sampled_in_cell': len(picks),
                      'within_source_inclusion': 1 / r['eligible_root_count'], 'weight': len(roster) / len(picks)} for r in picks)
    bind(state, phase, 'roster', 'FRESH_ROOT_ROSTER.json', {'plan': phase['action_binding'], 'survey': phase['survey'],
         'cases': cases, 'full_sources': len(survey), 'strata': [{'opponent': o, 'seat': s, **c} for (o, s), c in sorted(all_counts.items())]},
         'selection_ready', 'Lock all roots before reading model choices or terminal simulations')
    print({'sources': len(survey), 'roots': len(cases), 'eligible_sources': sum(len(x) for x in pools.values()),
           'cells': len(pools)}, flush=True)


def identifier(case):
    return case['source']['task']['id']


def worlds_summary(banks):
    return [sum((a['arms']['0']['terminal'] if a['arms']['0']['terminal'] is not None else .5)
                - (a['arms']['1']['terminal'] if a['arms']['1']['terminal'] is not None else .5)
                for a in h) / len(h) for h in banks]


def split_jobs(state, phase, mode, assignments, width=32):
    completed = {identifier(r['case']) for run in phase['runs'] if run['mode'] == mode and run.get('result')
                 for r in read_lanes(run['result'])}
    pending = [a for a in assignments if identifier(a['selection']['case']) not in completed]
    while pending:
        job(state, phase, mode, pending[:width], 'action_binding', 10800)
        pending = pending[width:]


def collect(phase, mode):
    return {identifier(r['case']): r for run in phase['runs'] if run['mode'] == mode and run.get('result')
            for r in read_lanes(run['result'])}


def score_assignments(phase):
    selected = {identifier(r['case']): r for r in read_lanes(phase['selection'])}
    if set(selected) != {identifier(c) for c in load(phase, 'roster')['cases']}:
        raise ValueError('The full bound root roster is missing selection results')
    return {i: {'selection': r} for i, r in selected.items() if r['status'] in ('both_hands_scored', 'leaf_mapping_unavailable')}


def extend_roster(state, phase, plan):
    screen = collect(phase, 'screen')
    spans = {i: worlds_summary(r['banks']) for i, r in screen.items() if r['status'] == 'scored'}
    order_id = lambda i: order('HS2-early-precision-hash', i)
    conflict = sorted((i for i, p in spans.items() if p[0] * p[1] < 0),
                      key=lambda i: (-abs(spans[i][0] - spans[i][1]), order_id(i)))[:6]
    nullish = sorted(set(spans) - set(conflict), key=lambda i: (sum(map(abs, spans[i])), order_id(i)))[:3]
    neutral = sorted(set(spans) - set(conflict) - set(nullish), key=order_id)[:plan['extension_count'] - len(conflict) - len(nullish)]
    bind(state, phase, 'extension_roster', 'BOUND_CONFIRMATION_EXTENSION.json', {
        'exact_extended_source_ids': conflict + nullish + neutral, 'screen_only_priority_opposite': conflict,
        'screen_only_priority_near_zero': nullish, 'hash_sample': neutral,
        'used_screen_receipts': [r['result'] for r in phase['runs'] if r['mode'] == 'screen' and r.get('result')],
        'no_confirmation_opened': not any(r['mode'] == 'confirm' for r in phase['runs']),
    }, 'confirm_ready', 'Run the independent confirm base after fixing extension roster')


def native_seeds(row):
    return [w['seed'] for h in row.get('banks', ()) for w in h]


def control(segment):
    with exclusive(LOCK):
        state = state_for_study()
        phase = state['forward_phases'][STAGE]
        if segment in ('pilot', 'all') and phase['status'] == 'development_reported':
            old_coverage(state, phase)
        if segment in ('pilot', 'all') and phase['status'] in ('mapping_ready', 'mapping_failed'):
            job(state, phase, 'mapping', load(phase, 'mapping_binding')['fixtures'], 'mapping_binding', 5400)
        if segment == 'pilot':
            return
        if phase['status'] == 'mapping_complete':
            freeze(state, phase)
        plan = load(phase, 'action_binding')
        if phase['status'] in ('survey_ready', 'survey_failed'):
            job(state, phase, 'survey', plan['schedule'], 'action_binding', 10800)
        if phase['status'] == 'survey_complete':
            enroll(state, phase, plan)
        if phase['status'] in ('selection_ready', 'selection_failed'):
            job(state, phase, 'selection', load(phase, 'roster')['cases'], 'action_binding', 7200)
        if segment == 'selection':
            return
        if phase['status'] in ('selection_complete', 'screen_failed', 'screen_complete') and 'extension_roster' not in phase:
            assignments = score_assignments(phase)
            split_jobs(state, phase, 'screen', list(assignments.values()))
            extend_roster(state, phase, plan)
        screen = collect(phase, 'screen')
        if phase['status'] in ('confirm_ready', 'confirm_failed', 'confirm_complete'):
            assignments = score_assignments(phase)
            split_jobs(state, phase, 'confirm', [{**a, 'exclude_native_seeds': native_seeds(screen[i])} for i, a in assignments.items()])
        if phase['status'] in ('confirm_ready', 'confirm_complete', 'extension_failed', 'extension_complete'):
            confirmed = collect(phase, 'confirm')
            assignments = score_assignments(phase)
            chosen = load(phase, 'extension_roster')['exact_extended_source_ids']
            split_jobs(state, phase, 'extension', [{**assignments[i], 'exclude_native_seeds':
                      native_seeds(screen[i]) + native_seeds(confirmed[i])} for i in chosen], 12)
            publish(state, phase, 'readout_ready', 'Analyze the frozen independent terminal scoring banks')
        if phase['status'] == 'readout_ready':
            from scripts.hs2_early_report import archive
            archive(state, phase)


if __name__ == '__main__':
    control(sys.argv[1] if len(sys.argv) > 1 else 'all')
