"""Register one bounded CPU archive verification after scientific training ends."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ptcg_lab.io import atomic_json, read_json, sha256, utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.stage_control import validate_stage_job


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--run', required=True)
    args = parser.parse_args()
    if not args.run or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-' for c in args.run):
        raise ValueError('Unsafe run identity')
    source = ROOT / 'runs' / args.run
    state_path = ROOT / 'research/autonomy/state.json'
    state = read_json(state_path)
    if state.get('active_job') or state.get('active_run_id') or (ROOT/'research/autonomy/job.lock').exists():
        raise RuntimeError('Wait for current controlled job to finish')
    validate_no_unreconciled_remote(ROOT, state)
    metrics = read_json(source/'metrics.json')
    config = read_json(source/'config.json')
    if metrics.get('complete') is not True or config.get('job_kind') != 'remote_train_ppo':
        raise ValueError('Completed remote scientific training required')
    hypothesis = config['hypothesis_id']
    row = state['research_stage']['hypotheses'][hypothesis]
    if source.name not in row['run_ids'] or row['status'] != 'started':
        raise ValueError('Source must belong to the current unfinished hypothesis')
    identity = hypothesis + '_MODEL_MATERIALIZATION'
    tasks = state['research_stage']['engineering_tasks']
    dest = ROOT/'configs'/f'{hypothesis.lower()}-model-materialization.json'
    prereg = ROOT/'research/autonomy/preregistrations'/f'{identity}.json'
    if identity in tasks or dest.exists() or prereg.exists():
        raise RuntimeError('Existing registration must be reconciled, never replaced')
    cfg = {'project_path': str(ROOT), 'job_kind': 'compact_audit',
           'audit_variant': 'completed_hybrid_model_materialization',
           'hypothesis_id': identity, 'budget_hypothesis_id': hypothesis,
           'training_run_id': source.name, 'workers': 1, 'maximum_attempts': 1,
           'engineering_only': True, 'no_training_updates': True,
           'model_selection_forbidden': True,
           'source_evidence_sha256': {n: sha256(source/n) for n in ['metrics.json','config.json','remote-job.json']},
           'success_criteria': 'All archive receipts verify; model bytes exactly match completed training SHA; no training or source evidence rewrite; <=600 seconds.'}
    plan = {'at': utcnow(), 'hypothesis_id': identity, 'research': False,
            'final': False, 'diagnostic': False, 'max_raw_runs': 1,
            'maximum_attempts': 1, 'requested_wall_seconds_max': 600,
            'allowed_job_kinds': ['compact_audit'],
            'config_hashes': [hashlib.sha256(json.dumps(cfg, sort_keys=True, separators=(',',':')).encode()).hexdigest()]}
    atomic_json(dest, cfg)
    atomic_json(prereg, plan)
    tasks[identity] = {'status': 'registered', 'diagnostic': False, 'run_ids': [],
                       'preregistration_path': prereg.relative_to(ROOT).as_posix(),
                       'preregistration_sha256': sha256(prereg)}
    validate_stage_job(ROOT, cfg, read_json(ROOT/'research/autonomy/policy.json'), state, False, False)
    state['updated_at'] = utcnow()
    atomic_json(state_path, state)
    print(dest)


if __name__ == '__main__':
    main()
