"""Rank public opportunities and apply the registered complete-source gates."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys
import time

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json, read_json, utcnow
from scripts.hs4_action_loss_control import STUDY, load, publish, rows
from scripts.hs4_register import priority, ref, verify
from scripts.hs4_value_control import LOCK

SPLITS = ('discovery', 'replication')
JUDGES = ('old', 'rule')


def stratum(row):
    return row['opponent_id'], row['candidate_seat']


def rate_summary(statistics, weights, config):
    """Bootstrap complete-source binary indicators independently by physical seat and opponent."""
    rng = np.random.default_rng(config['seed'])
    value = np.zeros(5)
    samples = np.zeros((config['reps'], 5))
    for (opponent, _), matrix in sorted(statistics.items()):
        v = np.array(matrix, dtype=float)
        n = len(v)
        weight = weights[opponent] / 2
        value += weight * v.mean(axis=0)
        for start in range(0, len(samples), 500):
            idx = rng.integers(0, n, size=(min(500, len(samples)-start), n))
            samples[start:start+len(idx)] += weight * v[idx].mean(axis=1)
    return {key: {'point': float(value[i]), 'CI95': np.quantile(samples[:, i], [.025, .975]).tolist()}
            for i, key in enumerate(('any_opportunity', 'change', 'coupling_score_ceiling', 'win_with_change', 'loss_with_change'))}


def adjusted_loss_excess(cells, nontrailing=False):
    num = denom = 0.
    support = total = 0
    for key, counts in cells.items():
        prize_state = key[3]
        if nontrailing and prize_state > 0:
            continue
        wins, losses = counts['win'], counts['loss']
        total += wins + losses
        if wins and losses:
            common = 2*wins*losses/(wins+losses)
            num += common * (counts['loss_risk']/losses - counts['win_risk']/wins)
            denom += common
            support += wins + losses
    return {'point': num/denom if denom else None, 'overlap': support/total if total else 0.,
            'opportunities_on_common_support': support, 'opportunities_total': total}


def describe(sources, family, weights, config):
    strata = defaultdict(list)
    match = defaultdict(Counter)
    cells, by_result = defaultdict(Counter), defaultdict(Counter)
    by_setup, candidates = Counter(), []
    total_events = total_changes = 0
    for row in sources:
        opponent, seat = key = stratum(row)
        events = [item for item in row['events'] if item['family'] == family]
        changed = [item for item in events if item['risk']]
        will_change = bool(changed)
        if will_change:
            candidates.append((row, changed[0]))
        by_result[row['result']].update(source_BO3=1, opportunity_BO3=int(bool(events)), changed_BO3=int(will_change))
        ceiling = (1. if row['result'] == 'loss' else .5 if row['result'] == 'draw' else 0.) if will_change else 0.
        strata[key].append([bool(events), will_change, ceiling, will_change and row['result']=='win', will_change and row['result']=='loss'])
        cells[key].update(source_BO3=1, opportunity_BO3=int(bool(events)), changed_BO3=int(will_change))
        total_events += len(events)
        total_changes += len(changed)
        unique = {}
        for event in events:
            when = (event['round'], event['turn'])
            earlier = unique.get(when)
            if earlier is None or event['risk'] and not earlier['risk']:
                unique[when] = event
        for event in unique.values():
            risk = event['risk']
            by_setup['before_turn_1' if event['turn'] == 0 else 'normal_turn'] += risk
            game = event['game']
            if game != 'draw':
                group = match[opponent, seat, *event['position']]
                group[game] += 1
                group[game+'_risk'] += risk
    return {'source_BO3': len(sources), 'changed_sources': len(candidates), 'raw_opportunities': total_events,
            'raw_actual_differences': total_changes, 'rates': rate_summary(strata, weights, config),
            'matched_game_loss_excess': adjusted_loss_excess(match),
            'matched_game_loss_excess_not_trailing': adjusted_loss_excess(match, nontrailing=True),
            'by_actual_BO3_result': by_result, 'changes_by_turn_context': by_setup,
            'by_cell': [{'opponent': op, 'seat': seat, **count} for (op, seat), count in sorted(cells.items())]}, candidates


def sample_first_roots(events, family, split, limit):
    groups = defaultdict(list)
    for row, root in events:
        groups[stratum(row)].append((row, root))
    for bucket in groups.values():
        bucket.sort(key=lambda record: priority(f'2026112820:{split}:{family}:{record[0]["source_SHA256"]}'), reverse=True)
    chosen = []
    while len(chosen) < limit and any(groups.values()):
        for key in sorted(groups):
            if groups[key] and len(chosen) < limit:
                chosen.append(groups[key].pop())
    return chosen


def rank():
    start = time.monotonic()
    with exclusive(LOCK):
        state, phase = load()
        if phase['status'] != 'census_complete':
            raise ValueError('The census job is incomplete or ranking already exists')
        protocol = read_json(verify(phase['protocol']))
        results = rows(read_json(verify(phase['census_metric']))['journal'])
        input_panel = read_json(verify(phase['inventory']))
        if len({r['public_trajectory_SHA256'] for r in results}) != 1536 or any(key not in r for r in results for key in ('events','split')):
            raise ValueError('Census does not represent all unique development sources')
        reports = {}
        events = {}
        weights, settings = protocol['weights'], protocol['selection']
        for family in protocol['families']:
            reports[family], events[family] = {}, {}
            for split in SPLITS:
                cohort = [row for row in results if row['split'] == split]
                summary, candidates = describe(cohort, family, weights, protocol['bootstrap'])
                reports[family][split] = summary
                events[family][split] = candidates

        def eligible(family):
            d, r = (reports[family][k] for k in SPLITS)
            if d['rates']['change']['point'] < settings['minimum_discovery_exposure_rate'] or r['rates']['change']['point'] < settings['minimum_replication_exposure_rate']:
                return False
            opposing = {cell['opponent'] for cell in r['by_cell'] if cell['changed_BO3']}
            return (len(opposing) >= settings['minimum_opponents'] and all(
                sum(cell['changed_BO3'] for cell in r['by_cell'] if cell['seat'] == seat) >= settings['minimum_per_seat_replication']
                for seat in (0, 1)))

        def order(family):
            d = reports[family]['discovery']
            change = d['rates']['change']['point']
            effect = d['matched_game_loss_excess']['point'] or 0.
            return change*(.025+max(0., effect)), change, -protocol['families'].index(family)

        ranked = sorted((family for family in reports if eligible(family)), key=order, reverse=True)[:settings['max_families']]
        panel = {}
        for family in ranked:
            for split in SPLITS:
                limit = settings[split+'_pairs_per_family']
                for row, root in sample_first_roots(events[family][split], family, split, limit):
                    key = row['source_SHA256']
                    panel.setdefault(key, {**{k:v for k,v in row.items() if k != 'events'}, 'roots': []})['roots'].append(root)
        target = STUDY/'CENSUS_RESULTS.json'
        out = STUDY/'PAIR_PANEL.json'
        atomic_json(out, {'at': utcnow(), 'subjects': sorted(panel.values(), key=lambda r: (r['cohort'], r['series_id'])),
                          'archives': input_panel['archives'], 'decks': input_panel['decks']})
        atomic_json(target, {'at': utcnow(), 'proof': phase['census_metric'], 'development_BO3': len(results),
            'ranked_for_native': ranked, 'families': reports, 'result_counts': Counter(r['result'] for r in results),
            'first_change_sources_for_pairs': Counter(r['family'] for row in panel.values() for r in row['roots']),
            'pair_panel': ref(out), 'native_scores_opened': 0})
        phase.update(census=ref(target), pair_panel=ref(out))
        state['budget_used']['cpu_job_wall_hours'] += (time.monotonic()-start)/3600
        state['budget_used']['new_workspace_artifacts_gib'] += (out.stat().st_size+target.stat().st_size)/2**30
        publish(state, phase, 'pairs_ready' if ranked else 'no_pairs_admitted', 'Evaluate the first divergent legal action in the frozen common-world panel')
        print(json.dumps({'census': phase['census'], 'ranked_for_native': ranked,
            'exposure_percent': {family: [round(100*reports[family][k]['rates']['change']['point'], 2) for k in SPLITS] for family in reports},
            'selected_pair_roots': read_json(target)['first_change_sources_for_pairs']}), flush=True)


def vectors(banks, judges, worlds):
    sums = np.zeros(6)
    for judge in judges:
        options = banks.get(judge, [])
        if options and len(options) != worlds:
            raise ValueError('Mutable world count in score journal')
        for item in options or [{} for _ in range(worlds)]:
            a, b = item.get('A'), item.get('alternative')
            if a is not None and b is not None:
                sums[0] += b-a
                sums[1] += 1
            sums[2] += (b if b is not None else 0.) - (a if a is not None else 1.)
            sums[3] += (b if b is not None else 1.) - (a if a is not None else 0.)
            sums[4] += int(item.get('status') == 'native_legal')
            sums[5] += 1
    if sums[5] != len(judges)*worlds:
        raise ValueError('One root failed to retain all unknown outcomes')
    return sums/sums[5]


def summarize_pairs(roots, descriptives, weights, cfg, judges=JUDGES, splits=SPLITS):
    weighted = np.zeros(6)
    boot = np.zeros((cfg['bootstrap']['reps'], 6))
    rng = np.random.default_rng(cfg['bootstrap']['seed'])
    partitions = defaultdict(list)
    for source, root in roots:
        if source['split'] in splits:
            partitions[source['split'], *stratum(source)].append(vectors(root['banks'], judges, cfg['native']['worlds_per_judge']))
    mass = 0.
    for split in splits:
        d = descriptives[split]
        split_weight = d['source_BO3'] / sum(descriptives[key]['source_BO3'] for key in splits)
        for cell in d['by_cell']:
            if not cell['changed_BO3']:
                continue
            opponent, seat = cell['opponent'], cell['seat']
            cell_mass = split_weight * weights[opponent] / 2 * cell['changed_BO3']/cell['source_BO3']
            mass += cell_mass
            if (split, opponent, seat) not in partitions:
                fallback = np.array([0.,0.,-1.,1.,0.,1.])
                weighted += cell_mass*fallback
                boot += cell_mass*fallback
                continue
            data = np.array(partitions[split, opponent, seat])
            weighted += cell_mass*data.mean(axis=0)
            n = len(data)
            for j in range(0, len(boot), 500):
                choice = rng.integers(0, n, size=(min(500, len(boot)-j), n))
                boot[j:j+len(choice)] += cell_mass*data[choice].mean(axis=1)
    if not mass:
        return None
    good = boot[:,1] > 0
    return {'point_on_scored_pairs': float(weighted[0]/weighted[1]) if weighted[1] else None,
        'CI95_on_scored_pairs': np.quantile(boot[good,0]/boot[good,1], [.025,.975]).tolist() if good.any() else None,
        'identification_bounds': (weighted[2:4]/mass).tolist(),
        'conservative_CI95': [float(np.quantile(boot[:,2]/mass,.025)),float(np.quantile(boot[:,3]/mass,.975))],
        'conservative_CI98_33': [float(np.quantile(boot[:,2]/mass,.05/6)),float(np.quantile(boot[:,3]/mass,1-.05/6))],
        'uncensored_coverage': float(weighted[1]/mass), 'native_legal_coverage': float(weighted[4]/mass),
        'weighted_exposure': mass, 'all_source_truncation_bounds': weighted[2:4].tolist(),
        'scoring_source_BO3': sum(map(len,partitions.values()))}


def outcome():
    start = time.monotonic()
    with exclusive(LOCK):
        state, phase = load()
        if phase['status'] not in ('pairs_complete', 'no_pairs_admitted'):
            raise ValueError('The paired workload is still pending')
        cfg = read_json(verify(phase['protocol']))
        census = read_json(verify(phase['census']))
        native_metrics = read_json(verify(phase['pairs_metric'])) if phase.get('pairs_metric') else None
        scored = rows(native_metrics['journal']) if native_metrics else []
        estimated = {}
        weights, gates = cfg['weights'], cfg['gates']
        for family in census['ranked_for_native']:
            roots = [(source, root) for source in scored for root in source['roots'] if root['family'] == family]
            stats = census['families'][family]
            mixed = summarize_pairs(roots, stats, weights, cfg)
            judges = {judge: summarize_pairs(roots, stats, weights, cfg, judges=(judge,)) for judge in JUDGES}
            cohorts = {split: summarize_pairs(roots, stats, weights, cfg, splits=(split,)) for split in SPLITS}
            def value(row):
                return row['point_on_scored_pairs'] if row and row['point_on_scored_pairs'] is not None else -1.
            ceiling = sum(stats[split]['rates']['coupling_score_ceiling']['point'] * stats[split]['source_BO3']
                          for split in SPLITS)/census['development_BO3']
            eligible = {'practical_gain': value(mixed)>=gates['minimum_difference'],
                'native_legal': mixed['native_legal_coverage']>=gates['minimum_native_coverage'],
                'terminal_coverage': mixed['uncensored_coverage']>=gates['minimum_pair_terminal_coverage'],
                'clustered_lower_bound': mixed['conservative_CI98_33'][0]>0,
                'both_responders': all(value(item)>0 for item in judges.values()),
                'both_development_cohorts': all(value(item)>0 for item in cohorts.values()),
                'field_exposure': mixed['weighted_exposure']>=gates['minimum_total_changed_source_coverage'],
                'formal_headroom': ceiling>=gates['minimum_formal_possible_gain']}
            estimated[family] = {'combined': mixed, 'judges': judges, 'splits': cohorts, 'gates': eligible,
                'pass': all(eligible.values()), 'formal_score_coupling_ceiling': ceiling}
        admitted = max((family for family, row in estimated.items() if row['pass']),
            key=lambda family: estimated[family]['combined']['weighted_exposure']*estimated[family]['combined']['conservative_CI98_33'][0], default=None)
        path = STUDY/'DEVELOPMENT_DECISION.json'
        atomic_json(path, {'at': utcnow(), 'protocol': phase['protocol'], 'census': phase['census'], 'native': phase.get('pairs_metric'),
            'estimates': estimated, 'frozen_candidate': admitted, 'original_A_exact_action_calls': sum(r['A_exact_replay_calls'] for r in scored),
            'fresh_independent_opened_BO3': 0, 'formal_BO3': 0})
        phase['decision'] = ref(path)
        state['budget_used']['cpu_job_wall_hours'] += (time.monotonic()-start)/3600
        state['budget_used']['new_workspace_artifacts_gib'] += path.stat().st_size/2**30
        publish(state, phase, 'independent_planning' if admitted else 'negative_development',
                'Freeze the independent source gate' if admitted else 'Seal the negative development study')
        print(json.dumps({'decision': phase['decision'], 'admitted': admitted,
                         'gates': {k:v['gates'] for k,v in estimated.items()}}), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('rank', 'outcome'))
    if parser.parse_args().mode == 'rank':
        rank()
    else:
        outcome()
