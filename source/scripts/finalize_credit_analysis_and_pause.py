"""Finish terminal analysis, preserve all accounts, and honor requested pause."""
import copy
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ptcg_lab.io import atomic_json, read_json, sha256, utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote

sp = ROOT/'research/autonomy/state.json'
s = read_json(sp)
if s.get('active_job') or s.get('active_run_id') or (ROOT/'research/autonomy/job.lock').exists():
    raise RuntimeError('Current task must finish before pausing')
validate_no_unreconciled_remote(ROOT, s)
before = copy.deepcopy(s)
run = ROOT/'runs/20261027T065929Z_tr09-committed-credit-analysis_b768d0'
m = read_json(run/'metrics.json')
attempts = read_json(run/'attempts.json')
if not m['complete'] or m['optimizer_steps'] != 0 or attempts[-1]['status'] != 'completed' or attempts[-1]['exit_code'] != 0:
    raise ValueError('Current analysis is not successfully terminal')
task = s['research_stage']['engineering_tasks']['TR09_COMMITTED_CREDIT_ANALYSIS']
if task['run_ids'] != [run.name]:
    raise ValueError('Analysis identity changed')
pooled = m['pooled']
report = {'at':utcnow(), 'status':'completed_descriptive_analysis_before_user_pause',
    'evidence':{'path':(run/'metrics.json').relative_to(ROOT).as_posix(), 'sha256':sha256(run/'metrics.json')},
    'sample_complete_BO3':len(m['evidence']), 'sample_complete_games':pooled['baseline']['represented_rounds'],
    'sample_previously_trained_decisions':pooled['baseline']['decisions'],
    'raw_advantage_sign_disagreement_fraction':pooled['raw_advantage_sign_disagreement_fraction'],
    'advantage_std_ratio_lambda_one_over_baseline':pooled['lambda_one_advantage_std']/pooled['baseline_advantage_std'],
    'critic_explained_variance':pooled['baseline']['mc_value_explained_variance'],
    'interpretation':'Full-round return removes the bootstrap contribution but produces about2.53x raw advantage standard deviation and6.31% sign disagreements in this selected training sample. This is a bias/variance tradeoff, not proof of policy error or improvement; whole-rollout normalized gradient effects were not measured.',
    'implementation_inspection':'Production already normalizes advantages over the complete rollout and disables minibatch renormalization; no defect found there.',
    'new_scientific_hypothesis_registered':False, 'new_PPO_updates':0, 'new_unique_training_decisions':0,
    'no_final_holdout_access':True, 'next_action':'Wait for user revised requirements. Do not register or launch another experiment until resumed.'}
rp = ROOT/'research/autonomy/engineering/TR09-credit-analysis-before-pause-20261027.json'
if rp.exists():
    raise RuntimeError('Pause report already exists; reconcile without overwriting')
atomic_json(rp,report)
evidence = {'path':rp.relative_to(ROOT).as_posix(), 'sha256':sha256(rp)}
task.update(status='completed', completed_at=utcnow(), result_evidence=evidence)
pause = {'at':utcnow(), 'request':'完成当前任务后先暂停，我要调整后续任务要求',
    'current_task_finished':True, 'last_completed_run_id':run.name,
    'unfinished_research_not_marked_success':True, 'remaining_diagnostic_hypotheses':2,
    'report':evidence, 'budget_snapshot':copy.deepcopy(s['budget_used']),
    'resume_requires_user_instruction':True}
s.setdefault('user_pause_history',[]).append(pause)
s.update(updated_at=utcnow(), status='stopped_by_user',
    next_action=report['next_action'], current_user_pause=pause)
for k in ['budget_used','champion_run_id','release_anchor_run_id','user_stop','blocker']:
    if s.get(k) != before.get(k):
        raise ValueError('Protected historical field changed: '+k)
for k in ['hypotheses','completed_valid_hypotheses','consecutive_valid_hypotheses_without_promotion',
          'diagnostic_hypotheses_started','regular_raw_runs','final_raw_runs']:
    if s['research_stage'].get(k) != before['research_stage'].get(k):
        raise ValueError('Scientific ledger changed: '+k)
atomic_json(sp,s)
c = read_json(ROOT/'research/autonomy/latest-continuation.json')
c.update(at=utcnow(), active_run_id=None, exec_session_id=None,
    last_completed_run_id=run.name, current_phase=s['current_phase'],
    project_status='stopped_by_user', platform_pause_requested=True,
    last_goal_turn_classification='progress', budget_snapshot=s['budget_used'],
    current_user_pause=pause, next_action=report['next_action'],
    known_limitations=['Research remains incomplete; no candidate has qualified for release.',
        '10M target remains658538 unique trained decisions; analysis adds none.',
        'Future archive cadence and next diagnostic require their applicable acceptance and registration.',
        'No new experiment is registered; wait for revised user requirements.'])
atomic_json(ROOT/'research/autonomy/latest-continuation.json',c)
print({'project_status':s['status'], 'current_task_complete':True, 'budget':s['budget_used'],
       'report':evidence, 'new_scientific_hypothesis':False})
