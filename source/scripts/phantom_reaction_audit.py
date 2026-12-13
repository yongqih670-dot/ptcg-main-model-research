"""Replay archived Phantom Dive attachment pairs with passive public traces."""
from collections import Counter, defaultdict
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import psutil

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.hs4_replay_audit import decision_view
from ptcg_lab.io import append_series, atomic_json, read_json, utcnow
from ptcg_lab.opponent_hand_search import Rollout
from ptcg_lab.phantom_active_energy import choose_active_energy
from ptcg_lab.processes import KillOnCloseJob
from scripts.damage_counter_expansion import ledger
from scripts.damage_counter_mechanics import components
from scripts.decision_opportunity_probe import clone
from scripts.hs4_action_loss_control import authorize
from scripts.hs4_register import AUTONOMY, ref, verify
from scripts.hs4_run_local import save
from scripts.looking_action_worker import BranchOpponent
from scripts.looking_prior_control import GIB, JOB_LOCK, LOCK, state_for_study
from scripts.panel_response_worker import branch, native_root, source_context
from scripts.phantom_active_control import STAGE as PARENT
from scripts.phantom_active_worker import PassiveWindow, load_context
from scripts.split_ko_trace_worker import chosen, log_entries, observed, save_gzip

STAGE = 'DH6_PHANTOM_REACTION'
STUDY = AUTONOMY/'activations/DH6-phantom-reaction-20261206'


def publish(state, phase, status, next_action):
    phase['status'] = status
    state.update(current_phase=f'{STAGE}_{status.upper()}', next_action=next_action)
    save(state)
    latest = AUTONOMY/'latest-continuation.json'
    data = read_json(latest)
    data[STAGE] = phase
    atomic_json(latest, data)


class PublicReaction(PassiveWindow):
    def __init__(self, engine, origin):
        super().__init__(engine, origin)
        self.events = []
        self.root = None

    def step(self, state, action):
        before = state['observation']
        after = super().step(state, action)
        if before['current']['turn'] <= self.turn + 2:
            public = observed(before)
            if self.root is None:
                self.root = public
            self.events.append({'selected': chosen(before, action), 'after': observed(after['observation']),
                                'logs': log_entries(after['observation'].get('logs'))})
        return after


def priority(source, batch, seed):
    return hashlib.sha256(f'{source}:{batch}:{seed}:reaction-matched-control'.encode()).hexdigest()


def freeze(state):
    old = state['forward_phases'][PARENT]
    if old['status'] != 'archived_no_admission':
        raise ValueError('The old attachment study must be sealed before its paired audit')
    result = read_json(verify(old['terminal_result']))
    roster = read_json(verify(old['labels']))
    archived = {(r['task']['id'], r['step']): r['banks'] for r in result['details']}
    slots = []
    population, selected = Counter(), Counter()
    for case in roster['cases']:
        banks = ledger(archived[case['task']['id'], case['step']])
        chosen_pairs = {}
        for bank in banks:
            groups = defaultdict(list)
            for pair in bank['pairs']:
                a, b = (pair['arms'][tag]['opponent_prize'] for tag in ('base', 'guarded'))
                group = f'{a}{b}'
                groups[group].append(pair)
                population[group] += 1
            row = [(pair, 'added') for pair in groups['01']]
            for group in ('00', '11'):
                if groups[group]:
                    pair = min(groups[group], key=lambda p: priority(case['source_trace_sha256'], bank['batch'], p['seed']))
                    row.append((pair, group))
            selected.update(group for _, group in row)
            chosen_pairs[str(bank['batch'])] = [{'stratum': group, **pair} for pair, group in row]
        if any(chosen_pairs.values()):
            slots.append({'case': case, 'pairs': chosen_pairs})
    if population != {'01': 256, '10': 98, '11': 455, '00': 343} or selected['added'] != 256:
        raise ValueError('The old complete arm-level prize indicator ledger differs')
    previous = read_json(verify(old['protocol']))
    inputs = [*previous['runtime'], ref(Path(__file__).resolve()), ref(ROOT/'scripts/split_ko_trace_worker.py')]
    for entry in inputs:
        verify(entry)
    STUDY.mkdir(exist_ok=True)
    path = STUDY/'TRACE_PROTOCOL.json'
    initial = dict(state['budget_used'])
    atomic_json(path, {'at': utcnow(), 'previous_protocol': old['protocol'], 'previous_result': old['terminal_result'],
                       'previous_decision': old['decision'], 'inputs': inputs, 'slots': slots,
                       'paired_indicator_counts': population, 'selected_strata': selected,
                       'selection': 'Include every 0-to-1. Include one deterministic matched root/bank control in each available 0-to-0 and 1-to-1 stratum; distinguish exact prize-count ties after native replay. The 98 reverse indicator pairs remain in the denominator. All sources and derived samples are development.',
                       'cap_seconds': 10800, 'budget': authorize(state, 1, 10800)})
    phase = {'protocol': ref(path), 'runs': [], 'initial_budget': initial}
    state['forward_phases'][STAGE] = phase
    state['budget_used']['new_workspace_artifacts_gib'] += path.stat().st_size/GIB
    publish(state, phase, 'trace_ready', 'Replay fixed added-prize pairs and matched controls')
    print(phase['protocol'], dict(selected), flush=True)
    return phase


def replay(slot, runtime, engine, prior, binding, check):
    case = slot['case']
    origin, old, actor, token, law = load_context(case, runtime, prior, check)
    with gzip.open(verify(case['source']), 'rt', encoding='utf-8') as handle:
        raw = json.load(handle)
    _, _, _, _, history = source_context(raw, case['source']['sha256'])
    seat, step = case['task']['seat'], case['step']
    prefix = [(view, action) for i, who, view, action in history if i < step and who == 1-seat]
    key = f"{case['source']['sha256']}:{step}:PHANTOM-active-attach-v1"
    rules = Rollout(engine)
    records = []
    for batch, pairs in slot['pairs'].items():
        worlds, seeds = law.bank(f'{key}:heldout-score-bank-{batch}', 'score-native', 16)
        for archived in pairs:
            check()
            seed = archived['seed']
            try:
                root = native_root(engine, origin, token.encode('ascii'), worlds[seeds.index(seed)], seed)
                native = decision_view(root['observation'], origin)
                alternative = choose_active_energy(native, old)
                if alternative != case['alternative']:
                    raise ValueError('Native archived attachment changed')
                traces = {}
                for tag, action in (('base', old), ('guarded', alternative['action'])):
                    watch = PublicReaction(engine, origin)
                    opponent = BranchOpponent(case['task'], binding, prefix)
                    try:
                        result = branch(watch, root, origin, action, clone(actor), opponent, rules, seed, check, True, ())
                    finally:
                        opponent.close()
                    score = {'terminal': result['terminal'], 'opponent_prize': result['risk'], 'steps': result['steps'],
                             **watch.evidence()}
                    if score != archived['arms'][tag]:
                        raise ValueError(f'Archived paired outcome or attack path changed: {case["task"]["id"]}/{seed}/{tag}')
                    traces[tag] = {'root': watch.root, 'events': watch.events, 'score': score}
                records.append({'seed': seed, 'batch': int(batch), 'stratum': archived['stratum'], 'arms': traces})
            finally:
                engine.end()
    return {'task': case['task'], 'step': step, 'alternative': case['alternative'], 'pairs': records}


def worker(path):
    config = read_json(path)
    plan = read_json(verify(config['protocol']))
    previous = read_json(verify(plan['previous_protocol']))
    for entry in plan['inputs']:
        verify(entry)
    binding = read_json(verify(previous['panel']))
    runtime, engine, prior = components(read_json(verify(previous['calibration'])))
    journal = path.parent/'JOURNAL.jsonl'
    completed = 0

    def check():
        if time.time() >= config['deadline']-30:
            raise TimeoutError('The exact replay worker reached its preset safety deadline')

    for index in config['indices']:
        slot = plan['slots'][index]
        traced = replay(slot, runtime, engine, prior, binding, check)
        completed += len(traced['pairs'])
        entry = save_gzip(path.parent/f'TRACE_{index:02d}.json.gz', traced)
        append_series(journal, {'slot': index, 'trace': entry, 'paired_worlds': len(traced['pairs'])})
        atomic_json(path.parent/'PROGRESS.json', {'completed_pairs': completed})
    atomic_json(path.parent/'RESULT.json', {'journal': ref(journal), 'completed': completed})


def launch(state, phase):
    plan = read_json(verify(phase['protocol']))
    available = psutil.virtual_memory().available/GIB
    if available < 8:
        raise OSError('Shared host memory is below the native worker floor')
    width = 8 if available >= 15 else 6 if available >= 12 else 4
    started = time.monotonic()
    deadline = time.time() + plan['cap_seconds']
    name = time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())+'_phantom-reaction-trace_'+uuid4().hex[:6]
    dest = ROOT/'runs'/name
    dest.mkdir()
    identity = {'run_id': name, 'pid': os.getpid(), 'created': psutil.Process().create_time(),
                'compute_kind': 'cpu', 'job_kind': 'DH6_phantom_reaction_old_trace', 'workers': width,
                'limit_seconds': plan['cap_seconds']}
    with JOB_LOCK.open('x', encoding='utf-8') as handle:
        json.dump(identity, handle)
    run = {'run_id': name, 'mode': 'trace'}
    phase['runs'].append(run)
    atomic_json(dest/'REGISTRATION.json', {'identity': identity, 'protocol': phase['protocol'], 'deadline': deadline})
    used = state['budget_used']
    used['executed_research_experiments'] += 1
    state['research_stage']['regular_raw_runs'] += 1
    state.update(active_job=identity, active_run_id=name)
    publish(state, phase, 'trace_active', 'Verify exact native added-prize action chains')
    print(identity, flush=True)
    isolate = KillOnCloseJob()
    processes, failure = [], None
    try:
        weights = [sum(map(len, slot['pairs'].values())) for slot in plan['slots']]
        lanes = [[] for _ in range(width)]
        for slot in sorted(range(len(weights)), key=lambda i: (-weights[i], i)):
            smallest = min(lanes, key=lambda lane: sum(weights[i] for i in lane))
            smallest.append(slot)
        env = {**os.environ, 'PYTHONDONTWRITEBYTECODE': '1', 'CUDA_VISIBLE_DEVICES': '', 'OMP_NUM_THREADS': '1',
               'MKL_NUM_THREADS': '1', 'OPENBLAS_NUM_THREADS': '1'}
        for index, indices in enumerate(lanes):
            if not indices:
                continue
            home = dest/f'lane-{index:02d}'
            home.mkdir()
            cfg = home/'PARAMETERS.json'
            atomic_json(cfg, {'protocol': phase['protocol'], 'deadline': deadline, 'indices': indices})
            with (home/'stdout.log').open('xb') as stdout, (home/'stderr.log').open('xb') as stderr:
                child = subprocess.Popen([sys.executable, '-B', str(Path(__file__)), 'worker', str(cfg)], cwd=ROOT,
                                         env=env, stdout=stdout, stderr=stderr)
                processes.append((child, home))
                try:
                    isolate.assign(child.pid)
                except BaseException:
                    child.terminate()
                    child.wait(timeout=20)
                    raise
            atomic_json(home/'PROCESS.json', {'pid': child.pid, 'created': psutil.Process(child.pid).create_time()})
        while any(child.poll() is None for child, _ in processes):
            if time.time() >= deadline or any(child.poll() not in (None, 0) for child, _ in processes):
                raise RuntimeError('A native exact trace worker failed or reached its deadline')
            time.sleep(2)
        if any(child.returncode for child, _ in processes):
            raise RuntimeError('A native trace worker failed')
        rows = [row for _, home in processes for row in ledger(read_json(home/'RESULT.json')['journal'])]
        if {row['slot']: row['paired_worlds'] for row in rows} != dict(enumerate(weights)):
            raise ValueError('Incomplete exact replay roster')
        for row in rows:
            verify(row['trace'])
        out = STUDY/'TRACE_RECEIPT.json'
        atomic_json(out, {'at': utcnow(), 'protocol': phase['protocol'], 'rows': rows, 'new_BO3': 0,
                          'exact_pairs': sum(weights)})
        phase['trace_receipt'] = run['result'] = ref(out)
        used['new_workspace_artifacts_gib'] += out.stat().st_size/GIB
    except Exception as error:
        failure = str(error)
    finally:
        isolate.close()
        for child, _ in processes:
            if child.poll() is None:
                child.wait(timeout=20)
        elapsed = time.monotonic()-started
        attempt = dest/'attempts.json'
        atomic_json(attempt, [{'status': 'failed' if failure else 'complete', 'failure': failure,
                               'counted_execution_seconds': elapsed}])
        run['attempt'] = ref(attempt)
        used['cpu_job_wall_hours'] += elapsed/3600
        used['new_workspace_artifacts_gib'] += sum(f.stat().st_size for f in dest.rglob('*') if f.is_file())/GIB
        if read_json(JOB_LOCK) != identity:
            raise ValueError('Native trace lease changed')
        state.update(active_job=None, active_run_id=None, last_run_id=name)
        publish(state, phase, 'trace_failed' if failure else 'trace_complete', 'Summarize paired public action chains')
        JOB_LOCK.unlink()
    if failure:
        raise RuntimeError(failure)
    print(phase['trace_receipt'], flush=True)


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == 'worker':
        worker(Path(sys.argv[2]).resolve())
    else:
        with exclusive(LOCK):
            state = state_for_study()
            phase = state['forward_phases'].get(STAGE)
            if phase is None:
                phase = freeze(state)
            if phase['status'] in ('trace_ready', 'trace_failed'):
                launch(state, phase)
