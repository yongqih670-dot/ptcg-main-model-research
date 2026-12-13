"""Audit a completed research PPO resume without training or changing state."""
import argparse
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ptcg_lab.io import read_json, atomic_json, sha256, utcnow
from ptcg_lab.rl_journal import committed_fixed_results
from scripts.run_experiment import verify_snapshot


def audit(run):
    run = run.resolve()
    if run.parent != ROOT / 'runs':
        raise ValueError('Expected a project run')
    state = read_json(ROOT / 'research/autonomy/state.json')
    if state.get('active_job') or (ROOT / 'research/autonomy/job.lock').exists():
        raise ValueError('Wait for the active controlled job to end')
    before = read_json(run / 'pre-resume-audit.json')
    attempts = read_json(run / 'attempts.json')
    config = read_json(run / 'config.json')
    metrics = read_json(run / 'metrics.json')
    updates = read_json(run / 'training-updates.json')
    row = state['research_stage']['hypotheses'][config['hypothesis_id']]
    plan_path = ROOT / row['preregistration_path']
    if sha256(plan_path) != row['preregistration_sha256']:
        raise ValueError('Preregistered training contract changed')
    plan = read_json(plan_path)
    verify_snapshot(run)
    records = {int(p.stem): read_json(p) for p in (run / 'series').glob('[0-9][0-9][0-9][0-9][0-9][0-9].json')}
    used = [sid for u in updates for sid in u['series_ids']]
    prior_version = before['progress']['version']
    before_budget = before['budget_before_resume']
    checks = {
        'research_ppo': read_json(run / 'experiment.json')['kind'] == 'research' and config['job_kind'] == 'train_ppo',
        'two_attempts_checkpoint_then_complete': len(attempts) == 2 and [a['status'] for a in attempts] == ['checkpointed', 'completed'],
        'preregistered_attempt_and_time_caps': len(attempts) <= plan['max_training_attempts'] and sum(a['seconds'] for a in attempts) <= plan['training_wall_seconds_max'] and attempts[-1]['seconds'] <= before['planned_resume_seconds_max'],
        'frozen_snapshot_and_config_verified': sha256(run / 'config.json') == before['config_sha256'],
        'target_complete': metrics.get('complete') is True and metrics['trained_decisions'] >= config['target_decisions'],
        'complete_series_count_matches': len(records) == metrics['completed_series'],
        'every_complete_series_used_once': len(used) == len(set(used)) and set(used) == set(records),
        'no_policy_version_mixing': all(int(records[sid]['policy_version']) == u['version'] - 1 for u in updates for sid in u['series_ids']),
        'prior_committed_update_count_preserved': sum(u['decisions'] for u in updates if u['version'] <= prior_version) == before['progress']['trained_decisions'],
        'next_id_did_not_restart': all(sid < before['progress']['next_series_id'] for u in updates if u['version'] <= prior_version for sid in u['series_ids']),
        'no_duplicate_optimizer_minibatches': all(len({(s['epoch'], s['offset']) for s in u['steps']}) == len(u['steps']) for u in updates),
        'decisions_reconcile': sum(u['decisions'] for u in updates) == metrics['trained_decisions'],
        'trajectory_hashes_and_league_statistics_reconcile': committed_fixed_results(run) == read_json(run / 'league.json')['fixed_training_results'],
        'model_digest_matches': sha256(run / 'model.pt') == metrics['model_sha256'],
        'raw_research_count_unchanged_by_resume': state['budget_used']['executed_research_experiments'] == before['research_run_count_before_resume'],
        'gpu_resume_cost_added': abs(state['budget_used']['gpu_job_wall_hours'] - before_budget['gpu_job_wall_hours'] - sum(a['seconds'] for a in attempts[1:]) / 3600) < 1e-7,
        'download_charge_preserved': state['budget_used']['raw_replay_download_gib'] >= before_budget['raw_replay_download_gib'],
    }
    report = {'at': utcnow(), 'run_id': run.name, 'checks': checks, 'passed': all(checks.values()),
        'trained_decisions': metrics['trained_decisions'], 'complete_series': len(records), 'attempts': attempts,
        'pre_resume_audit_sha256': sha256(run / 'pre-resume-audit.json'), 'promotion_eligible': False,
        'scope': 'Actual research checkpoint continuation and bookkeeping. Original files before resume were not independently rehashed in pre-resume audit; current committed shard hashes and source snapshot are verified. No claim of deterministic native-engine dealing or competitive strength.'}
    atomic_json(run / 'research-resume-audit.json', report)
    return report


if __name__ == '__main__':
    import json
    p = argparse.ArgumentParser(); p.add_argument('run', type=Path); a = p.parse_args()
    result = audit(a.run)
    print(json.dumps(result))
    raise SystemExit(0 if result['passed'] else 1)
