"""One finite, locked PB1 data job with immutable source and cumulative charges."""
import argparse
from pathlib import Path
import json
import os
import shutil
import subprocess
import sys
import time
import uuid
import psutil

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ptcg_lab.io import atomic_json, read_json, sha256, utcnow
from ptcg_lab.processes import KillOnCloseJob


def main():
    started = time.monotonic()
    p = argparse.ArgumentParser()
    p.add_argument('kind', choices=['catalog', 'download', 'audit', 'metadata', 'compile'])
    p.add_argument('--config', type=Path)
    p.add_argument('--seconds', type=int, default=1800)
    a = p.parse_args()
    assert 30 <= a.seconds <= 1800
    lock = ROOT / 'research/autonomy/job.lock'
    assert not lock.exists(), 'Reconcile existing task before new data job'
    state = read_json(ROOT / 'research/autonomy/state.json')
    policy = read_json(ROOT / 'research/autonomy/policy.json')
    phase = state['forward_phases']['PB1']
    assert state['controller_thread_id'] == '00000000-0000-0000-0000-30dcab3ff823'
    assert phase['status'] in ('data_preparing', 'data_auditing') and state['active_run_id'] is None
    assert len(phase['data_job_ids']) < phase['data_jobs_max']
    assert phase['CPU_seconds_charged'] + a.seconds <= phase['initial_data_CPU_hours_max'] * 3600
    assert state['budget_used']['cpu_job_wall_hours'] + a.seconds / 3600 < policy['budget']['cpu_job_wall_hours_max'] - 12
    stop = read_json(ROOT / 'research/autonomy/STOP')
    assert stop['phase'] == 'NT1' and not phase.get('user_stop'), 'Another user stop must be honored'
    assert sha256(ROOT / phase['protocol']['path']) == phase['protocol']['sha256']
    run_id = time.strftime('%Y%m%dT%H%M%SZ', time.gmtime()) + '_pb1-' + a.kind + '_' + uuid.uuid4().hex[:6]
    run = ROOT / 'runs' / run_id
    run.mkdir()
    source = run / 'source'
    source.mkdir()
    script = {'catalog': 'pb1_fetch_catalog.py', 'download': 'pb1_download.py', 'audit': 'pb1_audit.py',
              'metadata': 'pb1_historical_public_ids.py', 'compile': 'pb1_compile_inputs.py'}[a.kind]
    target = source / script
    shutil.copyfile(ROOT / 'scripts' / script, target)
    source_hash = sha256(target)
    helpers = ['io.py', 'processes.py']
    if a.kind in ('audit', 'compile'):
        helpers += ['pb1_replays.py', 'pb1_supervision.py', 'replay_data.py', 'agents.py', 'token_features.py', 'bc_features.py', 'public_agent.py']
    if a.kind == 'compile':
        helpers += ['pb1_bc_data.py', 'pb1_data_contract.py', 'pb1_compile.py']
    package = source / 'ptcg_lab'
    package.mkdir()
    (package / '__init__.py').write_text('', encoding='utf-8')
    helper_hashes = {}
    for helper in helpers:
        shutil.copyfile(ROOT / 'ptcg_lab' / helper, package / helper)
        helper_hashes[helper] = sha256(package / helper)
    # Snapshot programs import only the documented unchanged project helpers.
    config = read_json(a.config) if a.config else {}
    if a.kind in ('audit', 'compile') and config.get('feature_bundle'):
        for child in ('ptcg', 'data'):
            shutil.copytree(ROOT / config['feature_bundle'] / child, source / 'feature_bundle' / child, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
        shutil.copytree(ROOT / 'ptcg_lab/public_cg', package / 'public_cg', ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
        for file in (source / 'feature_bundle').rglob('*'):
            if file.is_file():
                helper_hashes[file.relative_to(source).as_posix()] = sha256(file)
        for file in (package / 'public_cg').rglob('*'):
            if file.is_file():
                helper_hashes[file.relative_to(source).as_posix()] = sha256(file)
    atomic_json(run / 'source-manifest.json', {'main': {script: source_hash}, 'helpers': helper_hashes, 'immutable_snapshot': True})
    atomic_json(run / 'config.json', {'forward_phase': 'PB1', 'job_kind': 'public_replay_' + a.kind, 'seconds_max': a.seconds, 'source_sha256': source_hash, 'data_config': config, 'scientific_training': False})
    with lock.open('x', encoding='utf-8') as stream:
        json.dump({'pid': os.getpid(), 'created': psutil.Process().create_time(), 'at': utcnow(), 'run_id': run_id, 'scope': 'PB1 data only'}, stream)
    state['active_run_id'] = run_id
    state['active_job'] = {'run_id': run_id, 'compute_kind': 'cpu', 'job_kind': 'public_replay_' + a.kind, 'pid': os.getpid(), 'seconds_max': a.seconds}
    phase['data_job_ids'].append(run_id)
    phase['status'] = 'data_auditing' if a.kind == 'audit' else 'data_preparing'
    state['updated_at'] = utcnow()
    atomic_json(ROOT / 'research/autonomy/state.json', state)
    continuation = read_json(ROOT / 'research/autonomy/latest-continuation.json')
    continuation.update(at=utcnow(), current_phase='PB1_PUBLIC_REPLAY_DATA_PREPARATION', active_run_id=run_id, active_cost_not_finalized=True, active_job_identity=state['active_job'], PB1={**continuation.get('PB1', {}), 'status': phase['status'], 'active_data_run_id': run_id, 'scientific_training_admitted': False})
    atomic_json(ROOT / 'research/autonomy/latest-continuation.json', continuation)
    deadline = time.time() + a.seconds - (time.monotonic() - started)
    atomic_json(run / 'experiment.json', {'at': utcnow(), 'scope': 'PB1 public data preparation, zero training', 'fixed_job': a.kind, 'deadline_unix': deadline, 'attempt': 1, 'maximum_attempts': 1, 'source_sha256': source_hash, 'protocol': phase['protocol'], 'hypothesis': 'Official public BO3 replays provide sufficient deck-diverse, actor-visible semantically compatible supervision; audit before learning', 'input_config': config})
    env = dict(os.environ, PTCG_PB1_DEADLINE=str(deadline), PTCG_PB1_PROJECT_ROOT=str(ROOT))
    # Kaggle transport uses the already-installed official client; research
    # parsing uses the project venv. Neither installs into the shared runtime.
    python = r'C:\Anaconda\python.exe' if a.kind in ('catalog', 'download', 'metadata') else str(ROOT / '.venv/Scripts/python.exe')
    command = [python, '-B', str(target), '--output', str(run)]
    if a.config:
        atomic_json(run / 'input-config.json', config)
        command += ['--config', str(run / 'input-config.json')]
    code = None
    result = 'failed'
    try:
        with (run / 'stdout.log').open('wb') as out, (run / 'stderr.log').open('wb') as err:
            job = KillOnCloseJob()
            try:
                child = subprocess.Popen(command, cwd=ROOT, env=env, stdout=out, stderr=err)
                job.assign(child.pid)
                atomic_json(run / 'process.json', {'controller_pid': os.getpid(), 'child_pid': child.pid, 'child_created': psutil.Process(child.pid).create_time(), 'command': command})
                print(json.dumps({'started': run_id, 'kind': a.kind, 'child_pid': child.pid, 'seconds_max': a.seconds}), flush=True)
                try:
                    code = child.wait(timeout=max(1, deadline - time.time()))
                except subprocess.TimeoutExpired:
                    result = 'hard_deadline'
                else:
                    result = 'completed' if code == 0 else 'failed'
            finally:
                job.close()
        if code is None:
            code = child.wait(timeout=10)
    finally:
        elapsed = time.monotonic() - started
        atomic_json(run / 'attempts.json', [{'attempt': 1, 'seconds': elapsed, 'counted_execution_seconds': elapsed, 'verified_shared_wait_seconds': 0, 'exit_code': code, 'result': result}])
        latest = read_json(ROOT / 'research/autonomy/state.json')
        assert latest['active_run_id'] == run_id
        latest['budget_used']['cpu_job_wall_hours'] += elapsed / 3600
        if (run / 'download-accounting.json').exists():
            accounting = read_json(run / 'download-accounting.json')
            latest['budget_used']['raw_replay_download_gib'] += accounting['raw_bytes_charged'] / 2**30
            latest.setdefault('external_download_accounting', []).append({'phase': 'PB1', 'run_id': run_id, 'raw_bytes_charged': accounting['raw_bytes_charged'], 'basis': 'full manifest length precharged per attempt; failed/partial attempts retained', 'receipt': {'path': (run / 'download-accounting.json').relative_to(ROOT).as_posix(), 'sha256': sha256(run / 'download-accounting.json')}})
        latest_phase = latest['forward_phases']['PB1']
        latest_phase['CPU_seconds_charged'] += elapsed
        latest['active_run_id'] = None
        latest['active_job'] = None
        latest['last_completed_action'] = 'PB1 data ' + a.kind + ': ' + result + ' ' + run_id
        latest_phase['last_data_run_id'] = run_id
        latest['updated_at'] = utcnow()
        atomic_json(ROOT / 'research/autonomy/state.json', latest)
        continuation = read_json(ROOT / 'research/autonomy/latest-continuation.json')
        continuation.update(at=utcnow(), active_run_id=None, active_cost_not_finalized=False, active_job_identity=None, budget_snapshot=latest['budget_used'], PB1={**continuation.get('PB1', {}), 'status': latest_phase['status'], 'active_data_run_id': None, 'last_data_run_id': run_id, 'last_data_result': result, 'scientific_training_admitted': False})
        atomic_json(ROOT / 'research/autonomy/latest-continuation.json', continuation)
        if lock.exists() and read_json(lock)['pid'] == os.getpid():
            lock.unlink()
        print(json.dumps({'run_id': run_id, 'result': result, 'seconds': elapsed, 'exit_code': code}), flush=True)
    if code != 0:
        raise SystemExit(code or 1)


if __name__ == '__main__':
    main()
