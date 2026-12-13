"""Compare frozen A-branch prize forecasts with factual results from the same roots."""
from collections import defaultdict
from contextlib import ExitStack
import json
import os
from pathlib import Path
import sys
import time
from zipfile import ZipFile

os.environ['OPENBLAS_NUM_THREADS'] = '1'
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ptcg_lab.hs1_replay_labels import extract_aligned
from ptcg_lab.io import atomic_json, read_json, utcnow
from scripts.hs4_diagnostic import source_episode
from scripts.hs4_register import AUTONOMY, BASE, ref, verify


def summary(strata, weights):
    """Bootstrap complete BO3 source clusters within each opponent and seat."""
    rng = np.random.default_rng(2026112323)
    point = np.zeros(6)
    resamples = np.zeros((20_000, 6))
    for (opponent, _), rows in sorted(strata.items()):
        rows = np.asarray(rows, dtype=np.float64)
        each = weights[opponent] / (2 * len(rows))
        point += each * rows.sum(axis=0)
        counts = rng.multinomial(len(rows), [1 / len(rows)] * len(rows), size=20_000)
        resamples += each * counts @ rows
    valid = resamples[:, -1] > 0
    names = ('forecast_pickup', 'observed_pickup', 'pickup_bias', 'forecast_prizes', 'observed_prizes')
    return {name: {'mean': float(point[i] / point[-1]),
                   'CI95': np.quantile(resamples[valid, i] / resamples[valid, -1], [.025, .975]).tolist()}
            for i, name in enumerate(names)} if point[-1] else {}


def audit():
    began = time.monotonic()
    state = read_json(AUTONOMY / 'state.json')
    phase = state['forward_phases']['HS4']['retest']
    result = read_json(verify(phase['analysis']))
    if state['active_job'] or (AUTONOMY / 'job.lock').exists() or result['decision']['route'] != 'opponent_response_and_branch_value':
        raise ValueError('Prize audit requires the closed retest and its response/value decision')
    roster = read_json(verify(phase['roster']))
    rows = list(map(json.loads, verify(phase['diagnostic_journal']).read_bytes().splitlines()))
    excluded = set(result['duplicate_source_slots_excluded'])
    records = []
    by_group = {'all': defaultdict(list), 'pressure_Judge': defaultdict(list)}
    with ExitStack() as stack:
        archives = [stack.enter_context(ZipFile(ROOT / item['path'])) for item in roster['source_archives']]
        for row in rows:
            if row['series_id'] in excluded:
                continue
            if time.monotonic() - began > 600:
                raise TimeoutError('Bounded offline prize audit exceeded ten minutes')
            stratum = (row['opponent_id'], row['candidate_seat'])
            local = {group: np.zeros(6) for group in by_group}
            for group in by_group:
                by_group[group][stratum].append(local[group])
            if not row['roots']:
                continue
            source, replay = source_episode(archives, row)
            if source != row['source_SHA256']:
                raise ValueError('Factual A-route source does not match the archived simulated root')
            aligned, _ = extract_aligned(replay, source, native_archive=True)
            seat = row['candidate_seat']
            targets = {actor['step']: target for actor, target in aligned if actor['seat'] == seat}
            frames = replay['steps'][0][0]['visualize']
            for root in row['roots']:
                a_choice = str(root['choices']['A'])
                branch = root['banks'].get('current_hand', {}).get(a_choice, [])
                forecasts = [world['opp_prizes_collected'] for world in branch if world['opp_prizes_collected'] is not None]
                if len(forecasts) != 8:
                    continue
                target = targets[root['step']]
                if target['public_sha256'] != root['public_root_sha256']:
                    raise ValueError('Observed and simulated roots are not identical')
                start = target['visual_index']
                terminal = target['terminal_visual_index']
                first = frames[start]['current']
                last = next(frames[i]['current'] for i in range(start + 1, terminal + 1)
                            if i == terminal or frames[i]['current']['turn'] >= first['turn'] + 2)
                actual = len(first['players'][1-seat]['prize']) - len(last['players'][1-seat]['prize'])
                event = float(actual > 0)
                predicted = sum(value > 0 for value in forecasts) / 8
                mean_prizes = sum(forecasts) / 8
                distances = root['weight'] * np.array([predicted, event, predicted - event, mean_prizes, actual, 1.])
                local['all'] += distances
                if root['high_pressure_judge']:
                    local['pressure_Judge'] += distances
                records.append({'series_id': row['series_id'], 'root_step': root['step'], 'root_public_sha256': target['public_sha256'],
                    'A_action_sha256': target['action_sha256'], 'observed_prizes': actual, 'forecast_prizes_by_world': forecasts,
                    'high_pressure_judge': root['high_pressure_judge']})
    report = {'at': utcnow(), 'analysis': phase['analysis'], 'journal': phase['diagnostic_journal'], 'auditor': ref(Path(__file__)),
              'covered_sources': len({row['series_id'] for row in records}), 'roots_with_eight_prize_forecasts': len(records),
              'estimates': {group: summary(strata, roster['opponent_weights']) for group, strata in by_group.items()},
              'scope': 'Fixed frozen A root and factual continuation, compared to exact-current-hand simulator with independent future draws. This probes the simulator as a whole and does not identify a causal error in an individual policy.',
              'records': records, 'counted_CPU_seconds': time.monotonic() - began}
    atomic_json(BASE / 'repair-retest-20261122/FACTUAL_RESPONSE_AUDIT.json', report)
    print(json.dumps({key: report[key] for key in ('covered_sources', 'roots_with_eight_prize_forecasts', 'estimates', 'counted_CPU_seconds')}))


if __name__ == '__main__':
    audit()
