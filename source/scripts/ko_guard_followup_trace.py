"""Exactly replay the frozen KO-guard banks with passive native action traces."""
from collections import Counter, defaultdict
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from unittest.mock import patch
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import psutil

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json, read_json, utcnow
from ptcg_lab.processes import KillOnCloseJob
from scripts import ko_guard_terminal
from scripts.damage_counter_mechanics import components
from scripts.hs4_action_loss_control import authorize
from scripts.hs4_register import AUTONOMY, ref, verify
from scripts.hs4_run_local import save
from scripts.ko_guard_terminal_control import load_banks, paired
from scripts.looking_prior_control import GIB, JOB_LOCK, LOCK, state_for_study
from scripts.split_ko_trace_worker import ObservedEngine, factual_trace, save_gzip

STAGE = 'DH6_KO_FOLLOWUP'
STUDY = AUTONOMY / 'activations/DH6-ko-target-followup-20261205'


def publish(state, phase, status, message):
    phase['status'] = status
    state.update(current_phase=f'{STAGE}_{status.upper()}', next_action=message)
    save(state)
    latest = AUTONOMY / 'latest-continuation.json'
    content = read_json(latest)
    content[STAGE] = phase
    atomic_json(latest, content)


def freeze(state):
    phases = state['forward_phases']
    parent = phases['DH6_KO_GUARD']
    if STAGE in phases or parent['status'] != 'terminal_evidence_archived_no_admission':
        raise ValueError('The old terminal decision must already be archived')
    old = read_json(verify(parent['protocol']))
    terminal = read_json(verify(parent['development_result']))
    labels = read_json(verify(parent['label_protocol']))
    subjects = {(c['task']['id'], c['step']): c for c in labels['cases'] if c['stratum'] == 'guarded_change'}
    banks = load_banks(parent, 'label')
    if len(subjects) != 33:
        raise ValueError('The ex-ante 33-change source denominator changed')
    cases, other_positive = [], []
    for case_key, subject in sorted(subjects.items()):
        reference = sorted(banks[(*case_key, 'public')], key=lambda row: row['batch'])
        if [len(row['pairs']) for row in reference] != [16, 16]:
            raise ValueError('The original two independent score banks are missing')
        metrics = paired([row for bank in reference for row in bank['pairs']], 'guarded', 'base')
        point = metrics['paired_point'][0]
        stable = bool(point >= old['gates']['changed_action_min'] and metrics['conservative_95'][0] > 0 and
                      all(paired(bank['pairs'], 'guarded', 'base')['paired_point'][0] > 0 for bank in reference))
        if point > 0 and not stable:
            other_positive.append({'task': subject['task'], 'step': subject['step'], 'metric': metrics})
            continue
        group = 'stable_positive' if stable else 'negative_point' if point < 0 else 'tied_point'
        cases.append({'source': subject, 'group': group, 'old_metrics': metrics, 'banks': reference})
    counts = Counter(c['group'] for c in cases)
    if counts != {'stable_positive': 2, 'negative_point': 10, 'tied_point': 13} or len(other_positive) != 8:
        raise ValueError(f'The replay roster classes differ from the sealed study: {counts}')
    if terminal['both_public_banks_robust_positive'] != 2:
        raise ValueError('The old directional admission result changed')
    files = [*old['runtime'], *labels['runtime'], ref(Path(__file__).resolve()),
             ref(ROOT / 'scripts/split_ko_trace_worker.py')]
    runtime = list({item['path']: item for item in files}.values())
    for item in runtime:
        verify(item)
    prior_use = dict(state['budget_used'])
    budget = authorize(state, 1, 14400)
    STUDY.mkdir(exist_ok=True)
    path = STUDY / 'TRACE_PROTOCOL.json'
    atomic_json(path, {'at': utcnow(), 'parent_phase': parent['decision_receipt'], 'parent_protocol': parent['protocol'],
                       'parent_labels': parent['label_protocol'], 'calibration': old['calibration'],
                       'runtime': runtime, 'cases': cases, 'other_positive_cases': other_positive, 'counts': counts,
                       'expected_pairs': 800, 'wall_seconds': 14400, 'budget': budget,
                       'scope': 'Exact original simulation branches. Replay all two stable positives, all ten negative point sources, and all thirteen zero point controls. Weak positive sources stay in the public-feature coverage check without added traces. Negative point labels are descriptive. All of these complete sources are old development, along with all derived worlds.',
                       'readout': 'Require exact original seeds and each archived arm outcome, next-opponent-prize flag, native immediate KO, and steps. Record the full allocation, actual attacks and switches, prize exchange, our next legal/used attack and resource development. Short terminal lines are absorbing. Compare only shared milestones. All observed trajectory associations remain conditional on the full action change. Causal claims about a particular later step require their own intervention.',
                       'next_phase': 'Before a new official source is generated, select at most one root-visible condition on the unchanged guarded allocation, verify it in the old positive, negative, tie and full old census, and bind new source schedule, scoring budget and original gates.'})
    phase = {'protocol': ref(path), 'runs': [], 'initial_budget': prior_use}
    phases[STAGE] = phase
    state['budget_used']['new_workspace_artifacts_gib'] += path.stat().st_size / GIB
    publish(state, phase, 'trace_ready', 'Run exactly the 25 registered old paired trace cases')
    print(phase['protocol'], dict(counts), flush=True)


def replay(item, runtime, engine, prior, binding, out, check):
    case = item['source']
    traces = defaultdict(list)
    raw = factual_trace(case)
    actual = save_gzip(out / 'ACTUAL_SOURCE.json.gz', raw)
    original = ko_guard_terminal.branch

    def instrument(engine, root, origin, first, actor, opponent, rule, seed, check, full, history):
        observed = ObservedEngine(engine)
        try:
            return original(observed, root, origin, first, actor, opponent, rule, seed, check, full, history)
        finally:
            traces[seed].append({'root': observed.before, 'events': observed.events})

    safe_ref = []

    def commit(fresh):
        old = item['banks'][fresh['batch']]
        if fresh != old:
            raise ValueError(f"Replay score mismatch for {case['task']['id']} root {case['step']} bank {fresh['batch']}")
        programs = {key: tuple(case['proof']['programs'].get(key, ())) for key in ko_guard_terminal.ARMS}
        unique = list(dict.fromkeys(programs.values()))
        new = []
        for world in fresh['pairs']:
            pair = traces.pop(world['seed'])
            if len(pair) != len(unique) or not all(trace['root'] for trace in pair):
                raise ValueError('The passive recorder failed to recover a paired action chain')
            new.append({'seed': world['seed'], 'replayed': [world['arms'][key] for key in ('base', 'guarded')],
                        'traces': [pair[unique.index(programs[key])] for key in ('base', 'guarded')]})
        path = save_gzip(out / f'BANK_{fresh["batch"]}.json.gz', {'task': case['task'], 'step': case['step'], 'pairs': new})
        safe_ref.append(path)
        atomic_json(out / 'PROGRESS.json', {'task_id': case['task']['id'], 'cases': 1, 'verified_pairs': 16 * len(safe_ref)})

    with patch.object(ko_guard_terminal, 'branch', instrument):
        item_result = ko_guard_terminal.score(case, runtime, engine, prior, binding, 16, check, commit)
    if item_result['worlds'] != 32 or traces or len(safe_ref) != 2:
        raise ValueError('Tracing did not account for all saved worlds')
    proof = out / 'RESULT.json'
    atomic_json(proof, {'task': case['task'], 'step': case['step'], 'group': item['group'], 'actual': actual,
                        'original_summary_matches': 32, 'paired_chains': 32, 'banks': safe_ref})
    return ref(proof)


def worker(cfg_path):
    cfg = read_json(cfg_path)
    plan = read_json(verify(cfg['protocol']))
    for resource in plan['runtime']:
        verify(resource)
    calibration = read_json(verify(plan['calibration']))
    binding = read_json(verify(calibration['official_formal_binding']))
    runtime, engine, prior = components(calibration)

    def check():
        if time.time() >= cfg['deadline'] - 30:
            raise TimeoutError('The exact paired replay reached its fixed wall clock deadline')

    references = []
    for item in cfg['slots']:
        case = plan['cases'][item]
        path = cfg_path.parent / f'case-{item:02d}'
        path.mkdir()
        references.append(replay(case, runtime, engine, prior, binding, path, check))
    atomic_json(cfg_path.parent / 'RESULT.json', {'cases': references})


def schedule(plan, lanes):
    # Greedy load balance based only on recorded branch step counts.
    loads = [0] * lanes
    columns = [[] for _ in range(lanes)]
    lengths = [sum(pair['arms'][name].get('steps', 0) for bank in item['banks'] for pair in bank['pairs']
                   for name in ('base', 'guarded')) for item in plan['cases']]
    for index in sorted(range(len(lengths)), key=lambda i: -lengths[i]):
        owner = min(range(lanes), key=lambda i: loads[i])
        columns[owner].append(index)
        loads[owner] += lengths[index]
    return columns


def launch(state, phase):
    if phase['status'] != 'trace_ready':
        raise ValueError('An existing replay tranche owns this protocol')
    plan = read_json(verify(phase['protocol']))
    started = time.monotonic()
    limit = plan['wall_seconds']
    lanes = 6 if psutil.virtual_memory().available >= 13 * GIB else 4
    if psutil.virtual_memory().available < 8 * GIB:
        raise OSError('Shared host memory is below the recorded worker floor')
    deadline = time.time() + limit
    name = time.strftime('%Y%m%dT%H%M%SZ', time.gmtime()) + '_ko-guard-followup_' + uuid4().hex[:6]
    output = ROOT / 'runs' / name
    output.mkdir()
    job = {'run_id': name, 'pid': os.getpid(), 'created': psutil.Process().create_time(), 'compute_kind': 'cpu',
           'job_kind': 'DH6_followup_exact_trace', 'workers': lanes, 'limit_seconds': limit}
    with JOB_LOCK.open('x', encoding='utf-8') as file:
        json.dump(job, file)
    run = {'run_id': name, 'mode': 'trace'}
    phase['runs'].append(run)
    atomic_json(output / 'REGISTRATION.json', {'at': utcnow(), 'identity': job, 'protocol': phase['protocol'], 'deadline': deadline})
    used = state['budget_used']
    used['executed_research_experiments'] += 1
    state['research_stage']['regular_raw_runs'] += 1
    state.update(active_job=job, active_run_id=name)
    publish(state, phase, 'trace_active', 'Monitor the owned exact native traces without changing the programs or banks')
    print(job, flush=True)
    isolate = KillOnCloseJob()
    children, failure = [], None
    try:
        environment = {**os.environ, 'PYTHONDONTWRITEBYTECODE': '1', 'CUDA_VISIBLE_DEVICES': '', 'OMP_NUM_THREADS': '1',
                       'MKL_NUM_THREADS': '1', 'OPENBLAS_NUM_THREADS': '1'}
        for index, slots in enumerate(schedule(plan, lanes)):
            home = output / f'lane-{index:02d}'
            home.mkdir()
            cfg = home / 'PARAMETERS.json'
            atomic_json(cfg, {'protocol': phase['protocol'], 'deadline': deadline, 'slots': slots})
            with (home / 'stdout.log').open('xb') as stdout, (home / 'stderr.log').open('xb') as stderr:
                process = subprocess.Popen([sys.executable, '-B', str(Path(__file__).resolve()), 'worker', str(cfg)],
                                           cwd=ROOT, env=environment, stdout=stdout, stderr=stderr)
                children.append((process, home))
                try:
                    isolate.assign(process.pid)
                except BaseException:
                    process.terminate()
                    process.wait(timeout=20)
                    raise
            atomic_json(home / 'PROCESS.json', {'pid': process.pid, 'created': psutil.Process(process.pid).create_time()})
        while any(process.poll() is None for process, _ in children):
            if time.time() >= deadline:
                raise TimeoutError('Native replay hard deadline')
            if any(process.poll() not in (None, 0) for process, _ in children):
                raise RuntimeError('A trace worker exited early')
            time.sleep(2)
        proofs = [item for process, home in children if process.returncode == 0
                  for item in read_json(home / 'RESULT.json')['cases']]
        finished = [read_json(verify(item)) for item in proofs]
        expected = {(c['source']['task']['id'], c['source']['step']) for c in plan['cases']}
        if len(finished) != 25 or {(r['task']['id'], r['step']) for r in finished} != expected or any(
                r['paired_chains'] != 32 or r['original_summary_matches'] != 32 for r in finished):
            raise ValueError('Every one of the 25 roots must retain its exact 32 archived seed pairs')
        result = STUDY / 'TRACE_RECEIPT.json'
        atomic_json(result, {'at': utcnow(), 'protocol': phase['protocol'], 'source_proofs': proofs,
                             'pairs': sum(row['paired_chains'] for row in finished), 'new_BO3': 0})
        phase['trace_receipt'] = run['result'] = ref(result)
    except Exception as exc:
        failure = str(exc)
    finally:
        isolate.close()
        for process, _ in children:
            if process.poll() is None:
                process.wait(timeout=20)
        elapsed = time.monotonic() - started
        attempt = output / 'attempts.json'
        atomic_json(attempt, [{'status': 'failed' if failure else 'complete', 'failure': failure, 'counted_execution_seconds': elapsed}])
        run['attempt'] = ref(attempt)
        used['cpu_job_wall_hours'] += elapsed / 3600
        used['new_workspace_artifacts_gib'] += (sum(f.stat().st_size for f in output.rglob('*') if f.is_file()) +
            (verify(run['result']).stat().st_size if 'result' in run else 0)) / GIB
        if read_json(JOB_LOCK) != job:
            raise ValueError('The trace job lease identity changed')
        state.update(active_job=None, active_run_id=None, last_run_id=name)
        publish(state, phase, 'trace_failed' if failure else 'trace_complete', 'Use old paired action chains for one public rule')
        JOB_LOCK.unlink()
    if failure:
        raise RuntimeError(failure)
    print(phase['trace_receipt'], flush=True)


if __name__ == '__main__':
    mode = sys.argv[1]
    if mode == 'worker':
        worker(Path(sys.argv[2]).resolve())
    elif mode == 'start':
        with exclusive(LOCK):
            state = state_for_study()
            if STAGE not in state['forward_phases']:
                freeze(state)
            launch(state, state['forward_phases'][STAGE])
    else:
        raise ValueError(mode)
