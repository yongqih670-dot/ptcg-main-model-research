"""Freeze, execute and seal the matched full-series current-hand experiment."""
import argparse
from collections import Counter, defaultdict
import json
from math import ceil
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import time
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import psutil

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json, read_json, read_series, sha256, utcnow
from ptcg_lab.processes import KillOnCloseJob
from scripts.hs4_register import AUTONOMY, BASE, ref, verify
from scripts.hs4_run_local import save
from scripts.hs4_value_control import JOB_LOCK, LOCK, idle

STUDY = BASE / 'open-hand-bo3-20261128'
WORKER = ROOT / 'scripts/hs4_open_hand_worker.py'
SEARCH = {'worlds': 2, 'candidates': 2, 'continuation_steps': 12, 'minimum_edge': .025}
GIB = 2**30


def load():
    state = read_json(AUTONOMY / 'state.json')
    idle(state)
    return state, state['forward_phases']['HS4']['open_hand_bo3']


def publish(state, phase, status, message):
    phase['status'] = status
    state.update(current_phase=f'HS4_OPEN_HAND_BO3_{status.upper()}', next_action=message)
    save(state)


def bindings():
    official = Path(sys.prefix).resolve() / 'Lib/site-packages/kaggle_environments/envs/cabt'
    files = [Path(__file__).resolve(), WORKER, ROOT / 'scripts/hs4_open_hand_report.py', official / 'cabt.py', official / 'cg/game.py',
             official / 'cg/sim.py']
    files.extend(ROOT / 'ptcg_lab' / name for name in (
        'agents.py', 'evaluate.py', 'hs4_open_hand.py', 'hs3_hand_reset.py', 'hs4_repaired_prior.py',
        'hs4_hand_diagnostic.py', 'hs1_search_agent.py', 'hs2_examples.py', 'hs2_predictor.py',
        'hs2_features.py', 'hs2_model.py', 'hs4_prize_response.py', 'opponent_hand_search.py',
        'hand_belief.py', 'tr17_memory_agent.py', 'tr17_rl_core.py', 'public_agent.py',
        'isolated_policy.py', 'hs1_replay_labels.py', 'volume_statistics.py'))
    return [ref(file) for file in files]


def verify_frozen_inputs(ref_):
    inputs = read_json(verify(ref_))
    for key in ('authority', 'roster', 'prior_schedule', 'windows_native', 'predictor',
                'prior_donor_source', 'card_metadata', 'repair_protocol', 'official_native'):
        verify(inputs[key])
    for spec in [inputs['base'], *(op['policy'] for op in inputs['opponents'])]:
        for name, digest in spec['files'].items():
            if sha256(ROOT / spec['path'] / name) != digest:
                raise ValueError(f'Frozen package differs at {spec["path"]}/{name}')
    return inputs


def authorize(state, seconds, raws):
    path = AUTONOMY / 'policy.json'
    policy = read_json(path)
    used, cap = state['budget_used'], policy['budget']
    before = dict(cap)
    cap['executed_research_experiments_max'] = max(cap['executed_research_experiments_max'],
        used['executed_research_experiments'] + raws + policy['stopping']['new_raw_research_runs_reserved_final'])
    cap['cpu_job_wall_hours_max'] = max(cap['cpu_job_wall_hours_max'],
        ceil((used['cpu_job_wall_hours'] + seconds / 3600 + cap['cpu_job_wall_hours_reserved_final']) * 100) / 100)
    reserve = int(cap['disk_free_gib_min'] * GIB)
    if shutil.disk_usage(ROOT).free < reserve + 5 * GIB or cap['new_workspace_artifacts_gib_max'] - used['new_workspace_artifacts_gib'] < 5:
        raise ValueError('Insufficient local workspace for complete replay retention')
    atomic_json(path, policy)
    return {'before': before, 'after': cap, 'physical_before': shutil.disk_usage(ROOT).free,
            'seconds_requested': seconds, 'raws_requested': raws}, reserve


def task(i, idx, opponent, arm, seed):
    return {'slot': i, 'index': idx, 'seat': idx % 2, 'opponent': opponent, 'arm': arm, 'policy_seed': seed}


def fixture():
    with exclusive(LOCK):
        state, phase = load()
        if phase['status'] not in ('preparing', 'fixture_failed'):
            raise ValueError('Expected a new fixture or the failed fixture awaiting repair')
        inputs = verify_frozen_inputs(phase['inputs'])
        limit = 1800
        budget, reserve = authorize(state, limit, 1)
        tasks = []
        for i, op in enumerate(inputs['opponents']):
            for j, arm in enumerate(('normal', 'open')):
                tasks.append(task(2*i+j, 2*i+i%2, op['opponent_id'], arm, 2026112800))
        name = STUDY / f'FIXTURE_PLAN_{len(phase["runs"]):02d}.json'
        atomic_json(name, {'at': utcnow(), 'inputs': phase['inputs'], 'workers': 2, 'runtime': bindings(),
            'physical_free_floor_bytes': reserve, 'search': SEARCH, 'tasks': tasks, 'budget': budget,
            'max_seconds': limit, 'results_used_for': 'engineering and timing only'})
        phase['fixture_protocol'] = ref(name)
        publish(state, phase, 'fixture_ready', 'Run the independent engineering BO3 fixtures')
        print(json.dumps(phase['fixture_protocol']), flush=True)


def dispatch(mode, block=None):
    clock = time.monotonic()
    with exclusive(LOCK):
        state, phase = load()
        expected = 'fixture_ready' if mode == 'fixture' else 'evaluation_ready'
        if phase['status'] != expected:
            raise ValueError(f'The {mode} job lacks admission')
        protocol = phase['fixture_protocol' if mode == 'fixture' else 'protocol']
        config = read_json(verify(protocol))
        for path in config['runtime']:
            verify(path)
        limit = config['max_seconds'] if mode == 'fixture' else config['block_seconds'][block]
        tasks = config['tasks'] if mode == 'fixture' else config['blocks'][block]
        policy = read_json(AUTONOMY / 'policy.json')
        used, cap = state['budget_used'], policy['budget']
        if (used['executed_research_experiments'] + 1 + policy['stopping']['new_raw_research_runs_reserved_final'] > cap['executed_research_experiments_max']
                or used['cpu_job_wall_hours'] + limit / 3600 > cap['cpu_job_wall_hours_max'] - cap['cpu_job_wall_hours_reserved_final']
                or shutil.disk_usage(ROOT).free < config['physical_free_floor_bytes'] + GIB):
            raise ValueError('No protected budget for the next registered job')
        label = 'fixture' if mode == 'fixture' else f'block-{block:02d}'
        run_id = time.strftime('%Y%m%dT%H%M%SZ', time.gmtime()) + f'_hs4-open-hand-{label}_{uuid4().hex[:6]}'
        output = ROOT / 'runs' / run_id
        output.mkdir()
        deadline = time.time() + limit
        params = output / 'PARAMETERS.json'
        atomic_json(params, {'protocol': protocol, 'mode': mode, 'block': block, 'deadline_unix': deadline})
        identity = {'run_id': run_id, 'pid': os.getpid(), 'created': psutil.Process().create_time(),
                    'compute_kind': 'cpu', 'job_kind': f'HS4_open_hand_{label}', 'limit_seconds': limit}
        with JOB_LOCK.open('x', encoding='utf-8') as lock:
            json.dump(identity, lock)
        atomic_json(output / 'REGISTRATION.json', {'at': utcnow(), 'identity': identity, 'parameters': ref(params)})
        used['executed_research_experiments'] += 1
        state['research_stage']['regular_raw_runs'] += 1
        state.update(active_job=identity, active_run_id=run_id)
        record = {'run_id': run_id, 'mode': mode, 'block': block}
        phase['runs'].append(record)
        publish(state, phase, mode + '_active', 'Wait for the registered whole-BO3 workload')
        print(json.dumps(identity), flush=True)
        failure = None
        code = None
        child = None
        guard = KillOnCloseJob()
        try:
            env = {**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'}
            with (output / 'stdout.log').open('xb') as stdout, (output / 'stderr.log').open('xb') as stderr:
                child = subprocess.Popen([sys.executable, '-B', str(WORKER), str(params)], cwd=ROOT,
                                         env=env, stdout=stdout, stderr=stderr)
                try:
                    guard.assign(child.pid)
                except BaseException:
                    child.terminate()
                    child.wait(timeout=20)
                    raise
                atomic_json(output / 'PROCESS.json', {'pid': child.pid, 'created': psutil.Process(child.pid).create_time()})
                code = child.wait(timeout=max(1, deadline - time.time()))
            if code:
                raise RuntimeError(f'{label} worker returned {code}')
            metrics = ref(output / 'METRICS_INDEX.json')
            result = read_json(verify(metrics))
            if result['complete_BO3'] != len(tasks) or result['protocol'] != protocol:
                raise ValueError('Result did not cover the exact registered scope')
            record['metrics'] = metrics
        except Exception as exc:
            failure = str(exc)
        finally:
            guard.close()
            if child is not None and child.poll() is None:
                child.wait(timeout=20)
            elapsed = time.monotonic() - clock
            attempts = output / 'attempts.json'
            atomic_json(attempts, [{'attempt': 1, 'status': 'failed' if failure else 'complete',
                                    'exit_code': code, 'error': failure, 'counted_execution_seconds': elapsed,
                                    'GPU_seconds': 0}])
            record['attempt'] = ref(attempts)
            used['cpu_job_wall_hours'] += elapsed / 3600
            used['new_workspace_artifacts_gib'] += sum(f.stat().st_size for f in output.rglob('*') if f.is_file())/GIB
            if read_json(JOB_LOCK) != identity:
                raise ValueError('Owned job lock changed')
            state.update(active_job=None, active_run_id=None, last_run_id=run_id)
            publish(state, phase, mode + '_failed' if failure else ('fixture_complete' if mode == 'fixture' else 'evaluation_ready'),
                    'Review the terminal attempt and signed journal')
            JOB_LOCK.unlink()
        if failure:
            raise RuntimeError(failure)
        print(json.dumps(record), flush=True)


def freeze():
    with exclusive(LOCK):
        state, phase = load()
        if phase['status'] != 'fixture_complete':
            raise ValueError('Full fixture acceptance is required')
        inputs = verify_frozen_inputs(phase['inputs'])
        record = phase['runs'][-1]
        receipt = read_json(verify(record['metrics']))
        rows = read_series(verify(receipt['journal']))
        totals = {arm: Counter() for arm in ('normal', 'open')}
        for row in rows:
            totals[row['task']['arm']].update(row['stats'])
        if any(t['scored_grids'] < 1 or t['scored_setup_grids'] < 1 for t in totals.values()) or totals['open']['scored_conditioned_grids'] < 1:
            raise ValueError('Fixture did not exercise the same selector including setup and current-hand conditioning')
        report = STUDY / 'FIXTURE_ACCEPTED.json'
        seconds = read_json(verify(record['attempt']))[0]['counted_execution_seconds']
        atomic_json(report, {'at': utcnow(), 'metrics': record['metrics'], 'complete_BO3': len(rows),
            'verified_preaction_projections': sum(r['fixture_aligned_decisions'] for r in rows),
            'stats': totals, 'elapsed_seconds': seconds, 'official_outcomes_excluded_from_formal': True})
        choices = inputs['opponent_weights']
        if set(choices) != {v['opponent_id'] for v in inputs['opponents']} or sum(round(820*w) for w in choices.values()) != 820:
            raise ValueError('The fixed panel weights do not define the 1640-per-arm allocation')
        blocks = [[] for _ in range(11)]
        index = 0
        for opponent, weight in choices.items():
            for j in range(round(820*weight)):
                for seat in (0, 1):
                    for a, arm in enumerate(('normal', 'open')):
                        blocks[j//10].append(task(2*index+a, index, opponent, arm, 202611280000))
                    index += 1
        shuffler = random.Random(2026112806)
        for block in blocks:
            # Interleave matched allocation slots. The native deal cannot be seeded.
            pairs = [block[i:i+2] for i in range(0, len(block), 2)]
            shuffler.shuffle(pairs)
            block[:] = [task for pair in pairs for task in (pair if shuffler.randrange(2) else pair[::-1])]
        throughput = seconds / len(rows)
        limits = [max(900, ceil(60 + throughput * len(block) * 1.70)) for block in blocks]
        execution = read_json(AUTONOMY / 'policy.json')['execution']
        if max(limits) > execution['job_wall_hours_max'] * 3600:
            raise ValueError('The engineering measurement requires smaller blocks')
        available_memory = psutil.virtual_memory().available
        workers = min(4, execution['cpu_workers_max']) if available_memory >= 8 * GIB else 2
        budget, reserve = authorize(state, sum(limits), len(blocks))
        out = STUDY / 'PREREGISTRATION.json'
        atomic_json(out, {'at': utcnow(), 'inputs': phase['inputs'], 'fixture': ref(report), 'runtime': bindings(),
            'workers': workers, 'memory_available_at_freeze_bytes': available_memory,
            'search': SEARCH, 'physical_free_floor_bytes': reserve, 'blocks': blocks,
            'block_seconds': limits, 'budget': budget, 'complete_BO3_per_arm': 1640,
            'sampling': 'Independent fresh native games, identical public selector and operation budget, frozen opponent weights, half weight per seat.',
            'only_treatment': 'On every actual own action prompt, an unordered current opponent hand multiset may condition the root distribution. Both future decks, unrevealed prizes and stochastic effects are sampled. Opponents see normal observations in separate processes.',
            'primary': 'Official BO3 weighted score, win=1/draw=.5/loss=0. Report raw W-D-L, strict win percentage and weighted score per arm. Open minus normal, independent 20,000 complete BO3 bootstrap draws within each arm, opponent and seat. Also report the weighted strict win contrast using the same strata.',
            'bootstrap_seed': 2026112807, 'stopping': 'Run the complete fixed schedule without outcome monitoring. Preserve every attempt. Technical failures pause the affected block for identity and output reconciliation. Report partial scope explicitly if unrecoverable.'})
        phase['protocol'] = ref(out)
        publish(state, phase, 'evaluation_ready', 'Execute the frozen 3,280 complete BO3 schedule')
        print(json.dumps({'protocol': phase['protocol'], 'fixture': ref(report), 'planned_seconds': sum(limits)}), flush=True)


def evaluate_all():
    state, phase = load()
    config = read_json(verify(phase['protocol']))
    done = {r['block'] for r in phase['runs'] if r['mode'] == 'evaluation' and r.get('metrics')}
    for block in range(len(config['blocks'])):
        if block not in done:
            dispatch('evaluation', block)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('plan-fixture', 'fixture', 'freeze', 'evaluate'))
    options = parser.parse_args()
    if options.mode == 'plan-fixture':
        fixture()
    elif options.mode == 'fixture':
        dispatch('fixture')
    elif options.mode == 'freeze':
        freeze()
    else:
        evaluate_all()
