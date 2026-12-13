"""Preserve the failed sole attempt and prepare an explicit forward-only request."""
import copy
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote

rid='20261027T151831Z_tr11-fixed-opponent-3CPU-basic-learning_a4c4b7';run=ROOT/'runs'/rid
sp=ROOT/'research/autonomy/state.json';s=read_json(sp)
assert not s.get('active_job') and not s.get('active_run_id') and not (ROOT/'research/autonomy/job.lock').exists()
validate_no_unreconciled_remote(ROOT,s)
row=s['research_stage']['hypotheses']['TR11'];assert row['run_ids']==[rid] and row['status']=='started'
attempts=read_json(run/'attempts.json');assert len(attempts)==1 and attempts[0]['status']=='failed'
plan=read_json(ROOT/row['preregistration_path']);assert plan['training_attempts_max']==1 and plan['max_raw_runs']==2
audit_path=ROOT/'research/autonomy/engineering/TR11-zero-update-Linux-path-repair-audit-20261027.json'
audit=read_json(audit_path);assert audit['new_actual_unique_PPO_decisions']==0 and audit['same_invocation_terminal']
assert len(audit['corrected_Linux_paths_full_SHA_verified'])==17
def ref(p):
    p=Path(p)
    if not p.is_absolute():p=ROOT/p
    return {'path':p.relative_to(ROOT).as_posix(),'sha256':sha256(p)}
proposal=ROOT/'research/autonomy/engineering/TR11-zero-update-path-repair-retry-request-20261027.json'
assert not proposal.exists()
lease=read_json(run/'remote-job.json')
atomic_json(proposal,{'at':utcnow(),'status':'proposed_not_authorized_not_started',
    'action':'One forward-authorized TR11 second scientific attempt after zero-update Linux path startup failure; keep original first attempt failed and charged.',
    'reason':'FrozenTR11 permits one training attempt and two rawruns total. Firsttraining raw is consumed. Reopening needs explicit prospective attempt/raw scope; remaining ordinaryraw must still cover800BO3 evaluation.',
    'source_failed_run':rid,'source_failed_attempt':ref(run/'attempts.json'),'zero_update_Linux_audit':ref(audit_path),
    'repair':{'path':'ptcg_lab/continuous_mainline.py','sha256':sha256(ROOT/'ptcg_lab/continuous_mainline.py'),
        'change':'Apply the same POSIX fixed-opponent file-key conversion already used by scientific_resume; retain every file hash and reject aliases/path escape.',
        'targeted_tests_passed':49,'actual_Linux_corrected_paths_verified':17},
    'requested_scope_changes':{'TR11_training_attempts_max':{'from':1,'to':2},
        'TR11_max_raw_runs':{'from':2,'to':3},'global_research_raw_max':{'from':40,'to':41},
        'stage_regular_raw_max':{'from':24,'to':25},'new_raw_research_allowance_increment':1},
    'scientific_target_and_all_parameters_unchanged':True,'new_hypothesis_allowance_increment':0,
    'same_full_parent_run':'20261027T094058Z_tr10-original-second-actual-counter_2063d8',
    'new_actual_unique_target':16384,'evaluation_parent_BO3':400,'evaluation_endpoint_BO3':400,
    'CPU_quota_cores':3,'memory_GiB':32,'one_actually_idle_authorized_GPU_only':True,
    'GPU_and_CPU_hour_caps_unchanged':60,'final_raw_reserve_unchanged':6,
    'final_GPU_hour_reserve_unchanged':8,'final_CPU_hour_reserve_unchanged':12,
    'original_absolute_remote_deadline_unix':lease['deadline_unix'],
    'hypothesis_cumulative_seconds_max_unchanged':28800,'prior_GPU_job_seconds_preserved':attempts[0]['seconds'],
    'no_new_absolute_deadline_or_budget_reset':True,'scientific_strength_gates_not_relaxed':True,
    'no_launch_without_direct_human_authorization':True})
report=ROOT/'research/autonomy/engineering/TR11-first-attempt-zero-update-failure-20261027.json';assert not report.exists()
ar=ROOT/'runs/20261027T150247Z_tr03-fifth256-lossless-before-TR11_aba6bb';am=read_json(ar/'metrics.json')
atomic_json(report,{'at':utcnow(),'classification':'zero_update_startup_failure','run_id':rid,
    'training_target_reached':False,'new_complete_BO3':0,'new_games':0,'new_actual_PPO_decisions':0,'new_PPO_updates':0,
    'failed_before':'League input hash verification before engine initialization, fresh-process audit completion or optimizer.',
    'cause':'Newcontinuous_mainline adapter omitted established Windows-to-POSIX fixed-opponent file-key normalization; Linux treated the backslash literally.',
    'payload_log':ref(run/'remote-results/payload.log'),'attempts':ref(run/'attempts.json'),'terminal_receipt':ref(run/'remote-terminal.json'),
    'charged_GPU_job_seconds':attempts[0]['seconds'],'positive_zero_update_and_actual_Linux_fix_audit':ref(audit_path),
    'local_repair_completed':True,'tests_passed':49,'old_frozen_source_and_configuration_unchanged':True,
    'no_original_training_attempt_remaining':True,'additional_live_launch_performed':False,
    'source_hypothesis_remains_pending_new_explicit_scope_not_counted_valid':True,
    'TR03_archive':{'metrics':ref(ar/'metrics.json'),'files':256,'net_released_bytes':am['logical_bytes_released'],
        'net_released_GiB':am['logical_bytes_released']/2**30,'all_original_bytes_recoverable':True},
    'raw_used':s['budget_used']['executed_research_experiments'],'regular_raw_used':s['research_stage']['regular_raw_runs'],
    'ordinary_raw_remaining_under_current_policy':24-s['research_stage']['regular_raw_runs'],
    'current_project_actual_PPO_decisions_unchanged':671474,'current_project_PPO_updates_unchanged':85,
    'retry_request':ref(proposal),'budget_snapshot':s['budget_used']})
row.update(original_training_attempts_consumed=1,remaining_original_training_attempts=0,
    last_training_outcome='failed_before_new_games_or_optimizer',last_training_failure=ref(report),
    proposed_additional_attempt_requires_explicit_authorization=True)
s.update(status='ready',updated_at=utcnow(),current_phase='TR11_ZERO_UPDATE_STARTUP_FAILED_PATH_REPAIRED',
    TR11_failure_and_repair_report=ref(report),
    next_action='No relaunch: TR11 sole trainingattempt consumed before anynewgame/update. LocalPOSIXrepair49tests and17actualLinuxfilehashes pass. Request forwardsecondTR11attempt plus1ordinaryraw (global41/regular25, final6preserved), within originalabsolute/cumulativetime. Preserve failedrun and allcosts.')
atomic_json(sp,s)
lp=ROOT/'research/autonomy/latest-continuation.json';latest=read_json(lp)
latest.update(at=utcnow(),current_phase=s['current_phase'],project_status='ready',active_run_id=None,exec_session_id=None,
    active_job_identity=None,remote_job_identity=None,last_remote_job_identity=lease,
    TR11_scientific_training_started=True,TR11_first_attempt_failed_before_any_training=True,
    TR11_actual_new_PPO_decisions=0,TR11_failure_and_repair_report=ref(report),
    TR11_retry_request=ref(proposal),budget_snapshot=s['budget_used'],next_action=s['next_action'])
atomic_json(lp,latest)
pp=ROOT/'research/proposals/continuous_mainline_v1/PROGRESS_20261027.json';progress=read_json(pp)
backup=pp.with_name('PROGRESS.before-TR11-first-scientific-failure-20261027.json');assert not backup.exists();atomic_json(backup,progress)
progress.update(at=utcnow(),status='TR11_first_scientific_startup_failed_zero_updates',no_active_controlled_jobs=True,
    scientific_training_started=True,new_actual_PPO_decisions=0,budget_snapshot=s['budget_used'],
    latest_fifth_TR03_archive=ref(ar/'metrics.json'),TR11_failure_and_repair_report=ref(report),
    continuation=s['next_action'])
progress['TR11'].update(training_attempts_consumed=1,remaining_original_training_attempts=0,
    new_games=0,new_actual_PPO_decisions=0)
atomic_json(pp,progress)
latest['progress_report']=ref(pp);atomic_json(lp,latest)
print({'failure_report':ref(report),'retry_request':ref(proposal),'TR03_net_released_GiB':am['logical_bytes_released']/2**30,
    'new_training_decisions':0,'GPU_seconds_charged':attempts[0]['seconds'],
    'ordinary_raw_remaining':24-s['research_stage']['regular_raw_runs'],'no_active_job':True})
