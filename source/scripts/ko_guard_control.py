"""Single local controller for the prospective DH6 public KO target study."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import time
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import psutil

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json, read_json, utcnow
from ptcg_lab.processes import KillOnCloseJob
from scripts.damage_counter_expansion import collected, ledger
from scripts.hs4_action_loss_control import authorize
from scripts.hs4_register import AUTONOMY, OWNER, ref, verify
from scripts.hs4_run_local import save
from scripts.ko_guard_fixture import STUDY
from scripts.looking_prior_control import GIB, JOB_LOCK, LOCK, state_for_study
from scripts.main_action_control import load_records
from scripts.scout_before_evolution_terminal_control import collect as scout_collect

STAGE = 'DH6_KO_GUARD'


def publish(state, phase, status, next_action):
    phase['status'] = status
    state.update(current_phase=f'{STAGE}_{status.upper()}', next_action=next_action)
    save(state)
    latest_path = AUTONOMY / 'latest-continuation.json'
    latest = read_json(latest_path)
    latest[STAGE] = phase
    atomic_json(latest_path, latest)


def assemble_exclusions(phases):
    dh6 = phases['DH6']
    dh7 = phases['DH7']
    older = read_json(verify(dh6['expansion_binding']))['post_pilot_prior_exclusion']
    old_dh7 = read_json(verify(dh7['protocol']))['excluded_trace_sha256']
    old_rows = [*collected(dh6), *load_records(dh7, 'source'), *scout_collect(dh7, 'scout_source')]
    return sorted(set(older) | set(old_dh7) | {row['source_trace_sha256'] for row in old_rows})


def freeze(state):
    before = time.monotonic()
    phases = state['forward_phases']
    if STAGE in phases or phases['DH6_REPLAY']['status'] != 'retrospective_archived_no_admission':
        raise ValueError('Expected the already sealed retrospective and an idle new study')
    fixture = STUDY / 'LEGACY_NATIVE_FIXTURE.json'
    checks = read_json(fixture)
    for proof in [checks['source_roster'], *checks['runtime']]:
        verify(proof)
    previous = read_json(verify(phases['DH6']['protocol']))
    calibration = previous['calibration_protocol']
    panel = read_json(verify(calibration))['official_formal_binding']
    opponents = list(read_json(verify(panel))['opponents'])
    if len(opponents) != 8:
        raise ValueError('Unexpected opponent panel')
    tasks = []
    for wave in range(4):
        cells = [(o, seat, rep) for o in opponents for seat in (0, 1) for rep in range(12 * wave, 12 * (wave + 1))]
        random.Random(202612050829 + wave).shuffle(cells)
        for o, seat, rep in cells:
            n = len(tasks)
            tasks.append({'id': 910000 + n, 'opponent': o, 'seat': seat, 'replicate': rep, 'mode': 'off',
                          'matched_slot': 910000 + n, 'policy_seed': 202612051800 + 2 * n})
    runtime = list({item['path']: item for item in [*previous['runtime'], *checks['runtime'],
                   ref(Path(__file__).resolve())]}.values())
    for item in runtime:
        verify(item)
    exclusions = assemble_exclusions(phases)
    budget_before = dict(state['budget_used'])
    budget = authorize(state, 4, 4 * 10800)
    path = STUDY / 'PREREGISTRATION.json'
    atomic_json(path, {
        'at': utcnow(), 'controller': OWNER, 'calibration': calibration, 'official_panel': panel,
        'legacy_fixture': ref(fixture), 'runtime': runtime,
        'prior_closed_retrospective': phases['DH6_REPLAY']['stage_decision'],
        'question': 'Can public pressure signals tell which KO targets to preserve and improve DH1-off terminal actions?',
        'single_candidate': 'Keep any original native KO of a publicly charged two-prize threat or natural evolution pivot. Prefer removing more such threats without conceding immediate prizes. Permit a plain extra KO when no already charged active Phantom Dive attacker and publicly exposed two-prize gust target remain, or if the extra prize takes an immediate win. Same-KO residual allocations are outside the intervention.',
        'limits': 'Printed damage and public prize exposure are pressure flags. Natural evolution requires a visible copy of the powered successor species and at most two missing energy symbols. No assumption that the opponent owns a particular hand card. Opponent response and all actual KO/prize/terminal labels use the existing native judge. Preserve every player’s private view. Never expose the future.',
        'comparators': ['frozen DH1-off', 'prize-only with identical feasible allocations and native verification', 'one threat-aware guard'],
        'survey': {'initial_sources': 384, 'maximum_sources': 768, 'wave_size': 192, 'wall_seconds_each': 10800,
                   'selection': 'Record every eligible complete damage placement in every source. Slots are prospectively balanced every wave. The only possible second 384-source enrollment is based on pre-terminal candidate exposure, with no terminal outcomes opened.',
                   'automatic_expand_if': 'The first 384 provide fewer than 24 guarded-change sources or fewer than 12 sources where the guard and prize-only differ. Use all four frozen waves then stop. No expansion based on terminal sign or significance.'},
        'scoring': {'candidate_scheduled_max': 48, 'comparison_only_scheduled_max': 32, 'banks': 2, 'worlds_per_public_bank': 16,
                    'root_sampling': 'Two strata within each complete source: guarded change and guard refuses an available prize-only action. Cull only by prespecified deterministic exogenous order within seat × opponent; select one effect in each stratum via hash, record inclusion weights and keep both in the same source cluster.',
                    'paired_branches': 'The start is a fresh hidden world from the calibrated observable prior. Same initial world, seed, policy memories and engine for each arm. Select candidates before public-unconditional scoring seeds are opened. Full visible-only continuation with the same fixed opponent and existing late rule judge. Record actual terminal, next-turn opponent prize and censoring. Allow zero policy differences in coverage denominator only when comparisons genuinely coincide.',
                    'admission_confirmation': 'If public development shows net useful terminal evidence with enough sources, same candidate only then compare two separate 32-world banks per factual and compatible hand, offline, as the existing training gate. Then bind one untouched action-validation cohort before any new data is opened.'},
        'gates': {'minimum_robust_positive_sources': 12, 'minimum_opponents': 4, 'minimum_per_seat': 4,
                  'coverage_floor': .75, 'terminal_completion_floor': .85, 'changed_action_min': .025,
                  'all_candidate_opportunities_min': .0025, 'conservative_95_lower_positive': True,
                  'independent_holdout_required_before_formal': True, 'formal_bo3_gain_minimum': .05,
                  'formal_bo3_95_lower_positive': True, 'formal_per_arm_preset_reference': 5600},
        'tasks': tasks, 'excluded_full_source_fingerprints': exclusions, 'budget': budget,
    })
    phase = {'protocol': ref(path), 'runs': [], 'survey_cursor': 0, 'label_cursor': 0, 'initial_budget': budget_before}
    phases[STAGE] = phase
    state['budget_used']['cpu_job_wall_hours'] += (time.monotonic() - before) / 3600
    state['budget_used']['new_workspace_artifacts_gib'] += (path.stat().st_size + fixture.stat().st_size) / GIB
    publish(state, phase, 'survey_ready', 'Run the first two protected waves of fresh native BO3 and short allocation checks')
    print(phase['protocol'], {'initial': 384, 'cap': 768, 'excluded': len(exclusions)}, flush=True)


def records(phase, mode):
    rows = []
    for attempt in phase['runs']:
        if attempt['mode'] == mode and 'receipt' in attempt:
            for group in read_json(verify(attempt['receipt']))['lanes']:
                rows.extend(ledger(group['journal']))
    return rows


def run_lanes(state, phase, mode, specs, timeout, completed_status):
    started = time.monotonic()
    budget = authorize(state, 1, timeout)
    if psutil.virtual_memory().available < 8 * GIB:
        raise OSError('Shared host memory is below the recorded job floor')
    name = time.strftime('%Y%m%dT%H%M%SZ', time.gmtime()) + f'_ko-guard-{mode}_' + uuid4().hex[:6]
    folder = ROOT / 'runs' / name
    folder.mkdir()
    deadline = time.time() + timeout
    job = {'run_id': name, 'pid': os.getpid(), 'created': psutil.Process().create_time(), 'compute_kind': 'cpu',
           'job_kind': 'DH6_public_KO_guard_' + mode, 'workers': len(specs), 'limit_seconds': timeout}
    with JOB_LOCK.open('x', encoding='utf-8') as stream:
        json.dump(job, stream)
    attempt = {'run_id': name, 'mode': mode}
    phase['runs'].append(attempt)
    atomic_json(folder / 'REGISTRATION.json', {'at': utcnow(), 'job': job, 'deadline': deadline, 'scope': phase['protocol'], 'budget': budget})
    used = state['budget_used']
    used['executed_research_experiments'] += 1
    state['research_stage']['regular_raw_runs'] += 1
    state.update(active_run_id=name, active_job=job)
    publish(state, phase, mode + '_active', 'Wait for the identity-bound run to complete and verify its durable receipts')
    print(job, flush=True)
    guard = KillOnCloseJob()
    lanes = []
    failure = None
    try:
        env = {**os.environ, 'PYTHONDONTWRITEBYTECODE': '1', 'CUDA_VISIBLE_DEVICES': '', 'OMP_NUM_THREADS': '1',
               'MKL_NUM_THREADS': '1', 'OPENBLAS_NUM_THREADS': '1'}
        for lane, work in enumerate(specs):
            out = folder / f'lane-{lane:02d}'
            out.mkdir()
            cfg = out / 'PARAMETERS.json'
            atomic_json(cfg, {'protocol': phase['protocol'], 'mode': mode, 'deadline': deadline, **work})
            with (out / 'stdout.log').open('xb') as stdout, (out / 'stderr.log').open('xb') as stderr:
                child = subprocess.Popen([sys.executable, '-B', str(ROOT / 'scripts/ko_guard_worker.py'), str(cfg)],
                                         cwd=ROOT, env=env, stdout=stdout, stderr=stderr)
                lanes.append((child, out, work))
                try:
                    guard.assign(child.pid)
                except BaseException:
                    child.terminate()
                    child.wait(timeout=20)
                    raise
            atomic_json(out / 'PROCESS.json', {'pid': child.pid, 'created': psutil.Process(child.pid).create_time()})
        while any(child.poll() is None for child, _, _ in lanes):
            if time.time() >= deadline:
                raise TimeoutError('One native KO job exceeded the registered deadline')
            if any(child.poll() not in (None, 0) for child, _, _ in lanes):
                raise RuntimeError('A native KO lane exited early')
            time.sleep(2)
        proofs = []
        for child, out, work in lanes:
            if child.returncode:
                raise RuntimeError(f'{out.name} failed')
            done = read_json(out / 'RESULT.json')
            found = ledger(done['journal'])
            expected = work['tasks'] if mode == 'survey' else work['cases']
            if [r['task'] if mode == 'survey' else r['case'] for r in found] != expected:
                raise ValueError('Native lane did not complete its assigned source roster')
            proofs.append(done)
        path = folder / 'RESULT.json'
        atomic_json(path, {'at': utcnow(), 'lanes': proofs, 'total': sum(len(w['tasks'] if mode == 'survey' else w['cases']) for w in specs)})
        attempt['receipt'] = ref(path)
        phase[mode + '_cursor'] += read_json(path)['total']
    except Exception as error:
        failure = str(error)
    finally:
        guard.close()
        for child, _, _ in lanes:
            if child.poll() is None:
                child.wait(timeout=20)
        elapsed = time.monotonic() - started
        fee = folder / 'attempts.json'
        atomic_json(fee, [{'status': 'failed' if failure else 'complete', 'failure': failure, 'counted_execution_seconds': elapsed}])
        attempt['attempt'] = ref(fee)
        used['cpu_job_wall_hours'] += elapsed / 3600
        used['new_workspace_artifacts_gib'] += sum(p.stat().st_size for p in folder.rglob('*') if p.is_file()) / GIB
        if read_json(JOB_LOCK) != job:
            raise ValueError('Job lease identity changed')
        state.update(active_run_id=None, active_job=None, last_run_id=name)
        publish(state, phase, mode + '_failed' if failure else completed_status, 'Reconcile the completed source ledger before the next preregistered phase')
        JOB_LOCK.unlink()
    if failure:
        raise RuntimeError(failure)


def survey(state, phase):
    if phase['status'] not in ('survey_ready', 'survey_partial'):
        raise ValueError('Source inventory is not ready')
    plan = read_json(verify(phase['protocol']))
    old = records(phase, 'survey')
    excluded = {row['source_trace_sha256'] for row in old}
    if len(excluded) != phase['survey_cursor']:
        raise ValueError('Duplicate complete source or invalid cursor before next wave')
    block = plan['survey']['wave_size']
    tasks = plan['tasks'][len(old):len(old) + block]
    total = len(plan['tasks'])
    if not tasks:
        raise ValueError('Frozen survey cap exhausted')
    lanes = 6 if psutil.virtual_memory().available >= 13 * GIB else 4
    run_lanes(state, phase, 'survey', [{'tasks': tasks[i::lanes]} for i in range(lanes)], plan['survey']['wall_seconds_each'],
              'survey_complete' if len(old) + block == total else 'survey_partial')


def census(state, phase):
    plan = read_json(verify(phase['protocol']))
    rows = sorted(records(phase, 'survey'), key=lambda r: r['task']['id'])
    n = len(rows)
    if n not in (384, 768) or [r['task'] for r in rows] != plan['tasks'][:n]:
        raise ValueError('The intended complete source balance is missing')
    fingerprints = {r['source_trace_sha256'] for r in rows}
    if len(fingerprints) != n or fingerprints.intersection(plan['excluded_full_source_fingerprints']):
        raise ValueError('Duplicate old or new BO3')
    guard = sum(any(r.get('programs', {}).get('guarded') for r in row['audit']) for row in rows)
    disagreement = sum(any(r.get('guard_refuses_or_redirects') for r in row['audit']) for row in rows)
    folder = STUDY / f'CENSUS_{n}.json'
    atomic_json(folder, {'at': utcnow(), 'protocol': phase['protocol'], 'sources': n, 'guard_change_sources': guard,
                         'disagreement_sources': disagreement, 'all_effects': sum(r['all_effects'] for r in rows),
                         'public_candidates': sum(len(r['audit']) for r in rows),
                         'verification': dict(Counter(r['status'] for row in rows for r in row['audit'])),
                         'source_balance': sorted([o, s, count] for (o, s), count in Counter(
                             (r['task']['opponent'], r['task']['seat']) for r in rows).items()),
                         'requires_fixed_second_enrollment': n == 384 and (guard < 24 or disagreement < 12),
                         'terminal_labels_opened': 0})
    phase['census'] = ref(folder)
    state['budget_used']['new_workspace_artifacts_gib'] += folder.stat().st_size / GIB
    publish(state, phase, 'survey_partial' if read_json(folder)['requires_fixed_second_enrollment'] else 'survey_complete',
            'Continue only the already frozen exposure-based survey or bind the independent scoring worlds')
    print(phase['census'], n, guard, disagreement, flush=True)


def main(mode):
    with exclusive(LOCK):
        state = state_for_study()
        if mode == 'freeze':
            freeze(state)
        else:
            phase = state['forward_phases'][STAGE]
            if mode == 'survey':
                while True:
                    survey(state, phase)
                    if phase['survey_cursor'] in (384, 768):
                        census(state, phase)
                    if phase['status'] != 'survey_partial':
                        break
            else:
                from scripts.ko_guard_terminal_control import terminal_stage

                terminal_stage(state, phase, mode)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('freeze', 'survey', 'labels', 'review'))
    main(parser.parse_args().mode)
