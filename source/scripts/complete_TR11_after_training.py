"""Execute the already authorized, fixed TR11 acceptance sequence serially.

This waits for the existing controller to finish. It never restarts training,
creates a research hypothesis, changes scientific parameters, or bypasses the
canonical runner's locks, budgets, deadlines and preregistrations.
"""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import psutil
from ptcg_lab.io import atomic_json, read_json, sha256, utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.remote_lease import validate_no_unreconciled_remote


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--training-run', required=True)
    args = parser.parse_args()
    rid = args.training_run
    if rid != '20261027T160313Z_tr11-authorized-second-posix-fixed_1eae55':
        raise ValueError('This fixed completion sequence belongs only to the actual TR11 attempt2')
    run = ROOT/'runs'/rid
    state_path = ROOT/'research/autonomy/state.json'
    initial = read_json(state_path)
    if initial['active_run_id'] != rid:
        raise ValueError('Attach only while the intended original controller is active')
    anchor = initial['active_job']
    owner = psutil.Process(anchor['pid'])
    if abs(owner.create_time()-anchor['created']) >= .01:
        raise ValueError('Original controller process identity changed')
    config = read_json(run/'config.json')
    if config['training_attempt_index'] != 2 or config['hypothesis_id'] != 'TR11':
        raise ValueError('Unexpected training identity')
    lease = read_json(run/'remote-job.json')
    wait_deadline = float(lease['deadline_unix'])+300
    plan_path = ROOT/'research/autonomy/engineering/TR11-night-completion-pipeline-20261028.json'
    if plan_path.exists():
        raise RuntimeError('A completion sequence is already registered; never run a duplicate')
    # Freeze the actual local acceptance implementation, not the running GPU snapshot.
    source_paths = sorted([*ROOT.glob('ptcg_lab/*.py'), *ROOT.glob('scripts/*.py')])
    frozen = {p.relative_to(ROOT).as_posix(): sha256(p) for p in source_paths}
    policy_hash = sha256(ROOT/'research/autonomy/policy.json')
    plan = {'at': utcnow(), 'status': 'waiting_for_original_training_terminal',
        'training_run_id': rid, 'original_controller_identity': anchor,
        'process': {'pid': os.getpid(), 'created': psutil.Process().create_time()},
        'wait_deadline_unix': wait_deadline, 'policy_sha256': policy_hash,
        'acceptance_source_sha256': frozen, 'sequential_steps': [],
        'same_canonical_run_experiment_controller': True, 'no_new_training_or_hypothesis': True,
        'no_Goal_chat_subagent_or_heartbeat_created': True}
    # Exclusive creation prevents a second wrapper from attaching concurrently.
    with plan_path.open('x', encoding='utf-8') as stream:
        import json
        json.dump(plan, stream, ensure_ascii=False, indent=2)
    log_path = plan_path.with_suffix('.log')

    def save(status):
        plan.update(at=utcnow(), status=status)
        atomic_json(plan_path, plan)

    def verify_sources():
        if sha256(ROOT/'research/autonomy/policy.json') != policy_hash:
            raise RuntimeError('Effective policy changed; fixed sequence must be reconciled')
        if any(sha256(ROOT/name) != digest for name, digest in frozen.items()):
            raise RuntimeError('Acceptance implementation changed after the fixed sequence was registered')

    def idle():
        state = read_json(state_path)
        if state.get('active_run_id') or state.get('active_job') or (ROOT/'research/autonomy/job.lock').exists():
            raise RuntimeError('Another controlled heavy job is still active')
        validate_no_unreconciled_remote(ROOT, state)
        return state

    def command(arguments):
        verify_sources()
        entry = {'at': utcnow(), 'command': [sys.executable, '-B', *arguments]}
        plan['sequential_steps'].append(entry)
        save('executing_fixed_acceptance')
        started = time.monotonic()
        with log_path.open('a', encoding='utf-8') as log:
            log.write('\n'+utcnow()+' '+repr(entry['command'])+'\n')
            log.flush()
            result = subprocess.run(entry['command'], cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
        entry.update(seconds=time.monotonic()-started, exit_code=result.returncode)
        save('executing_fixed_acceptance')
        if result.returncode:
            raise RuntimeError('Fixed acceptance command failed; retain its original run, fees and evidence')

    def controlled(configuration, label, seconds, research=False):
        before = idle()
        args = ['scripts/run_experiment.py', '--config', configuration, '--label', label, '--wall-seconds', str(seconds)]
        if research:
            args.append('--research')
        command(args)
        after = idle()
        identity = after['last_run_id']
        if identity == before.get('last_run_id'):
            raise RuntimeError('Canonical controller did not create the expected acceptance run')
        directory = ROOT/'runs'/identity
        if canonical_hash(read_json(directory/'config.json')) != canonical_hash(read_json(ROOT/configuration)):
            raise RuntimeError('Canonical acceptance output belongs to a different configuration')
        if not read_json(directory/'metrics.json')['complete']:
            raise RuntimeError('Acceptance run incomplete; do not extend samples or silently retry')
        plan.setdefault('acceptance_run_ids', []).append(identity)
        save('executing_fixed_acceptance')
        return identity

    try:
        while True:
            verify_sources()
            state = read_json(state_path)
            if state.get('active_run_id') not in (rid, None):
                raise RuntimeError('A different controlled job appeared during the fixed wait')
            if not state.get('active_run_id') and not state.get('active_job') and not (ROOT/'research/autonomy/job.lock').exists():
                break
            if time.time() >= wait_deadline:
                raise TimeoutError('Original training terminal reconciliation did not finish within its bounded wait')
            time.sleep(10)
        idle()
        training = read_json(run/'metrics.json')
        if not training.get('complete') or training.get('new_actual_unique_PPO_decisions', 0) < 16384:
            raise RuntimeError('Original training did not complete the frozen actual target; full-state recovery requires its own terminal audit')
        command(['scripts/register_hybrid_materialization.py', '--run', rid])
        controlled('configs/tr11-model-materialization.json', 'tr11-complete-model-materialization', 600)
        command(['scripts/export_rl_agent.py', '--run', rid, '--name', 'tr11-fixed-opponent'])
        command(['scripts/register_TR11_result_audit.py', '--training-run', rid])
        audit = controlled('configs/tr11-incremental-volume-audit.json', 'tr11-new-only-actual-volume', 180)
        command(['scripts/register_TR11_result_audit.py', '--commit-run', audit])
        if not read_json(ROOT/'runs'/audit/'metrics.json')['policy_gradient_health_passed']:
            raise RuntimeError('Full-state optimizer audit found an invalid policy-gradient signal; no endpoint evaluation')
        command(['scripts/prepare_TR11_diagnostic_evaluation.py', '--spec', 'agents/learned/tr11-fixed-opponent/spec.json'])
        smoke = controlled('configs/evaluation/tr11_basic_learning_smoke.json', 'tr11-fixed-50BO3-reliability', 1800)
        smoke_metrics = read_json(ROOT/'runs'/smoke/'metrics.json')
        if any(smoke_metrics[k] for k in ('errors', 'invalid_actions', 'timeouts', 'internal_random_fallbacks')):
            raise RuntimeError('Reliability smoke failed; preserve all results without spending diagnostic research raw')
        diagnostic = controlled('configs/evaluation/tr11_basic_learning_diagnostic.json', 'tr11-fixed-parent-endpoint-800BO3', 3600, research=True)
        command(['scripts/analyze_TR11_diagnostic.py', '--run', diagnostic])
        command(['scripts/finalize_TR11_diagnostic.py', '--evaluation-run', diagnostic, '--smoke-run', smoke, '--audit-run', audit])
        save('complete')
        print({'status': 'complete', 'report': 'research/autonomy/TR11-result.json'}, flush=True)
    except BaseException as error:
        plan['failure'] = {'at': utcnow(), 'type': type(error).__name__, 'message': str(error),
            'no_training_restart_or_sample_extension_attempted': True}
        save('needs_terminal_reconciliation')
        raise


if __name__ == '__main__':
    main()
