"""Finite original BC480/960 execution after sealed zero-start capacity failure."""
from pathlib import Path
import os, subprocess, sys, time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ptcg_lab.io import read_json, atomic_json, sha256, utcnow
from ptcg_lab.processes import KillOnCloseJob


def main():
    began = time.monotonic()
    sp = ROOT/'research/autonomy/state.json'
    state = read_json(sp)
    ph = state['forward_phases']['PB1']
    if state.get('active_job') or state.get('active_run_id'):
        raise ValueError('Archive support must be fully terminal first')
    failed = ROOT/'runs/20261110T072338Z_pb1-main-bc-science-001_128771/ZERO_START_CAPACITY_FAILURE_SEALED.json'
    if sha256(failed) != 'e2b69895a4e52e9ddfc47a521aeaaf428e4a241bb66be2e3838cc6008a21e6cf':
        raise ValueError('Original zero-start failure seal changed')
    if not read_json(failed)['zero_uploaded_blobs_samples_optimizer_updates']:
        raise ValueError('Cannot restart a positive source')
    protocol_ref = ph['main_science_protocol']
    protocol = read_json(ROOT/protocol_ref['path'])
    if sha256(ROOT/protocol_ref['path']) != protocol_ref['sha256'] or protocol['BC_stop_points']['BC'] != [480, 960]:
        raise ValueError('Frozen BC stops changed')
    if ph['arms']['BC'].get('positive_optimizer_state_exists'):
        raise ValueError('This executor only starts the verified original zero fork')
    if ph['raw_limits']['training']-len(ph['training_run_ids']) < 2:
        raise ValueError('Both BC raw slots must already be authorized')
    cp = ROOT/'configs/pb1-main-bc-science-001.json'
    if sha256(cp) != '42b96cbd53b3f79f2586afc6a52b9f48df6f63c85414befbeb538472eef79660':
        raise ValueError('Reuse exactly the original registered zero config')
    before = [r for r in ph['evaluation_run_ids']
              if read_json(ROOT/'runs'/r/'config.json').get('PB1_evaluation_case') == 'main_BC_before']
    if len(before) != 1 or not read_json(ROOT/'runs'/before[0]/'metrics.json')['complete']:
        raise ValueError('The frozen before200 panel must be complete')
    folder = ROOT/'research/autonomy/activations/PB1-public-replay-20261109/main-BC-finite-executor-002'
    folder.mkdir(exist_ok=False)
    scripts = ['scripts/run_experiment.py', 'scripts/prepare_PB1_main_stage.py',
               'scripts/prepare_PB1_auxiliary_stage.py', 'scripts/prepare_PB1_supervised_continuation.py',
               'scripts/seal_PB1_supervised_endpoint.py', 'scripts/pb1_evaluate.py',
               'scripts/pb1_capacity_preflight.py', 'scripts/pb1_main_BC_finite_executor_002.py']
    runtime = read_json(ROOT/ph['current_runtime_candidate']['path'])
    pinned = {**runtime['runtime_sources'], **{p: sha256(ROOT/p) for p in scripts},
              protocol_ref['path']: protocol_ref['sha256']}
    deadline = time.time()+24*3600
    steps = []
    python = str(ROOT/'.venv/Scripts/python.exe')
    atomic_json(folder/'EXECUTION.json', {'at': utcnow(), 'PID': os.getpid(), 'deadline_unix': deadline,
        'source_hashes': pinned, 'scope': 'Only original480, fixed pilot200, latest-only960, fixed final200',
        'maximum_new_training_raws': 2, 'no_retry_or_automatic_quota_change': True,
        'D_and_C_PPO_still_held': True, 'original_zero_start_raw_and_all_fees_retained': True})

    def charge_admin(seconds, label):
        receipt = folder/f'CPU-admin-{len(steps):03d}.json'
        atomic_json(receipt, {'at': utcnow(), 'CPU_seconds': seconds, 'GPU_seconds': 0,
            'command_purpose': label, 'new_raw': 0, 'no_wait_exemption': True})
        current = read_json(sp)
        if current.get('active_job') or current.get('active_run_id'):
            raise ValueError('Cannot modify accounts while a raw is active')
        current['budget_used']['cpu_job_wall_hours'] += seconds/3600
        phase = current['forward_phases']['PB1']
        phase['CPU_seconds_charged'] = (current['budget_used']['cpu_job_wall_hours']-
            phase['baseline_budget_used']['cpu_job_wall_hours'])*3600
        phase['support_CPU_receipts'].append({'path': receipt.relative_to(ROOT).as_posix(), 'sha256': sha256(receipt)})
        current['updated_at'] = utcnow()
        atomic_json(sp, current)
        lp = ROOT/'research/autonomy/latest-continuation.json'
        latest = read_json(lp)
        latest.update(at=utcnow(), PB1=phase, budget_snapshot=current['budget_used'])
        atomic_json(lp, latest)

    def execute(args, maximum, account_admin=False):
        if any(sha256(ROOT/name) != digest for name, digest in pinned.items()):
            raise ValueError('Pinned executed source changed')
        current = read_json(sp)
        if current.get('active_job') or current.get('active_run_id'):
            raise ValueError('Previous original case is not fully terminal')
        if time.time()+min(maximum, 60) >= deadline:
            raise TimeoutError('Finite stage safety window')
        started = time.monotonic()
        job = KillOnCloseJob()
        try:
            child = subprocess.Popen([python, '-B', *args], cwd=ROOT)
            job.assign(child.pid)
            code = child.wait(timeout=min(maximum, deadline-time.time()))
        finally:
            job.close()
        steps.append({'at': utcnow(), 'argv': args, 'exit_code': code})
        atomic_json(folder/'PROGRESS.json', {'steps': steps})
        if account_admin:
            charge_admin(time.monotonic()-started+2, args[0])
        if code:
            raise RuntimeError('Original command failed; stop without retry or parent restart')

    try:
        for stop_at in [480, 960]:
            if stop_at == 960:
                execute(['scripts/prepare_PB1_supervised_continuation.py', '--role', 'BC', '--stop', '960'], 120, True)
                config_ref = read_json(sp)['forward_phases']['PB1']['last_prepared_config']
                if sha256(ROOT/config_ref['path']) != config_ref['sha256']:
                    raise ValueError('Latest continuation config changed')
                config_path = config_ref['path']
            else:
                config_path = cp.relative_to(ROOT).as_posix()
            receipt = folder/f'capacity-before-{stop_at}.json'
            execute(['scripts/pb1_capacity_preflight.py', '--config', config_path,
                     '--output', receipt.relative_to(ROOT).as_posix()], 120)
            if not read_json(receipt)['can_start']:
                raise RuntimeError('Actual physical/logical capacity gate held before a new raw')
            phase = read_json(sp)['forward_phases']['PB1']
            index = len(phase['role_run_ids'].get('BC', []))+1
            execute(['scripts/run_experiment.py', '--config', config_path, '--label', f'pb1-main-bc-science-{index:03d}',
                '--research', '--wall-seconds', '28800', '--hypothesis',
                f'Fixed main one-pass BC to frozen stop{stop_at}; original full BPTT, no PPO credit or model selection'], 28920)
            phase = read_json(sp)['forward_phases']['PB1']
            rid = phase['role_run_ids']['BC'][-1]
            execute(['scripts/seal_PB1_supervised_endpoint.py', '--run', rid], 120, True)
            seal = read_json(ROOT/'runs'/rid/'SCIENTIFIC_SUPERVISED_ENDPOINT_SEALED.json')
            if seal['actual_complete_training_BO3'] != stop_at or not seal['stage_endpoint_reached']:
                raise RuntimeError('Latest positive state sealed before fixed stop; review remaining raw forecast before continuation')
            if stop_at == 960 and not seal['complete']:
                raise RuntimeError('Latest trained cursor preserved; fixed validation still incomplete')
            case = 'main_BC_pilot' if stop_at == 480 else 'main_BC_final'
            execute(['scripts/prepare_PB1_main_stage.py', '--case', case], 120, True)
            config_ref = read_json(sp)['forward_phases']['PB1']['last_prepared_config']
            execute(['scripts/run_experiment.py', '--config', config_ref['path'], '--label',
                'pb1-'+case.replace('_', '-')+'-001', '--research', '--wall-seconds', '21600',
                '--hypothesis', 'Frozen same-panel200 full BO3 for the registered BC model; no checkpoint selection'], 21720)
        atomic_json(folder/'COMPLETE.json', {'at': utcnow(), 'steps': steps,
            'fixed_BC960_and_both200_panels_complete': True, 'D_and_C_PPO_not_started': True,
            'wall_seconds': time.monotonic()-began})
    except BaseException as exc:
        atomic_json(folder/'FAILED.json', {'at': utcnow(), 'error': str(exc), 'steps': steps,
            'no_automatic_retry_parent_restart_or_quota_change': True})
        raise


if __name__ == '__main__':
    main()
