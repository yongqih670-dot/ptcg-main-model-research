"""Persist the real in-flight controller identity without rewriting live state."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
root=Path(__file__).resolve().parents[1];s=read_json(root/'research/autonomy/state.json')
rid='20261025T205753Z_tr06-original-second-entropy001_9dc27b';run=root/'runs'/rid
if s['active_run_id']!=rid or not s['active_job']:raise RuntimeError('Collect terminal state before updating continuation')
lease=read_json(run/'remote-job.json')
protected={'research/opponents/release_anchor.json':'e50ade72d159608b06745f65c3a9cf3bfbdc321de34654cda4010f48f2ccd2de',
    'research/opponents/final_holdout_v2.json':'d5131485786e65c077c30dcae67f56dc3fec975b5b87b14a99c36fca677bb6f9',
    'research/autonomy/CYCLE_REPORT_2026-10-23.md':'128846c70246094dcc72526f0460b6f0c0f2f685a294c0c2c71b19f9cd34235e'}
for name,digest in protected.items():
    if sha256(root/name)!=digest:raise ValueError('Protected history changed')
latest=root/'research/autonomy/latest-continuation.json';digest=sha256(latest)
history=root/'research/autonomy/continuation-history'/f'20261026-before-TR06-second.{digest[:16]}.json'
if not history.exists():history.write_bytes(latest.read_bytes())
if sha256(history)!=digest:raise ValueError('Continuation history copy differs')
atomic_json(latest,{'at':utcnow(),'goal_status':'active','goal_complete':False,'turn_classification':'progress',
    'current_phase':'TR06_ORIGINAL_SECOND_SERVER_RUN_ACTIVE','authoritative_state':'research/autonomy/state.json',
    'history_preserved':{'path':history.relative_to(root).as_posix(),'sha256':digest},
    'active_run_id':rid,'active_exec_session_id':60765,'active_job_identity':lease,
    'actual_local_progress':read_json(run/'progress.json'),'current_run_kind':'scientific training only; no independent evaluation yet',
    'TR06_original_scope':{'first_run_id':'20261025T205445Z_tr06-entropy001_df970d','first_attempt_failed_before_SSH_seconds':.297,
        'current_original_attempt':2,'original_training_attempts_consumed_including_active':2,'third_attempt_allowed':False,
        'current_wall_seconds_max':7200,'original_total_seconds_max':14400,'target_decisions':32768,
        'single_learning_change':'entropy_coefficient0.01 ->0.001','full_original_H002_parent':True},
    'TR04_TR05_remain_invalid_with_zero_attempts':True,
    'budget_snapshot':s['budget_used'],'stage_valid_hypotheses':3,'stage_valid_no_promotion_streak':3,
    'final_reserve_unchanged':{'GPU_hours':8,'CPU_hours':12,'research_raw_runs':6},
    'protected_hashes_verified':protected,
    'engineering_completed':{'actual_server_journal_and_IO_acceptance':'research/autonomy/engineering/post-TR05-journal-IO-actual-acceptance-20261026.json',
        'local_verified_cache_transaction':'runs/20261025T204927Z_local-cache-finalization_68c289/metrics.json'},
    'pending_gates':['TR06 complete training target and durable artifacts','independent local reliability/screening/conditional confirmation',
        'second training seed if promoted','final holdout1600-3200BO3/policy','1000zero-faultBO3','actualLOCAL LinuxCPU candidate validation',
        'Kaggle self-test and20normalofficialnonselfBO3 plusrank/score snapshot'],
    'Linux_runtime_setup':'Original setup still never started; deferred to candidate deployment work, not a prerequisite for this server training.',
    'next_action':'Collect active60765/identity-bound run first. No parallel heavyjob. Monitor realGPU/fullactor/bootstrap/completeBO3/checkpoints; then analyze complete terminal outputs and independentlocalBO3 if target achieved. No thirdTR06 attempt or changed gates.'})
print({'active_run_id':rid,'exec_session':60765,'protected_history_hashes_verified':True})
