"""Close completed, inconclusive TR10 and prepare the explicitly requested pause."""
import copy
from collections import Counter
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import atomic_json,read_json,read_series,sha256,utcnow
from ptcg_lab.stage_control import close_hypothesis,validate_activation
from ptcg_lab.remote_lease import validate_no_unreconciled_remote

root=Path(__file__).resolve().parents[1];sp=root/'research/autonomy/state.json';s=read_json(sp)
if s.get('active_job') or s.get('active_run_id') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('All current tasks must finish before closure')
policy=read_json(root/'research/autonomy/policy.json');validate_activation(root,policy,s);validate_no_unreconciled_remote(root,s)
before=copy.deepcopy(s);screen=root/'runs/20261027T105441Z_tr10-independent-480BO3-screen_254cd1'
panel=read_json(screen/'panel-analysis.json');metrics=read_json(screen/'metrics.json');cfg=read_json(screen/'config.json');rows=read_series(screen/'series.jsonl')
assert panel['complete'] and metrics['complete'] and panel['classification']=='inconclusive'
assert panel['both_preregistered_panels_positive'] is False and len(rows)==480 and len({r['series_id'] for r in rows})==480
assert panel['contrast']['ci95'][0]<=0 and panel['original_primary_contrast']['ci95'][0]<=0
counts=Counter(r['cell_id'] for r in rows)
assert len(counts)==16 and all(counts[x['cell_id']]==x['series_count']==30 for x in cfg['matchups'])
assert all(sum(r['candidate_seat']==0 for r in rows if r['cell_id']==cell)==15 for cell in counts)
assert all(metrics[k]==0 for k in ['errors','invalid_actions','timeouts','internal_random_fallbacks'])
evidence=lambda path:dict(path=Path(path).relative_to(root).as_posix(),sha256=sha256(path))
rp=root/'research/autonomy/TR10-result.json'
if rp.exists():raise RuntimeError('Do not close or increment the same hypothesis twice')
authorization=root/'research/autonomy/authorizations/deferred-pause-after-TR10-20261027.json'
assert read_json(authorization)['pause_original_goal_id']==s['goal_id']
training=root/'runs/20261027T094058Z_tr10-original-second-actual-counter_2063d8'
completion=root/'research/autonomy/engineering/TR10-training-and-reliability-complete-20261027.json'
tr=read_json(completion);tm=read_json(training/'metrics.json');assert tm['complete'] and tm['unique_PPO_trained_decisions']==32782
review=read_json(screen/'failure-review.json');assert review['reviewed_series']==16
old_result_hashes={p.relative_to(root).as_posix():sha256(p) for p in (root/'research/autonomy').glob('TR0[1-9]-result.json')}
old_hypotheses={k:copy.deepcopy(v) for k,v in s['research_stage']['hypotheses'].items() if k!='TR10'}
ledger=root/'research/autonomy/CURRENT_VOLUME.json';v=read_json(ledger)
assert sum(r['trained_unique_decisions'] for r in v['families'])==v['actual_unique_training_decisions']==671474
assert sum(r['PPO_updates'] for r in v['families'])==85
atomic_json(screen/'volume-before-TR10-closure.json',v)
row=close_hypothesis(root,policy,s,'TR10',screen.name)
assert row['classification']=='inconclusive' and not row['promotion_eligible']
row['remaining_original_training_attempts']=0
assert s['champion_run_id']==before['champion_run_id'] and s['release_anchor_run_id']==before['release_anchor_run_id']
assert all(s['research_stage']['hypotheses'][k]==old for k,old in old_hypotheses.items())
event='TR10_STANDALONE_EXPORT_AND_FINAL_ANALYSIS_15S_ONCE_20261027'
assert not any(e.get('event')==event for e in s.get('engineering_events',[]))
s['budget_used']['cpu_job_wall_hours']+=15/3600
s.setdefault('engineering_events',[]).append(dict(at=utcnow(),event=event,CPU_seconds=15,
    scope='Conservative standalone metadata/export/binding/panel/public-replay/final-accounting work between jobs; excludes already charged controlled jobs and overlapping monitoring.'))
def score(arm,contrasts):return sum(c['weight']*panel['cells'][c[arm+'_cell']]['score_with_errors_counted_as_losses'] for c in contrasts)
report=dict(at=utcnow(),hypothesis='TR10',classification='inconclusive',promotion_eligible=False,
    original_current_tasks_complete=True,overall_research_success=False,pause_requested_by_user=True,
    training_counts=tr['counts'],PPO_optimizer_minibatch_updates=tr['optimizer_minibatch_updates'],
    training_attempts_used=2,training_attempts_remaining=0,training_wall_seconds=tr['original_two_attempts_seconds'],
    model_sha256=tm['model_sha256'],model_spec='agents/learned/tr10-monte-carlo-hdd2/spec.json',
    full_eight=dict(candidate_score=score('candidate',cfg['contrasts']),anchor_score=score('anchor',cfg['contrasts']),**panel['contrast']),
    original_four=dict(candidate_score=score('candidate',cfg['original_primary_contrasts']),anchor_score=score('anchor',cfg['original_primary_contrasts']),**panel['original_primary_contrast']),
    screening_BO3=480,screening_BO3_per_arm=240,reliability_smoke_BO3=50,
    candidate_reliability_BO3=290,errors=0,illegal_actions=0,timeouts=0,internal_random_fallbacks=0,
    confirmation_triggered=False,confirmation_reason='Both predeclared confidence intervals include zero; no additional1600BO3, posthoc extension or retuning.',
    scientific_interpretation='No independent statistical evidence of improvement over the frozen anchor in either original4 or full8 panel. Opponent-specific gains are mixed; this does not establish an isolated causal lambda effect.',
    failure_review=dict(**evidence(screen/'failure-review.json'),reviewed_series=16,
        public_observations=['Candidate series181 round2 ended with both sides one prize remaining and candidate deck count zero.',
            'Candidate series363 lost both rounds with four and six prizes remaining; losses include large deficits as well as close endings.',
            'No illegal actions, crashes, timeouts or internal random fallback explains the losses; public observations alone do not identify a causal defect.']),
    evidence=dict(training_completion=evidence(completion),panel=evidence(screen/'panel-analysis.json'),
        metrics=evidence(screen/'metrics.json'),candidate_spec=evidence(root/'agents/learned/tr10-monte-carlo-hdd2/spec.json'),
        actual_volume_audit=evidence(root/'runs/20261027T104620Z_actual-PPO-volume-audit_008f9d/metrics.json')),
    actual_project_unique_PPO_trained_decisions=671474,actual_project_PPO_updates=85,
    remaining_to_10M=9328526,old_legacy_ledger_preserved=evidence(root/'research/autonomy/volume-revisions/actual-coverage-20261027/CURRENT_VOLUME.original.json'),
    gross_training_family_actual_decisions_per_second=tr['gross_family_actual_training_decisions_per_second'],
    same_unoptimized_route_10M_projected_GPU_job_hours=tr['projection_10M_GPU_job_hours_same_unoptimized_route'],
    projection_is_not_budget_authorization=True,budget_snapshot=copy.deepcopy(s['budget_used']),
    local_working_set_near_60GiB_resume_requires_capacity_plan=True,
    champion_unchanged=s['champion_run_id'],release_anchor_unchanged=s['release_anchor_run_id'],
    final_holdout_used=False,Kaggle_submitted=False,
    uncompleted_final_gates=['10M training scale','Independent strength qualification','Second training seed','Final retained opponent pool','1000 candidate BO3 reliability','Actual local Linux CPU deployment','Kaggle selftest/20officialnonselftestBO3/rank verification'],
    next_action='Wait for revised human requirements and explicit resume. No next hypothesis, training or evaluation.')
atomic_json(rp,report);ev=evidence(rp);row.update(report_path=ev['path'],report_sha256=ev['sha256'])
v.update(at=utcnow(),total_committed_PPO_updates=85,known_PPO_updates_lower_bound=85,
    forward_supplement='TR10 completed32782 actual unique decisions and5PPOupdates; original independent480BO3 evaluation inconclusive; no promotion. Old scientific decisions/costs/attempts unchanged.')
for family in v['families']:
    if family['hypothesis_id']=='TR10':family.update(scientific_status='completed',classification='inconclusive',promotion_eligible=False,result=ev)
atomic_json(ledger,v);s['scale_ledger'].update(evidence(ledger))
assert all(sha256(root/p)==digest for p,digest in old_result_hashes.items())
pause=dict(at=utcnow(),authorization=evidence(authorization),current_task_finished=True,last_completed_run_id=screen.name,
    report=ev,budget_snapshot=copy.deepcopy(s['budget_used']),unfinished_research_not_marked_success=True,resume_requires_user_instruction=True)
s.setdefault('user_pause_history',[]).append(pause)
s.update(updated_at=utcnow(),status='stopped_by_user',current_phase='TR10_COMPLETE_AWAITING_USER_REQUIREMENTS',
    current_user_pause=pause,goal_status='pause_requested',last_completed_action='TR10 training/fullarchive/50reliability/480independentBO3 and actualvolume audit completed; inconclusive.',next_action=report['next_action'])
atomic_json(sp,s)
c=read_json(root/'research/autonomy/latest-continuation.json')
c.update(at=utcnow(),active_run_id=None,exec_session_id=None,active_job_identity=None,last_completed_run_id=screen.name,
    project_status='stopped_by_user',current_phase=s['current_phase'],platform_pause_requested=True,current_user_pause=pause,
    TR10_result=ev,scale_ledger=evidence(ledger),actual_project_unique_PPO_trained_decisions=671474,actual_project_PPO_updates=85,
    completed_valid_hypotheses=s['research_stage']['completed_valid_hypotheses'],
    consecutive_valid_hypotheses_without_promotion=s['research_stage']['consecutive_valid_hypotheses_without_promotion'],
    diagnostic_hypotheses_remaining=2-s['research_stage']['diagnostic_hypotheses_started'],budget_snapshot=s['budget_used'],
    pending_preparation_accounting=None,next_action=report['next_action'],last_goal_turn_classification='progress',
    known_limitations=['Project research incomplete:671474 actualunique decisions, not10M.',
        'TR10 independent original4/full8 confidence intervals includezero; candidate notpromoted.',
        'Finalpool,secondseed,1000candidateBO3,Linuxdeployment andKaggle gates remain unmet.',
        'Local workset near60GiB; capacity planning is required before any future heavy run.',
        'Future incremental hash cache and600s/1GiB archival route remain unaccepted andunused.',
        'All current jobs ended. Await human revised requirements; no next experiment authorized.'])
atomic_json(root/'research/autonomy/latest-continuation.json',c)
print(dict(project_status=s['status'],classification=row['classification'],counts=report['training_counts'],
    full8=report['full_eight'],original4=report['original_four'],budget=s['budget_used'],report=ev,platform_pause_next=True))
