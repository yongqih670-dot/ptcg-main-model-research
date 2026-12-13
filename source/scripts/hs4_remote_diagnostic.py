"""Dispatch the preregistered source diagnosis on the existing HDD4 CPU runner."""
import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import time
from uuid import uuid4

import psutil

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'scripts')]

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json, read_json, utcnow
from ptcg_lab.storage_profile import ACTIVE, PROJECT
from scripts.hs4_register import AUTONOMY, BASE, OWNER, ref, verify
from scripts.hs4_run_local import save
from pb2_hdd4_artifact_job import execute


TICKET = 7200
GROWTH_BYTES = 512 * 2**20
OLD_CACHE = '20261121T102256Z_hs3-eval_C_179313'
RETEST = BASE / 'repair-retest-20261122'


def run_job(retest=False):
    lock = AUTONOMY / 'job.lock'
    with exclusive(AUTONOMY / 'hs4-controller.lock'):
        state = read_json(AUTONOMY / 'state.json')
        policy = read_json(AUTONOMY / 'policy.json')
        parent = state['forward_phases']['HS4']
        phase = parent['retest'] if retest else parent
        expected_status = 'retest_preflight_accepted' if retest else 'engineering_fixture_accepted'
        if (state['controller_thread_id'] != OWNER or phase['status'] != expected_status
                or state['active_job'] or state['active_run_id'] or lock.exists()
                or phase['run_ids'] != phase.get('reconciled_zero_diagnostic_startups', [])):
            raise ValueError('The scientific diagnosis requires the accepted idle HS4 state')
        for key in ('authority', 'protocol', 'roster', 'controller_claim', 'engineering_result'):
            verify(phase[key])
        if retest:
            for key in ('exclusion_keys', 'activation'):
                verify(phase[key])
        used, budget = state['budget_used'], policy['budget']
        if (used['cpu_job_wall_hours'] + TICKET / 3600 > budget['cpu_job_wall_hours_max'] - budget['cpu_job_wall_hours_reserved_final']
                or used['executed_research_experiments'] + 1 > budget['executed_research_experiments_max'] - policy['stopping']['new_raw_research_runs_reserved_final']
                or used['new_workspace_artifacts_gib'] + GROWTH_BYTES / 2**30 > budget['new_workspace_artifacts_gib_max']
                or shutil.disk_usage(ROOT).free < budget['disk_free_gib_min'] * 2**30 + GROWTH_BYTES):
            raise ValueError('Diagnosis exceeds protected project headroom')

        # The previously accepted headroom is the ceiling for this CPU-only
        # analysis. Bind the new profile to the new authority and allowed case.
        inherited = ROOT / 'runs/20261122T104425Z_ac1-eval_AC1_52b7ff/HS3-EVALUATION-STORAGE.json'
        prior = read_json(inherited)
        authority = phase['authority']
        profile = {**prior, 'authority': authority, 'authority_canonical_sha256': hashlib.sha256(
            json.dumps(authority, sort_keys=True, separators=(',', ':')).encode()).hexdigest(),
            'allowed_cases': ['HS4_hand_diagnostic'], 'scope': 'HS4 CPU-only diagnosis under existing admitted numerical ceiling',
            'inherited_ceiling_source': ref(inherited)}
        label = 'hs4-retest' if retest else 'hs4-diagnostic'
        run_id = time.strftime('%Y%m%dT%H%M%SZ', time.gmtime()) + f'_{label}_' + uuid4().hex[:6]
        run = ROOT / 'runs' / run_id
        run.mkdir()
        profile_path = run / 'HS4_DIAGNOSTIC_STORAGE.json'
        atomic_json(profile_path, profile)
        phase['diagnostic_storage_profile'] = ref(profile_path)
        output = ((RETEST if retest else BASE / 'independent-diagnosis') / run_id).relative_to(ROOT).as_posix()
        roster = read_json(verify(phase['roster']))
        worker_name = 'scripts/hs4_diagnostic_worker.py'
        files = {f.relative_to(ROOT).as_posix(): f for f in (ROOT / 'ptcg_lab').rglob('*.py') if '__pycache__' not in f.parts}
        for reference in (authority, phase['protocol'], phase['roster'], roster['HS3_search_schedule'],
                          roster['linux_native'], roster['HS2_predictor'], roster['protocol']):
            files[reference['path']] = verify(reference)
        if retest:
            files[phase['exclusion_keys']['path']] = verify(phase['exclusion_keys'])
            for reference in read_json(verify(phase['activation']))['runtime']:
                verify(reference)
        for name, digest in roster['A']['files'].items():
            path = roster['A']['path'] + '/' + name
            files[path] = verify({'path': path, 'sha256': digest})
        for name in ('scripts/hs4_register.py', 'scripts/hs4_diagnostic.py', worker_name, 'ptcg_lab/public_cg/metadata.json'):
            files[name] = ROOT / name
        cache = read_json(ROOT / 'runs' / OLD_CACHE / 'SOURCE_INPUTS.json')['files']
        cache = [{'run_id': OLD_CACHE, 'file_map': [row for row in cache if row['path'] in files]}]
        started = time.monotonic()
        deadline = time.time() + TICKET
        os.environ['PTCG_PB2_DEADLINE'] = str(deadline)
        parameters = {'case': 'HS4_hand_diagnostic', 'forward_phase': 'HS4', 'compute_kind': 'cpu', 'CPU_cores': 1,
            'project_root': ACTIVE, 'project_id': PROJECT, 'job_seconds_max': TICKET,
            'work_deadline_unix': deadline - 600, 'download_seconds_max': 450, 'poll_seconds': 30,
            'reserved_future_bytes': GROWTH_BYTES, 'total_staging_growth_bytes': GROWTH_BYTES, 'artifact_bytes_max': 64 * 2**20,
            'hs1_storage_profile': profile, 'output': output, 'protocol': phase['protocol'], 'roster': phase['roster']}
        if retest:
            parameters.update(repair_protocol=phase['protocol'], exclusion_keys=phase['exclusion_keys'])
        identity = {'run_id': run_id, 'pid': os.getpid(), 'created': psutil.Process().create_time(),
                    'compute_kind': 'cpu', 'limit_seconds': TICKET, 'job_kind': 'HS4_hand_diagnostic'}
        with lock.open('x', encoding='utf-8') as stream:
            json.dump(identity, stream)
        reg = {'at': utcnow(), 'identity': identity, 'deadline_unix': deadline, 'authority': authority,
            'protocol': phase['protocol'], 'roster': phase['roster'], 'engineering': phase['engineering_result'],
            'expected_source_BO3': 410, 'output': output, 'launcher': ref(Path(__file__).resolve()),
            'forward_runner': ref(ROOT / 'scripts/pb2_hdd4_artifact_job.py')}
        atomic_json(run / 'REGISTRATION.json', reg)
        phase['run_ids'].append(run_id)
        phase.update(status='independent_diagnostic_active', active_case=run_id)
        used['executed_research_experiments'] += 1
        state['research_stage']['regular_raw_runs'] += 1
        state.update(active_run_id=run_id, active_job=identity,
            current_phase='HS4_INDEPENDENT_RETEST' if retest else 'HS4_INDEPENDENT_DIAGNOSTIC',
            next_action='Finish 410 independent source BO3 and separate terminal-score comparisons.')
        save(state)
        print(json.dumps(identity), flush=True)
        try:
            config = read_json(ROOT / 'configs/ac1-native-ppo-003.json')
            result = execute(ROOT, run, config, parameters, files, worker_name, [output], cache)
            if not result['complete'] or result['series_done'] != 410:
                raise ValueError('Independent diagnostic did not complete the fixed source panel')
        except Exception as exc:
            atomic_json(run / 'CONTROL_ERROR.json', {'at': utcnow(), 'error_type': type(exc).__name__, 'error': str(exc),
                        'remote_identity_requires_reconciliation': True})
            # A transport exception can occur after the service is created.
            # Keep the original lock and run admission until terminal identity is verified.
            raise
        elapsed = time.monotonic() - started
        attempts = run / 'attempts.json'
        atomic_json(attempts, [{'attempt': 1, 'result': 'completed', 'counted_execution_seconds': elapsed,
                                   'GPU_seconds': 0, 'verified_shared_wait_seconds': 0}])
        used['cpu_job_wall_hours'] += elapsed / 3600
        used['new_workspace_artifacts_gib'] += sum(path.stat().st_size for root in (run, ROOT / output)
            for path in root.rglob('*') if path.is_file()) / 2**30
        phase.pop('active_case')
        phase.update(status='diagnostic_archived', diagnostic_metrics=ref(run / 'metrics.json'),
                     diagnostic_journal=ref(ROOT / output / 'diagnostic/BO3_DIAGNOSTIC.jsonl'), diagnostic_attempt=ref(attempts))
        state.update(active_run_id=None, active_job=None,
            current_phase='HS4_RETEST_ARCHIVED' if retest else 'HS4_DIAGNOSTIC_ARCHIVED',
            last_run_id=run_id, last_completed_action=run_id + ': complete, remote exit and archive verified',
            next_action='Compute stratified complete-source BO3 intervals and apply the frozen route gates.')
        save(state)
        if read_json(lock) != identity:
            raise ValueError('Local job identity changed before closure')
        lock.unlink()
        print(json.dumps({'run_id': run_id, 'completed': True, 'series_done': result['series_done'],
                          'counted_CPU_seconds': elapsed}), flush=True)


def reconcile_startup_directory_failure():
    """Close the single observed zero-diagnostic failure without editing original receipts."""
    lock = AUTONOMY / 'job.lock'
    with exclusive(AUTONOMY / 'hs4-controller.lock'):
        state = read_json(AUTONOMY / 'state.json')
        phase = state['forward_phases']['HS4']
        identity = read_json(lock)
        run_id = identity['run_id']
        run = ROOT / 'runs' / run_id
        if (state['controller_thread_id'] != OWNER or state['active_run_id'] != run_id
                or state['active_job'] != identity or phase['status'] != 'independent_diagnostic_active'
                or phase['run_ids'] != [run_id]):
            raise ValueError('The observed startup failure is outside this reconciliation')
        try:
            process = psutil.Process(identity['pid'])
            matching = process.create_time() == identity['created'] and process.is_running()
        except psutil.NoSuchProcess:
            matching = False
        if matching:
            raise ValueError('Original local controller is still active')
        remote = read_json(run / 'remote-job.json')
        terminal = read_json(run / 'remote-terminal.json')
        properties = terminal['properties']
        message = terminal['stderr_tail']
        if (not terminal['terminal'] or properties['ControlGroup'] or properties['ExecMainStatus'] != '1'
                or remote['invocation_id'] != properties['InvocationID']
                or remote['start_monotonic'] != properties['ExecMainStartTimestampMonotonic']
                or terminal['progress']['stage'] != 'full_resident_source_hash_verification'
                or terminal['progress']['series_done'] != 0
                or 'FileNotFoundError' not in message or '/linux-engineering/BO3_DIAGNOSTIC.jsonl' not in message):
            raise ValueError('Original Linux service exit or zero-diagnostic failure proof differs')
        registration = read_json(run / 'REGISTRATION.json')
        control_error = read_json(run / 'CONTROL_ERROR.json')
        elapsed = (datetime.fromisoformat(control_error['at']) - datetime.fromisoformat(registration['at'])).total_seconds()
        receipt = run / 'attempts.json'
        if receipt.exists():
            raise ValueError('Startup failure accounting already exists')
        atomic_json(receipt, [{'attempt': 1, 'result': 'engineering_output_directory_missing', 'exit_code': 1,
                                  'counted_execution_seconds': elapsed, 'GPU_seconds': 0,
                                  'independent_source_BO3': 0, 'terminal': ref(run / 'remote-terminal.json')}])
        phase['reconciled_zero_diagnostic_startups'] = [run_id]
        phase['startup_failure_receipt'] = ref(receipt)
        phase.pop('active_case')
        phase['status'] = 'engineering_fixture_accepted'
        used = state['budget_used']
        used['cpu_job_wall_hours'] += elapsed / 3600
        used['new_workspace_artifacts_gib'] += sum(path.stat().st_size for path in run.rglob('*') if path.is_file()) / 2**30
        state.update(active_run_id=None, active_job=None, current_phase='HS4_ENGINEERING_FIXTURE_ACCEPTED', last_run_id=run_id,
                     last_completed_action=run_id + ': original failure and charge retained',
                     next_action='Launch the remaining unchanged diagnostic after creating output parents.')
        save(state)
        lock.unlink()
        print(json.dumps({'settled_failed_raw': run_id, 'counted_CPU_seconds': elapsed, 'independent_source_BO3': 0}), flush=True)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--reconcile-directory-failure', action='store_true')
    cli.add_argument('--retest', action='store_true')
    args = cli.parse_args()
    if args.reconcile_directory_failure:
        reconcile_startup_directory_failure()
    else:
        run_job(retest=args.retest)
