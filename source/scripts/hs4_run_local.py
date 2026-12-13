"""Register and account a bounded HS4 local CPU fixture."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from uuid import uuid4

import psutil

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json, read_json, utcnow
from ptcg_lab.processes import KillOnCloseJob
from scripts.hs4_register import AUTONOMY, OWNER, ref, verify


def save(state):
    latest_path = AUTONOMY / 'latest-continuation.json'
    latest = read_json(latest_path)
    state['updated_at'] = utcnow()
    latest.update(at=state['updated_at'], HS4=state['forward_phases']['HS4'], current_phase=state['current_phase'],
        active_run_id=state['active_run_id'], active_job_identity=state['active_job'], next_action=state['next_action'],
        active_cost_not_finalized=bool(state['active_job']), budget_snapshot=state['budget_used'])
    atomic_json(AUTONOMY / 'state.json', state)
    atomic_json(latest_path, latest)


def main(seconds):
    controller_lock = AUTONOMY / 'hs4-controller.lock'
    job_lock = AUTONOMY / 'job.lock'
    with exclusive(controller_lock):
        state = read_json(AUTONOMY / 'state.json')
        policy = read_json(AUTONOMY / 'policy.json')
        phase = state['forward_phases']['HS4']
        if state['controller_thread_id'] != OWNER or state['active_job'] or state['active_run_id'] or job_lock.exists():
            raise ValueError('The HS4 controller cannot claim the local job lock')
        for key in ('authority', 'protocol', 'roster', 'controller_claim'):
            verify(phase[key])
        if phase['status'] not in ('diagnostic_preparation', 'engineering_fixture_failed'):
            raise ValueError('The local engineering fixture is not the pending case')
        budget, used = policy['budget'], state['budget_used']
        if (used['cpu_job_wall_hours'] + seconds / 3600 > budget['cpu_job_wall_hours_max'] - budget['cpu_job_wall_hours_reserved_final']
                or shutil.disk_usage(ROOT).free < budget['disk_free_gib_min'] * 2**30 + 64 * 2**20
                or used['new_workspace_artifacts_gib'] + 64 / 1024 > budget['new_workspace_artifacts_gib_max']):
            raise ValueError('HS4 fixture exceeds protected project headroom')
        run_id = time.strftime('%Y%m%dT%H%M%SZ', time.gmtime()) + '_hs4-engineering_' + uuid4().hex[:6]
        run = ROOT / 'runs' / run_id
        run.mkdir()
        clock = time.monotonic()
        deadline = time.time() + seconds
        identity = {'run_id': run_id, 'pid': os.getpid(), 'created': psutil.Process().create_time(),
                    'compute_kind': 'cpu', 'limit_seconds': seconds, 'job_kind': 'HS4_engineering_fixture'}
        with job_lock.open('x', encoding='utf-8') as stream:
            json.dump(identity, stream)
        child_source = ROOT / 'scripts/hs4_diagnostic.py'
        sources = [Path(__file__).resolve(), child_source, ROOT / 'ptcg_lab/hs4_hand_diagnostic.py',
                   ROOT / 'ptcg_lab/hs1_replay_labels.py']
        atomic_json(run / 'REGISTRATION.json', {'at': utcnow(), 'identity': identity, 'deadline_unix': deadline,
            'authority': phase['authority'], 'protocol': phase['protocol'], 'roster': phase['roster'],
            'runtime': [ref(path) for path in sources], 'scientific_raws': 0, 'engineering_source_BO3_only': True})
        for path in sources:
            (run / path.name).write_bytes(path.read_bytes())
        phase.update(status='engineering_fixture_active', active_case=run_id)
        state.update(active_run_id=run_id, active_job=identity, current_phase='HS4_ENGINEERING_FIXTURE',
                     next_action='Check exact actor parity and separate current-hand terminal banks on engineering sources.')
        save(state)
        print(json.dumps(identity), flush=True)
        job = KillOnCloseJob()
        child = None
        code = None
        result = 'failed'
        try:
            env = {**os.environ, 'OMP_NUM_THREADS': '1', 'MKL_NUM_THREADS': '1', 'PYTHONDONTWRITEBYTECODE': '1'}
            with (run / 'stdout.log').open('xb') as out, (run / 'stderr.log').open('xb') as error:
                child = subprocess.Popen([sys.executable, '-B', str(child_source), '--mode', 'engineering',
                    '--output', str(run), '--deadline', str(deadline - 10)], cwd=ROOT, env=env, stdout=out, stderr=error)
                job.assign(child.pid)
                atomic_json(run / 'process.json', {'pid': child.pid, 'created': psutil.Process(child.pid).create_time()})
                try:
                    code = child.wait(timeout=max(1, deadline - time.time()))
                except subprocess.TimeoutExpired:
                    result = 'hard_deadline'
                else:
                    if code == 0 and (run / 'summary.json').is_file():
                        result = 'accepted'
        finally:
            job.close()
            if child and child.poll() is None:
                child.wait(timeout=10)
            elapsed = time.monotonic() - clock
            attempts = run / 'attempts.json'
            atomic_json(attempts, [{'attempt': 1, 'result': result, 'exit_code': code,
                                   'counted_execution_seconds': elapsed, 'all_failed_costs_retained': True}])
            recorded = state['forward_phases']['HS4']
            recorded.setdefault('engineering_attempts', []).append(ref(attempts))
            recorded.pop('active_case')
            if result == 'accepted':
                recorded.update(status='engineering_fixture_accepted', engineering_result=ref(run / 'summary.json'))
                next_action = 'Admit the registered independent diagnostic after server runtime and capacity check.'
            else:
                recorded['status'] = 'engineering_fixture_failed'
                next_action = 'Read preserved engineering fixture failure and repair the specific difference.'
            used['cpu_job_wall_hours'] += elapsed / 3600
            used['new_workspace_artifacts_gib'] += sum(p.stat().st_size for p in run.iterdir() if p.is_file()) / 2**30
            state.update(active_run_id=None, active_job=None, current_phase='HS4_' + recorded['status'].upper(),
                         next_action=next_action, last_completed_action=run_id + ': ' + result)
            save(state)
            if read_json(job_lock) != identity:
                raise ValueError('Local lock identity changed during fixture')
            job_lock.unlink()
            print(json.dumps({'run_id': run_id, 'result': result, 'counted_CPU_seconds': elapsed}), flush=True)
    return result == 'accepted'


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seconds', type=int, default=300)
    args = parser.parse_args()
    if not 60 <= args.seconds <= 1800:
        parser.error('Expected a bounded 60–1800s engineering ticket')
    raise SystemExit(0 if main(args.seconds) else 1)
