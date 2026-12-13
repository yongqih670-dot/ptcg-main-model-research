"""Close verified archival and register one bounded existing-data analysis."""
import copy
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.io import atomic_json, read_json, sha256, utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.stage_control import validate_stage_job

state_path = ROOT/'research/autonomy/state.json'
state = read_json(state_path)
if state.get('active_job') or (ROOT/'research/autonomy/job.lock').exists():
    raise RuntimeError('Collect current job first')
validate_no_unreconciled_remote(ROOT, state)
before = copy.deepcopy(state)
archive_run = ROOT/'runs/20261027T064529Z_tr03-third256-lossless-space_05c0b2'
metrics = read_json(archive_run/'metrics.json')
for key in ['complete', 'all_original_encoded_and_reconstructed_full_SHA_verified',
            'actual_production_read_through_all_files_passed',
            'all_model_checkpoint_league_summary_and_old_cost_evidence_unchanged']:
    if metrics.get(key) is not True:
        raise ValueError('Archival verification incomplete')
if metrics['archived_original_files'] != 256:
    raise ValueError('Wrong archival block')
tasks = state['research_stage']['engineering_tasks']
archival_task = tasks['TR03_CLOSED_THIRD_256_TRAJECTORY_LOSSLESS_ARCHIVE']
if archival_task['run_ids'] != [archive_run.name]:
    raise ValueError('Unexpected archival job lineage')
archival_task.update(status='completed', completed_at=utcnow(),
    result_evidence={'path':(archive_run/'metrics.json').relative_to(ROOT).as_posix(),
                     'sha256':sha256(archive_run/'metrics.json')})
source = ROOT/'runs/20261027T043431Z_tr09-hdd2-original-second_dd63bc'
updates = read_json(source/'remote-results/training-updates.json')
identity = 'TR09_COMMITTED_CREDIT_ANALYSIS'
dest = ROOT/'configs/tr09-committed-credit-analysis.json'
prereg = ROOT/'research/autonomy/preregistrations'/f'{identity}.json'
if identity in tasks or dest.exists() or prereg.exists():
    raise RuntimeError('Do not replace existing analysis registration')
cfg = {'project_path':str(ROOT), 'job_kind':'compact_audit',
    'audit_variant':'completed_hybrid_credit_analysis', 'hypothesis_id':identity,
    'workers':1, 'maximum_attempts':1, 'engineering_only':True,
    'no_training_updates':True, 'model_selection_forbidden':True,
    'training_run_id':source.name, 'gamma':1., 'baseline_lambda':.95,
    'selected':[{'version':u['version']-1, 'series_id':sid}
                for u in updates if u['version'] in (3,4) for sid in sorted(u['series_ids'])[:8]],
    'source_evidence_sha256':{p:sha256(source/p) for p in
        ['metrics.json','remote-job.json','remote-results/training-updates.json']},
    'primary_change':'Descriptive comparison of GAE.95 and full-round reward-to-go on preselected existing TR09 trajectories; no optimizer or inference.',
    'success_criteria':'<=300s, <=256MiB raw input,16 previously committed BO3; exact archive reconstruction and complete-round boundaries; no source changes, strength claim, scientific run or new hypothesis.'}
plan = {'at':utcnow(), 'hypothesis_id':identity, 'research':False, 'final':False,
    'diagnostic':False, 'max_raw_runs':1, 'maximum_attempts':1,
    'requested_wall_seconds_max':300, 'allowed_job_kinds':['compact_audit'],
    'config_hashes':[canonical_hash(cfg)], 'scientific_diagnostic_hypotheses_consumed':0,
    'analysis_only_not_a_training_ablation':True}
atomic_json(dest,cfg)
atomic_json(prereg,plan)
tasks[identity] = {'status':'registered', 'diagnostic':False, 'run_ids':[],
    'preregistration_path':prereg.relative_to(ROOT).as_posix(), 'preregistration_sha256':sha256(prereg)}
validate_stage_job(ROOT,cfg,read_json(ROOT/'research/autonomy/policy.json'),state,False,False)
for key in ['budget_used','champion_run_id','release_anchor_run_id']:
    if state[key] != before[key]:
        raise ValueError('Protected ledger changed')
state.update(updated_at=utcnow(), next_action='Run300s bounded analysis of16 already committed TR09 BO3; use observed signal and variance to choose diagnostic, never reopen old hypotheses.')
atomic_json(state_path,state)
c = read_json(ROOT/'research/autonomy/latest-continuation.json')
c.update(at=utcnow(), active_run_id=None, exec_session_id=None,
    last_completed_run_id=archive_run.name, budget_snapshot=state['budget_used'],
    last_goal_turn_classification='progress', next_action=state['next_action'],
    archival_result=archival_task['result_evidence'])
atomic_json(ROOT/'research/autonomy/latest-continuation.json',c)
print({'config':str(dest), 'archival_freed_GiB':metrics['logical_bytes_released']/2**30,
       'selected_BO3':len(cfg['selected']), 'new_scientific_hypothesis':False})
