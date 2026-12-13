"""Bind one local cold audit after the original TR10 controller is terminal."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import atomic_json, read_json, sha256, utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.stage_control import validate_stage_job
from ptcg_lab.tr10_recovery_analysis import FIRST, validate_contract

root = Path(__file__).resolve().parents[1]
sp = root/'research/autonomy/state.json'
s = read_json(sp)
if s.get('active_job') or (root/'research/autonomy/job.lock').exists():
    raise RuntimeError('Collect current controller before registering a new job')
validate_no_unreconciled_remote(root, s)
source = root/'runs'/FIRST
h = s['research_stage']['hypotheses']['TR10']
if h['status'] != 'started' or h['run_ids'] != [FIRST]:
    raise ValueError('Only the original unspent TR10 second attempt may be prepared')
plan = read_json(root/h['preregistration_path'])
if (plan['training_attempts_max'], plan['training_wall_seconds_max']) != (2, 14400):
    raise ValueError('Original scientific scope changed')
reference = read_json(source/'latest-remote-observation-reference.json')
if sha256(root/reference['path']) != reference['sha256']:
    raise ValueError('Final observation changed')
obs = read_json(root/reference['path'])
validate_contract(read_json(source/'config.json'), read_json(source/'attempts.json'),
                  read_json(source/'metrics.json'), obs['files']['progress.json']['data'],
                  obs['files']['checkpoint-commits/index.json']['data']['commits'][-1])
identity = 'TR10_FIRST_FULL_RECOVERY_AND_ACTUAL_COUNT_AUDIT'
if identity in s['research_stage']['engineering_tasks']:
    raise RuntimeError('Existing audit must be reconciled, not granted another allowance')
cfg = dict(project_path=str(root), job_kind='compact_audit', audit_variant='tr10_clean_checkpoint_recovery',
    hypothesis_id=identity, workers=1, maximum_attempts=1, engineering_only=True, model_selection_forbidden=True,
    no_training_updates=True, terminal_observation=reference,
    primary_change='Cold full original TR10 checkpoint/model/optimizer/allRNG/pending/history/archive audit and exact successful optimizer decision accounting; no training.',
    success_criteria='One local600s job, <=768MiB reconstruction, all required SHA plus consumed originals and complete BO3 ledger. Original scientific attempts/time/costs/stops unchanged.')
cp = root/'configs/tr10-original-first-full-recovery-audit.json'
pr = root/f'research/autonomy/preregistrations/{identity}.json'
atomic_json(cp, cfg)
atomic_json(pr, dict(at=utcnow(), hypothesis_id=identity, research=False, final=False, diagnostic=False,
    max_raw_runs=1, maximum_attempts=1, requested_wall_seconds_max=600, allowed_job_kinds=['compact_audit'],
    config_hashes=[canonical_hash(cfg)], no_scientific_attempts_or_time_added=True))
s['research_stage']['engineering_tasks'][identity] = dict(status='registered', diagnostic=False, run_ids=[],
    preregistration_path=pr.relative_to(root).as_posix(), preregistration_sha256=sha256(pr))
validate_stage_job(root, cfg, read_json(root/'research/autonomy/policy.json'), s, False, False)
# The finite prelaunch work was explicitly deferred while the runner held state.
event = 'TR10_LOCAL_PREPARATION_60S_ONCE_20261027'
if not any(e.get('event') == event for e in s.get('engineering_events', [])):
    s['budget_used']['cpu_job_wall_hours'] += 60/3600
    s.setdefault('engineering_events', []).append(dict(at=utcnow(), event=event, CPU_seconds=60,
        scope='Conservative finite targeted tests, metadata/source checks and read-only preparation. Live GPU wall was independently accounted; no duplicated GPU hours.'))
s.update(updated_at=utcnow(), current_phase='TR10_COLD_RECOVERY_AUDIT_REGISTERED',
    next_action='Run sole600s local full recovery audit; retain old consumed cursor24923 and prove actual22283. No new scientific attempts/time, no fresh initializer. Correct cumulative scale only from immutable optimizer evidence.')
atomic_json(sp, s)
print({'config': str(cp), 'scientific_attempts_added': 0, 'budget': s['budget_used']})
