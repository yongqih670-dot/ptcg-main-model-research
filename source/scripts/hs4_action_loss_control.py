"""Own the local frozen-A action-loss study, its tickets, and its receipts."""
import argparse
from collections import Counter, defaultdict
import json
from math import ceil
import os
from pathlib import Path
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
from scripts.hs4_register import AUTONOMY, BASE, priority, ref, verify
from scripts.hs4_run_local import save
from scripts.hs4_value_control import JOB_LOCK, LOCK, idle

STUDY = BASE / 'a-action-loss-20261128'
WORKER = ROOT / 'scripts/hs4_action_loss_worker.py'
GIB = 2**30


def load():
    state = read_json(AUTONOMY / 'state.json')
    idle(state)
    return state, state['forward_phases']['HS4']['action_losses']


def publish(state, phase, status, action):
    phase['status'] = status
    state.update(current_phase='HS4_ACTION_LOSS_' + status.upper(), next_action=action)
    save(state)


def rows(reference):
    return [json.loads(line) for line in verify(reference).read_bytes().splitlines()]


def runtime():
    paths = ('scripts/hs4_action_loss_worker.py', 'scripts/hs4_attack_continuity_worker.py',
             'scripts/hs4_pressure_probe.py', 'scripts/hs4_diagnostic.py', 'ptcg_lab/hs4_action_losses.py',
             'ptcg_lab/hs1_replay_labels.py', 'ptcg_lab/hs3_hand_reset.py', 'ptcg_lab/hs4_repaired_prior.py',
             'ptcg_lab/tr17_memory_agent.py', 'ptcg_lab/tr17_rl_core.py')
    return [ref(ROOT / name) for name in paths]


def authorize(state, jobs, seconds):
    file = AUTONOMY / 'policy.json'
    policy = read_json(file)
    used, cap = state['budget_used'], policy['budget']
    before = dict(cap)
    cap['executed_research_experiments_max'] = max(cap['executed_research_experiments_max'],
         used['executed_research_experiments'] + jobs + policy['stopping']['new_raw_research_runs_reserved_final'])
    cap['cpu_job_wall_hours_max'] = max(cap['cpu_job_wall_hours_max'],
         ceil((used['cpu_job_wall_hours'] + seconds/3600 + cap['cpu_job_wall_hours_reserved_final']) * 100)/100)
    if shutil.disk_usage(ROOT).free/GIB < cap['disk_free_gib_min'] + 1:
        raise OSError('Insufficient protected workspace headroom')
    atomic_json(file, policy)
    return {'at': utcnow(), 'before': before, 'after': cap, 'new_raw_limit': jobs, 'CPU_seconds_limit': seconds}


def provenance(inputs):
    legacy = read_json(verify(inputs['older_A_inventory']))
    prior_sha = {r[k] for r in legacy['sources'] for k in ('source_SHA256', 'known_trajectory_SHA256') if r[k]}
    known = set(prior_sha)
    selected, archives, cohorts, frozen_decks = [], {}, [], {}
    expected_A = None
    for block, source in enumerate(inputs['independent_native_history_A_only']):
        entry = read_json(verify(source['source']))
        manifest = read_json(verify(entry['source_manifest']))
        schedule = read_json(verify(manifest['schedule']))
        census = read_json(verify(source['census_receipt']))
        index = {r['series_id']: r for r in rows(census['census'])}
        official = {r['series_id']: r for r in read_series(verify(entry['official_journal']))}
        if entry['source_BO3'] != 1024 or entry['transport_failures'] or not manifest['normal_complete']:
            raise ValueError('Incomplete historical source block')
        if expected_A is None:
            expected_A = schedule['A']
            model = expected_A['model_sha256']
            verify({'path': expected_A['path'] + '/model.pt', 'sha256': model})
            frozen_decks['A'] = list(map(int, verify({'path': expected_A['path']+'/deck.csv',
                'sha256': expected_A['files']['deck.csv']}).read_text(encoding='utf-8-sig').split()))
        elif schedule['A'] != expected_A:
            raise ValueError('Historical schedules use different versions of A')
        opponents = {o['opponent_id']: o for o in schedule['opponents']}
        for op, record in opponents.items():
            binding = record['policy']
            deck = list(map(int, verify({'path': binding['path']+'/deck.csv',
                 'sha256': binding['files']['deck.csv']}).read_text(encoding='utf-8-sig').split()))
            if frozen_decks.setdefault(op, deck) != deck:
                raise ValueError('Historical deck changed inside a matchup')
        if set(index) != set(official) or set(index) != {r['series_id'] for r in manifest['subjects']}:
            raise ValueError('The official source ledger, replay manifest and trajectory census differ')
        groups, reasons = defaultdict(list), Counter()
        cohort = 'historical-' + str(block)
        for row in manifest['subjects']:
            sid, seat, op = (row[k] for k in ('series_id', 'candidate_seat', 'opponent_id'))
            result = official[sid]
            binding = result['identities'][seat]
            other = result['identities'][1-seat]
            expected_other = opponents[op]['policy']
            digest, trajectory = (index[sid][k] for k in ('source_SHA256', 'public_trajectory_SHA256'))
            if index[sid]['candidate_seat'] != seat or index[sid]['opponent_id'] != op:
                raise ValueError('Census assignment differs from the original source schedule')
            if (result['candidate_seat'] != seat or result['cell_id'] != op or result['names'][seat] != expected_A['id']
                    or binding['adapter'] != 'zone-gru-v2' or binding['model_sha256'] != model
                    or 'shared_selector' in binding or result['statuses'] != ['DONE', 'DONE']
                    or result['policy_invalid_count'] or result['internal_random_fallback_count']
                    or other['id'] != expected_other['id']
                    or (other.get('model_sha256') != expected_other.get('model_sha256') and expected_other.get('model_sha256'))):
                raise ValueError('Historical source is not original frozen A on a reliable fixed schedule')
            if digest in known or trajectory in known:
                reasons['duplicate'] += 1
                continue
            known.update((digest, trajectory))
            expected_outcome = {-1: 'loss', 0: 'draw', 1: 'win'}[result['rewards'][seat]]
            if expected_outcome != result['result'] or len(result['games']) not in (2, 3):
                raise ValueError('Complete BO3 result is internally inconsistent')
            groups[op, seat].append({**row, 'cohort': cohort, 'policy_seed': schedule['policy_seed'],
                'split': 'replication' if block == 4 else 'discovery', 'source_SHA256': digest,
                'public_trajectory_SHA256': trajectory, 'official_A_decisions': index[sid]['official_A_decisions'],
                'result': result['result'], 'games': result['games'], 'rewards': result['rewards']})
            reasons[expected_outcome] += 1
        cohorts.append({'cohort': cohort, 'schedule': manifest['schedule'], 'official_journal': entry['official_journal'],
                        'census': census['census'], 'archive': entry['source_archive'], 'eligibility_counts': reasons})
        if block in (0, 2, 4):
            archives[cohort] = entry['source_archive']
            if len(groups) != 16 or any(len(group) < 32 for group in groups.values()):
                raise ValueError('Historical development strata do not cover 32 sources per cell')
            for _, group in sorted(groups.items()):
                selected.extend(sorted(group, key=lambda r: priority('action-loss-dev:20261128:'+r['source_SHA256']))[:32])
    if len(selected) != 1536:
        raise ValueError('The sealed full-series development sample is incomplete')
    return {'at': utcnow(), 'subjects': selected, 'archives': archives, 'decks': frozen_decks,
            'all_source_cohorts': cohorts, 'legacy_inventory': inputs['older_A_inventory']}, sorted(known)


def freeze_development():
    start = time.monotonic()
    with exclusive(LOCK):
        state, phase = load()
        if phase['status'] != 'preparing':
            raise ValueError('Preparation is already closed')
        inputs = read_json(verify(phase['sources']))
        verify(inputs['hand_research_closed'])
        roster = read_json(verify(inputs['original_A_read_only_roster']))
        panel, exclusion = provenance(inputs)
        inventory, index = STUDY/'DEVELOPMENT_SOURCES.json', STUDY/'EXCLUSION_INDEX.json'
        atomic_json(inventory, panel)
        atomic_json(index, {'at': utcnow(), 'whole_BO3_or_public_trajectory_sha256': exclusion})
        limits = {'census': 1800, 'pairs': 7000}
        budget = authorize(state, 2, sum(limits.values()))
        protocol = STUDY/'DEVELOPMENT_PREREGISTRATION.json'
        atomic_json(protocol, {'at': utcnow(), 'inputs': phase['sources'], 'sources': ref(inventory),
            'exclusions': ref(index), 'runtime': runtime(), 'budgets': budget, 'seconds': limits,
            'weights': roster['opponent_weights'], 'development_sources': {'discovery': 1024, 'replication': 512},
            'families': ['start_budew_second', 'search_dreepy', 'recon_before_evolve', 'allocate_matching_energy',
                         'promote_ready_attacker', 'hammer_disable_active'],
            'discovery': 'Two fixed source blocks and a separate replication block, with outcome-blind hash selection inside opponent and seat. Compare first opportunity/first divergence per turn within identical opponent, physical seat, turn phase, prize position, attack readiness, own dragon line and hand-size bands. Harmonic win/loss overlap weights. Report non-trailing strata separately. Outcomes do not enter any policy or sampled root.',
            'selection': {'minimum_discovery_exposure_rate': .10, 'minimum_replication_exposure_rate': .08,
                'minimum_opponents': 4, 'minimum_per_seat_replication': 10, 'max_families': 3,
                'discovery_pairs_per_family': 64, 'replication_pairs_per_family': 56,
                'rank': 'Discovery whole-BO3 exposure × (0.025 + max(0, matched loss excess)); ties break by exposure then predefined family order.'},
            'native': {'worlds_per_judge': 4, 'seed': 2026112821, 'terminal_step_limit': 1536, 'terminal_turn_limit': 36,
                'estimand': 'Score only the first would-change root per source/family. One legal alternative on the same hidden-world draw from the public prior, matching native RNG and cloned A through the next own turn. Equal old learned and rule response judges. Unfinished pairs are bounded. No search selects the deterministic alternative, and historical screening and terminal rolls have disjoint inputs.'},
            'gates': {'minimum_difference': .025, 'minimum_pair_terminal_coverage': .80, 'minimum_native_coverage': .90,
                'lower_98_33_with_censoring_positive': True, 'positive_each_judge_and_discovery_replication': True,
                'minimum_total_changed_source_coverage': .10, 'minimum_formal_possible_gain': .05,
                'formal_gain_goal': .05, 'formal_ci95_lower_positive': True,
                'stop': 'If none passes development, archive and stop. If several pass, freeze only the candidate with the greatest weighted first-change exposure × conservative paired gain. New sources and gates must be frozen before independent verification.'},
            'bootstrap': {'reps': 20000, 'seed': 2026112822}})
        phase.update(protocol=ref(protocol), inventory=ref(inventory), exclusions=ref(index))
        state['budget_used']['cpu_job_wall_hours'] += (time.monotonic()-start)/3600
        state['budget_used']['new_workspace_artifacts_gib'] += sum(f.stat().st_size for f in (inventory, index, protocol))/GIB
        publish(state, phase, 'census_ready', 'Execute the bounded public-only replay census')
        print(json.dumps({'protocol': phase['protocol'], 'inventory': phase['inventory'], 'sources': len(panel['subjects']),
                          'blocks': [{'cohort': c['cohort'], **c['eligibility_counts']} for c in panel['all_source_cohorts']]}), flush=True)


def dispatch(mode):
    start = time.monotonic()
    with exclusive(LOCK):
        state, phase = load()
        if phase['status'] != mode + '_ready':
            raise ValueError('The selected job is not admitted')
        protocol = read_json(verify(phase['protocol']))
        for source in protocol['runtime']:
            verify(source)
        limit = protocol['seconds'][mode]
        subject = phase['inventory'] if mode == 'census' else phase['pair_panel']
        count = len(read_json(verify(subject))['subjects'])
        pol = read_json(AUTONOMY/'policy.json')
        used, budget = state['budget_used'], pol['budget']
        if (used['executed_research_experiments'] + 1 + pol['stopping']['new_raw_research_runs_reserved_final'] > budget['executed_research_experiments_max']
                or used['cpu_job_wall_hours'] + limit/3600 > budget['cpu_job_wall_hours_max'] - budget['cpu_job_wall_hours_reserved_final']
                or shutil.disk_usage(ROOT).free/GIB < budget['disk_free_gib_min']+1):
            raise ValueError('The approved project resource envelope cannot fit this job')
        run_id = time.strftime('%Y%m%dT%H%M%SZ', time.gmtime()) + f'_hs4-action-loss-{mode}_' + uuid4().hex[:6]
        out = ROOT/'runs'/run_id
        out.mkdir()
        deadline = time.time() + limit
        params = out/'PARAMETERS.json'
        atomic_json(params, {'protocol': phase['protocol'], 'subjects': subject, 'mode': mode, 'deadline_unix': deadline})
        identity = {'pid': os.getpid(), 'created': psutil.Process().create_time(), 'run_id': run_id,
                    'compute_kind': 'cpu', 'job_kind': f'HS4_action_loss_{mode}', 'limit_seconds': limit}
        with JOB_LOCK.open('x', encoding='utf-8') as file:
            json.dump(identity, file)
        atomic_json(out/'REGISTRATION.json', {'at': utcnow(), 'identity': identity, 'parameters': ref(params)})
        record = {'run_id': run_id, 'mode': mode}
        phase['runs'].append(record)
        used['executed_research_experiments'] += 1
        state['research_stage']['regular_raw_runs'] += 1
        state.update(active_run_id=run_id, active_job=identity)
        publish(state, phase, mode + '_active', 'Read only the authenticated worker progress while active')
        print(json.dumps(identity), flush=True)
        guard = KillOnCloseJob()
        child, failure = None, None
        try:
            env = {**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'}
            with (out/'stdout.log').open('xb') as stdout, (out/'stderr.log').open('xb') as stderr:
                child = subprocess.Popen([sys.executable, '-B', str(WORKER), str(params)], cwd=ROOT, env=env,
                                         stdout=stdout, stderr=stderr)
                try:
                    guard.assign(child.pid)
                except BaseException:
                    child.terminate()
                    child.wait(timeout=20)
                    raise
                atomic_json(out/'PROCESS.json', {'pid': child.pid, 'created': psutil.Process(child.pid).create_time()})
                code = child.wait(timeout=max(1, deadline-time.time()))
            if code:
                raise RuntimeError(f'Worker returned {code}')
            result = ref(out/'METRICS_INDEX.json')
            metric = read_json(verify(result))
            if (not metric['complete'] or metric['source_BO3'] != count or metric['subjects'] != subject
                    or metric['protocol'] != phase['protocol']):
                raise ValueError('Metrics do not cover the authorized work')
            record['metric'] = result
            phase[mode+'_metric'] = result
        except Exception as exc:
            failure = str(exc)
        finally:
            guard.close()
            if child is not None and child.poll() is None:
                child.wait(timeout=20)
            elapsed = time.monotonic()-start
            attempt = out/'attempts.json'
            atomic_json(attempt, [{'attempt': 1, 'status': 'failed' if failure else 'complete', 'error': failure,
                'counted_execution_seconds': elapsed, 'GPU_seconds': 0, 'exit_code': child.returncode if child else None}])
            record['attempt'] = ref(attempt)
            used['cpu_job_wall_hours'] += elapsed/3600
            used['new_workspace_artifacts_gib'] += sum(f.stat().st_size for f in out.iterdir() if f.is_file())/GIB
            if read_json(JOB_LOCK) != identity:
                raise ValueError('Local controller job ownership changed')
            state.update(active_job=None, active_run_id=None, last_run_id=run_id)
            publish(state, phase, mode + ('_failed' if failure else '_complete'), 'Review the completed job and check the next frozen gate')
            JOB_LOCK.unlink()
        if failure:
            raise RuntimeError(failure)
        print(json.dumps(record), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('freeze', 'census', 'pairs'))
    mode = parser.parse_args().mode
    if mode == 'freeze':
        freeze_development()
    else:
        dispatch(mode)
