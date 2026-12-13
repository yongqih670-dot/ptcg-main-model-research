"""One bounded local terminal archive audit inside the original PB1 raw."""
from pathlib import Path
import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import psutil
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ptcg_lab.io import read_json, atomic_json, sha256, utcnow
from ptcg_lab.processes import KillOnCloseJob


def main():
    started = time.monotonic()
    parser = argparse.ArgumentParser()
    parser.add_argument('--run', required=True)
    parser.add_argument('--seconds', type=int, default=900)
    args = parser.parse_args()
    run = ROOT/'runs'/args.run
    if run.resolve().parent != ROOT/'runs' or not 30 <= args.seconds <= 1800:
        raise ValueError('Finite same-original-raw support only')
    state_path = ROOT/'research/autonomy/state.json'
    state = read_json(state_path)
    from ptcg_lab.pb1_scope import AUTH, CONTROLLER
    if state['controller_thread_id'] != CONTROLLER or state.get('active_job') or state['active_run_id']:
        raise ValueError('Reconcile the sole original job before CPU terminal support')
    config = read_json(run/'config.json')
    if config.get('forward_phase') != 'PB1' or config.get('PB1_authorization') != AUTH:
        raise ValueError('No cross-phase terminal support')
    from ptcg_lab.remote_lease import validate_no_unreconciled_remote
    lease = read_json(run/'remote-job.json')
    validate_no_unreconciled_remote(ROOT, {'remote_job': lease})
    spent = sum(a.get('counted_execution_seconds', a['seconds']) for a in read_json(run/'attempts.json'))
    preparation = run/'controller-preparation-CPU.json'
    if preparation.exists():
        spent += read_json(preparation)['CPU_seconds']
    bound = 1800 if config['engineering_only'] else 28800
    limit = min(args.seconds, bound-spent, lease['deadline_unix']-time.time())
    policy = read_json(ROOT/'research/autonomy/policy.json')
    phase = state['forward_phases']['PB1']
    limit = min(limit, (phase['CPU_hours_max']-(state['budget_used']['cpu_job_wall_hours']-phase['baseline_budget_used']['cpu_job_wall_hours']))*3600,
                (policy['budget']['cpu_job_wall_hours_max']-12-state['budget_used']['cpu_job_wall_hours'])*3600)
    if limit < 30:
        raise ValueError('Original raw and protected compute remainder cannot fit terminal support')
    support = run/'CPU-terminal-support-001'
    support.mkdir(exist_ok=False)
    lock = ROOT/'research/autonomy/job.lock'
    with lock.open('x', encoding='utf-8') as stream:
        json.dump({'pid': os.getpid(), 'created': psutil.Process().create_time(), 'run_id': run.name,
                   'scope': 'PB1 same-original-raw finite terminal support', 'at': utcnow()}, stream)
    state.update(active_run_id=run.name, active_job={'pid': os.getpid(), 'created': psutil.Process().create_time(),
        'run_id': run.name, 'compute_kind': 'cpu', 'job_kind': 'PB1_terminal_archive_support', 'limit_seconds': limit})
    atomic_json(state_path, state)
    code, result = None, 'failed'
    try:
        snapshot = support/'source'
        shutil.copytree(ROOT/'ptcg_lab', snapshot/'ptcg_lab', ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
        shutil.copyfile(__file__, support/'controller-source.py')
        atomic_json(support/'source-manifest.json', {p.relative_to(snapshot).as_posix(): sha256(p)
                    for p in snapshot.rglob('*') if p.is_file()})
        output = run/'postflight'/run.name
        output.mkdir(parents=True, exist_ok=False)
        per_source = {'project_path': str(ROOT), 'source_run_id': run.name}
        atomic_json(support/'input-config.json', per_source)
        atomic_json(support/'experiment.json', {'at': utcnow(), 'same_original_raw': run.name,
            'no_new_attempt_or_research_raw': True, 'CPU_limit_seconds': limit, 'original_raw_prior_net_and_preparation_seconds': spent,
            'parent_terminal_identity': lease, 'no_GPU_or_optimizer_calls': True})
        command = [str(ROOT/'.venv/Scripts/python.exe'), '-I', '-B', '-c',
            "import sys,json;from pathlib import Path;sys.path.insert(0,sys.argv[1]);from ptcg_lab.pb1_archive_audit import run;run(json.loads(Path(sys.argv[2]).read_text(encoding='utf-8')),Path(sys.argv[3]))",
            str(snapshot), str(support/'input-config.json'), str(output)]
        with (support/'stdout.log').open('wb') as out, (support/'stderr.log').open('wb') as err:
            job = KillOnCloseJob()
            try:
                child = subprocess.Popen(command, cwd=ROOT, stdout=out, stderr=err,
                    env={**os.environ, 'CUDA_VISIBLE_DEVICES': '', 'OMP_NUM_THREADS': '1', 'MKL_NUM_THREADS': '1'})
                job.assign(child.pid)
                atomic_json(support/'process.json', {'pid': child.pid, 'created': psutil.Process(child.pid).create_time(), 'argv': command})
                try:
                    code = child.wait(timeout=max(1, limit-(time.monotonic()-started)))
                    result = 'completed' if code == 0 else 'failed'
                except subprocess.TimeoutExpired:
                    result = 'original_support_hard_limit'
            finally:
                job.close()
                if child.poll() is None:
                    child.kill()
                child.wait(timeout=10)
        if code == 0 and not read_json(output/'metrics.json')['complete']:
            raise ValueError('Terminal archive audit did not finish')
    finally:
        elapsed = time.monotonic()-started
        receipt = support/'attempt.json'
        atomic_json(receipt, {'at': utcnow(), 'same_original_raw': run.name, 'attempt': 1,
            'seconds': elapsed, 'CPU_seconds': elapsed, 'GPU_seconds': 0, 'exit_code': code, 'result': result,
            'original_attempt_and_costs_not_rewritten': True, 'no_new_engineering_or_research_raw': True})
        latest = read_json(state_path)
        latest['budget_used']['cpu_job_wall_hours'] += elapsed/3600
        ph = latest['forward_phases']['PB1']
        ph['CPU_seconds_charged'] = (latest['budget_used']['cpu_job_wall_hours']-ph['baseline_budget_used']['cpu_job_wall_hours'])*3600
        ref = {'path': receipt.relative_to(ROOT).as_posix(), 'sha256': sha256(receipt), 'CPU_seconds': elapsed}
        ph.setdefault('support_CPU_receipts', []).append(ref)
        latest.update(active_run_id=None, active_job=None, updated_at=utcnow(), last_completed_action='PB1 terminal archive support '+result+' '+run.name)
        atomic_json(state_path, latest)
        continuation = read_json(ROOT/'research/autonomy/latest-continuation.json')
        continuation.update(at=utcnow(), active_run_id=None, active_job_identity=None, active_cost_not_finalized=False,
                            budget_snapshot=latest['budget_used'])
        continuation['PB1']['latest_terminal_support'] = ref
        atomic_json(ROOT/'research/autonomy/latest-continuation.json', continuation)
        if lock.exists() and read_json(lock)['pid'] == os.getpid():
            lock.unlink()
        print({'source_run_id': run.name, 'result': result, 'CPU_seconds': elapsed, 'no_new_raw': True}, flush=True)
    if code != 0:
        raise SystemExit(code or 1)


if __name__ == '__main__':
    main()
