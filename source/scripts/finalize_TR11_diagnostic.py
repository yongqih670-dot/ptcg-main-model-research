"""Close the frozen TR11 diagnosis after complete training, archives and BO3s."""
import argparse
import copy
from collections import Counter
from pathlib import Path
import sys
import time

START = time.perf_counter()
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ptcg_lab.io import atomic_json, read_json, read_series, sha256, utcnow
from ptcg_lab.stage_control import close_hypothesis, validate_activation
from ptcg_lab.remote_lease import validate_no_unreconciled_remote


def evidence(path):
    path = Path(path)
    return {'path': path.relative_to(ROOT).as_posix(), 'sha256': sha256(path)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--evaluation-run', required=True)
    parser.add_argument('--smoke-run', required=True)
    parser.add_argument('--audit-run', required=True)
    args = parser.parse_args()
    state_path = ROOT/'research/autonomy/state.json'
    state = read_json(state_path)
    if state.get('active_job') or state.get('active_run_id') or (ROOT/'research/autonomy/job.lock').exists():
        raise RuntimeError('Current controlled job must finish before closure')
    policy = read_json(ROOT/'research/autonomy/policy.json')
    validate_activation(ROOT, policy, state)
    validate_no_unreconciled_remote(ROOT, state)
    stage = state['research_stage']
    hypothesis = stage['hypotheses']['TR11']
    if hypothesis['status'] != 'started':
        raise RuntimeError('TR11 must remain open until its single planned diagnosis finishes')
    destination = ROOT/'research/autonomy/TR11-result.json'
    if destination.exists():
        raise RuntimeError('Never close or increment the same hypothesis twice')
    directories = {}
    for role, identity in [('evaluation', args.evaluation_run), ('smoke', args.smoke_run), ('audit', args.audit_run)]:
        path = (ROOT/'runs'/identity).resolve()
        if path.parent != ROOT/'runs':
            raise ValueError('Run must stay inside the project run directory')
        directories[role] = path
    evaluation = directories['evaluation']
    config = read_json(evaluation/'config.json')
    metrics = read_json(evaluation/'metrics.json')
    panel = read_json(evaluation/'basic-learning-analysis.json')
    if read_json(evaluation/'panel-analysis.json') != panel:
        raise ValueError('Frozen BO3 analysis differs from closure evidence')
    if (evaluation.name not in hypothesis['run_ids'] or config['evaluation_stage'] != 'basic_learning_diagnostic'
            or not metrics['complete'] or not panel['complete'] or panel['promotion_eligible']):
        raise ValueError('Only the complete preregistered nonpromotion diagnosis may close TR11')
    if panel['config_sha256'] != sha256(evaluation/'config.json') or panel['source_series_sha256'] != sha256(evaluation/'series.jsonl'):
        raise ValueError('Analysis inputs changed')
    rows = read_series(evaluation/'series.jsonl')
    if len(rows) != 800 or {r['series_id'] for r in rows} != set(range(800)):
        raise ValueError('Exactly800 distinct complete BO3 records required')
    for cell in ('parent-vs-ppo', 'endpoint-vs-ppo'):
        group = [r for r in rows if r['cell_id'] == cell]
        if len(group) != 400 or Counter(r['candidate_seat'] for r in group) != {0: 200, 1: 200}:
            raise ValueError('Frozen per-arm sample count or seats changed')
    smoke = directories['smoke']
    sm = read_json(smoke/'metrics.json')
    sc = read_json(smoke/'config.json')
    sr = read_series(smoke/'series.jsonl')
    if (sc['hypothesis_id'] != 'TR11_SMOKE' or not sm['complete'] or len(sr) != 50
            or len({r['series_id'] for r in sr}) != 50 or Counter(r['candidate_seat'] for r in sr) != {0: 25, 1: 25}):
        raise ValueError('Complete50BO3 reliability smoke required')
    reliability_keys = ('errors', 'invalid_actions', 'timeouts', 'internal_random_fallbacks')
    if any(sm[k] != 0 for k in reliability_keys):
        raise ValueError('Smoke reliability failed; no scientific closure through this route')
    audit = directories['audit']
    am = read_json(audit/'metrics.json')
    if (not am['complete'] or not am['full_model_optimizer_global_CUDA_CPU_sampler_RNG_present']
            or not am['model_bitwise_matches_checkpoint'] or not am['policy_gradient_health_passed']):
        raise ValueError('Full endpoint state and genuine policy-gradient health must pass')
    training = ROOT/'runs'/config['training_run_id']
    tm = read_json(training/'metrics.json')
    if (training.name not in hypothesis['run_ids'] or not tm['complete']
            or tm['new_actual_unique_PPO_decisions'] < 16384
            or tm['new_actual_unique_PPO_decisions'] != am['new_actual_unique_PPO_decisions']
            or am['training_run_id'] != training.name):
        raise ValueError('Endpoint actual optimizer coverage mismatch')
    materialization = read_json(training/'hybrid-materialization.json')
    if materialization['raw_model_sha256'] != tm['model_sha256']:
        raise ValueError('Raw endpoint reconstruction is not the actual training model')
    ledger_path = ROOT/'research/autonomy/CURRENT_VOLUME.json'
    ledger = read_json(ledger_path)
    if ledger['TR11_incremental_audit'] != evidence(audit/'metrics.json'):
        raise ValueError('Only the verified new-family volume may be committed')
    if (sum(f['trained_unique_decisions'] for f in ledger['families']) != ledger['actual_unique_training_decisions']
            or sum(f['PPO_updates'] for f in ledger['families']) != ledger['total_committed_PPO_updates']):
        raise ValueError('Project actual-volume totals are inconsistent')
    old_hypotheses = {k: copy.deepcopy(v) for k, v in stage['hypotheses'].items() if k != 'TR11'}
    old_results = {p: sha256(p) for p in (ROOT/'research/autonomy').glob('TR*-result.json')}
    protected = {key: state[key] for key in ('champion_run_id', 'release_anchor_run_id', 'goal_id')}
    attempts = [rid for rid in hypothesis['run_ids'] if read_json(ROOT/'runs'/rid/'config.json')['job_kind'] == 'remote_train_ppo']
    if len(attempts) > 3 or len(hypothesis['run_ids']) > 4:
        raise ValueError('TR11 attempts/raw count exceed the explicit authorization')

    # Fixed, outcome-described case selection; public end-of-game summaries only.
    reviewed = []
    for cell in ('parent-vs-ppo', 'endpoint-vs-ppo'):
        losses = sorted((r for r in rows if r['cell_id'] == cell and r['result'] == 'loss'), key=lambda r: r['series_id'])
        for row in losses[:4]:
            reviewed.append({key: row.get(key) for key in ('cell_id', 'series_id', 'candidate_seat', 'result', 'games',
                'statuses', 'policy_invalid_count', 'internal_random_fallback_count')})
    review = {'at': utcnow(), 'selection': 'First four losses by series_id in each arm, or every loss when fewer than four.',
        'source': 'Public terminal round/result/prize-count summaries only; no hidden hand/deck contents.',
        'reviewed_series': len(reviewed), 'cases': reviewed,
        'interpretation': 'End-of-game outcomes describe loss patterns; they do not isolate a causal model defect.',
        'source_series': evidence(evaluation/'series.jsonl')}
    atomic_json(evaluation/'failure-review.json', review)
    result_row = close_hypothesis(ROOT, policy, state, 'TR11', evaluation.name)
    result_row.update(training_attempts_used=len(attempts), authorized_training_attempts_remaining=3-len(attempts),
        closed_no_reopen=True, learning_signal_passed=panel['learning_signal_passed'])
    if result_row['promotion_eligible'] or any(state[k] != v for k, v in protected.items()):
        raise RuntimeError('Diagnostic may not promote or replace protected project identities')
    if any(stage['hypotheses'][k] != v for k, v in old_hypotheses.items()):
        raise RuntimeError('Closure changed an older hypothesis')
    for name, directory in [('TR11_SMOKE', smoke), ('TR11_INCREMENTAL_ACTUAL_VOLUME_AUDIT', audit)]:
        task = stage['engineering_tasks'][name]
        if directory.name not in task['run_ids']:
            raise ValueError('Engineering evidence is outside its own registered task')
        task.update(status='completed', completed_at=utcnow(), result_evidence=evidence(directory/'metrics.json'))
    materialization_task = stage['engineering_tasks']['TR11_MODEL_MATERIALIZATION']
    if len(materialization_task['run_ids']) != 1:
        raise ValueError('Materialization must remain a single registered CPU job')
    materialization_metrics = ROOT/'runs'/materialization_task['run_ids'][0]/'metrics.json'
    if not read_json(materialization_metrics)['complete']:
        raise ValueError('Model materialization job did not complete')
    materialization_task.update(status='completed', completed_at=utcnow(), result_evidence=evidence(materialization_metrics))
    charges = {rid: read_json(ROOT/'runs'/rid/'budget.json') for rid in attempts if (ROOT/'runs'/rid/'budget.json').exists()}
    report = {'at': utcnow(), 'hypothesis': 'TR11', 'classification': result_row['classification'],
        'learning_signal_passed': panel['learning_signal_passed'], 'promotion_eligible': False,
        'overall_research_success': False, 'current_diagnostic_complete': True,
        'training_run_id': training.name, 'training_attempts_used': len(attempts),
        'training_attempt_cap': 3, 'hypothesis_research_raw_used': len(hypothesis['run_ids']), 'hypothesis_raw_cap': 4,
        'counts': {key: tm[key] for key in ('new_complete_BO3', 'new_complete_games', 'new_sampled_decisions',
            'new_actual_unique_PPO_decisions', 'new_PPO_updates', 'unique_PPO_trained_decisions')},
        'inherited_parent_decisions_not_recounted': 32782, 'optimizer_minibatch_updates': am['successful_optimizer_steps'],
        'gradient_health_passed': am['policy_gradient_health_passed'],
        'model_sha256': tm['model_sha256'], 'model_spec': 'agents/learned/tr11-fixed-opponent/spec.json',
        'parent_score': panel['parent_score'], 'endpoint_score': panel['endpoint_score'], 'contrast': panel['contrast'],
        'frozen_learning_gate': 'gain>=0.05 and95%CI lower>0,400 fresh completeBO3 per arm,200/200seats each',
        'reliability_smoke_BO3': 50, 'diagnostic_BO3': 800, 'diagnostic_reliability': {k: metrics[k] for k in reliability_keys},
        'native_environment_seed_not_exposed': True, 'policy_seed_does_not_seed_native_games': True,
        'no_additional_samples_or_model_selection': True, 'milestone_1_only_health_not_scored': True,
        'scientific_interpretation': ('Predeclared basic learning signal passed on the single frozen legal opponent.'
            if panel['learning_signal_passed'] else 'Predeclared basic learning signal was not established on the single frozen legal opponent.'),
        'strength_limit': 'A single training-opponent diagnosis cannot establish general strength or champion qualification.',
        'evidence': {'training_metrics': evidence(training/'metrics.json'), 'terminal': evidence(training/'remote-terminal.json'),
            'materialization': evidence(training/'hybrid-materialization.json'), 'actual_volume_audit': evidence(audit/'metrics.json'),
            'panel': evidence(evaluation/'basic-learning-analysis.json'), 'smoke': evidence(smoke/'metrics.json'),
            'failure_review': evidence(evaluation/'failure-review.json')},
        'actual_project_unique_PPO_trained_decisions': ledger['actual_unique_training_decisions'],
        'actual_project_PPO_updates': ledger['total_committed_PPO_updates'],
        'remaining_to_10M': ledger['remaining_unique_training_decisions'], 'training_attempt_budget_evidence': charges,
        'budget_snapshot': copy.deepcopy(state['budget_used']),
        'champion_unchanged': state['champion_run_id'], 'release_anchor_unchanged': state['release_anchor_run_id'],
        'original_platform_Goal_remains_paused_and_incomplete': True, 'final_holdout_used': False, 'Kaggle_submitted': False,
        'next_action': 'No next hypothesis/training/evaluation under exhausted diagnostic allowance. Retain full evidence and wait for explicit revised research authorization.'}
    elapsed = time.perf_counter()-START
    state['budget_used']['cpu_job_wall_hours'] += elapsed/3600
    state.setdefault('engineering_events', []).append({'at': utcnow(), 'event': 'TR11_TERMINAL_CLOSURE_METADATA_ACTUAL_TIME',
        'CPU_seconds': elapsed, 'scope': 'This standalone closure process only; controlled jobs and overlapping monitoring are already separate.'})
    report['budget_snapshot'] = copy.deepcopy(state['budget_used'])
    atomic_json(destination, report)
    result_ref = evidence(destination)
    result_row.update(report_path=result_ref['path'], report_sha256=result_ref['sha256'])
    for family in ledger['families']:
        if family['hypothesis_id'] == 'TR11':
            family.update(scientific_status=result_row['status'], classification=result_row['classification'],
                learning_signal_passed=panel['learning_signal_passed'], promotion_eligible=False, result=result_ref)
    ledger['at'] = utcnow()
    atomic_json(ledger_path, ledger)
    state['scale_ledger'].update(evidence(ledger_path))
    state.update(updated_at=utcnow(), status='ready', current_phase='TR11_DIAGNOSTIC_COMPLETE_ALLOWANCE_EXHAUSTED',
        last_completed_action='TR11 full training/archive/state audit/50BO3 reliability/800BO3 diagnosis complete; no promotion.',
        next_action=report['next_action'], success=False)
    state['blocker'] = {'code': 'diagnostic_allowance_exhausted', 'detected_at': utcnow(), 'evidence': result_ref,
        'requires': 'Explicit prospective research authorization; original final reserves and all prior stop decisions retained.'}
    if any(sha256(path) != digest for path, digest in old_results.items()):
        raise RuntimeError('Older scientific result bytes changed')
    atomic_json(state_path, state)
    continuation_path = ROOT/'research/autonomy/latest-continuation.json'
    continuation = read_json(continuation_path)
    continuation.update(at=utcnow(), active_run_id=None, exec_session_id=None, active_job_identity=None,
        remote_job_identity=None, current_phase=state['current_phase'], project_status=state['status'],
        last_completed_run_id=evaluation.name, TR11_result=result_ref, scale_ledger=evidence(ledger_path),
        actual_project_unique_PPO_trained_decisions=ledger['actual_unique_training_decisions'],
        actual_project_PPO_updates=ledger['total_committed_PPO_updates'],
        diagnostic_hypotheses_started=stage['diagnostic_hypotheses_started'],
        diagnostic_hypotheses_completed=stage['diagnostic_hypotheses_completed'], diagnostic_hypotheses_remaining=0,
        completed_valid_hypotheses=stage['completed_valid_hypotheses'],
        consecutive_valid_hypotheses_without_promotion=stage['consecutive_valid_hypotheses_without_promotion'],
        budget_snapshot=state['budget_used'], next_action=report['next_action'])
    atomic_json(continuation_path, continuation)
    print({'report': result_ref, 'classification': result_row['classification'],
        'learning_signal_passed': panel['learning_signal_passed'], 'gain': panel['contrast']['gain'],
        'ci95': panel['contrast']['ci95'], 'new_actual_decisions': tm['new_actual_unique_PPO_decisions'],
        'project_actual_decisions': ledger['actual_unique_training_decisions'], 'promotion_eligible': False})


if __name__ == '__main__':
    main()
