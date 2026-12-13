"""Publish live handoff without touching the running runner's state ledger."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from ptcg_lab.io import atomic_json,read_json,sha256,utcnow
rid='20261027T073939Z_tr10-lambda1-diagnostic_df4705'
run=ROOT/'runs'/rid;s=read_json(ROOT/'research/autonomy/state.json')
if s.get('active_run_id')!=rid or not s.get('active_job') or s['active_job']['run_id']!=rid:
    raise ValueError('Reconcile current actual job instead of assuming it is live')
lease=read_json(run/'remote-job.json')
if lease['run_id']!=rid or not lease.get('identity'):raise ValueError('Remote identity missing')
reference=read_json(run/'latest-remote-observation-reference.json')
if sha256(ROOT/reference['path'])!=reference['sha256']:raise ValueError('Runtime observation changed')
observation=read_json(ROOT/reference['path'])
files=observation['files']
bootstrap=files['fresh-gpu-bootstrap.json']['data'];restored=files['fresh-gpu-restore.json']['data']
pause=files['cooperative-pause-acceptance.json']['data']
if (not bootstrap['complete'] or bootstrap['model_tensors']!=127 or not restored['same_GPU_fresh_process_rng_exact']
        or not pause['complete'] or not pause['observed_pause_before_any_optimizer_update']):
    raise ValueError('Actual scientific startup checks are incomplete')
proof={'at':utcnow(),'run_id':rid,'actual_remote_startup_observation':reference,
    'complete_actor_tensors':127,'fresh_optimizer_state_count':0,
    'same_GPU_fresh_process_rng_exact':True,'early_cooperative_pause_and_resume_passed':True,
    'no_scientific_promotion_claim':True,'unique_trained_decisions_in_observation':files['progress.json']['data']['trained_decisions'],
    'local_targeted_tests_passed_distinct':25,
    'forward_evaluation_route':'480screen total(240perarm),1600conditional confirmation total(800perarm). Original4panel andfull8panel both needpositiveCI. All8coveredby50smoke.',
    'local_preparation_accounting_after_current_runner_exits':{'conservative_CPU_seconds':60,
        'scope':'Finite targeted correctness tests, metadata/source checks and read-only SSH probes; current GPU runner wall independently accounted. Do not concurrently rewrite live state.'},
    'platform_resume_limit':'Tool still reports paused; no active-status setter, no secondGoal. UI identified ChatGPT; computer-use forbids automating this UI. Human originalGoal resume requested asynchronously.'}
proof_path=ROOT/'research/autonomy/engineering/TR10-first-live-startup-20261027.json'
atomic_json(proof_path,proof)
c=read_json(ROOT/'research/autonomy/latest-continuation.json')
c.update(at=utcnow(),current_phase='TR10_DIAGNOSTIC_ACTIVE_FIRST',active_run_id=rid,
    exec_session_id=78116,active_job_identity=s['active_job'],remote_job_identity=lease,
    project_status='running',goal_status_observed='paused',same_goal_no_new_controller=True,
    platform_original_goal_resume_required=True,platform_resume_API_available=False,
    budget_snapshot=s['budget_used'],completed_valid_hypotheses=s['research_stage']['completed_valid_hypotheses'],
    consecutive_valid_hypotheses_without_promotion=s['research_stage']['consecutive_valid_hypotheses_without_promotion'],
    diagnostic_hypotheses_started=s['research_stage']['diagnostic_hypotheses_started'],
    diagnostic_hypotheses_remaining=2-s['research_stage']['diagnostic_hypotheses_started'],
    TR10_actual_startup={'path':proof_path.relative_to(ROOT).as_posix(),'sha256':sha256(proof_path)},
    last_goal_turn_classification='progress',
    known_limitations=['Training incomplete; real CPU/GPU probability/value batch parity required before each optimizer.',
        'Scale target remains658538 committed decisions until actual new updates reconcile; pending samples do not count.',
        'Future600s/1GiB asynchronous archive route remains unaccepted and unused.',
        'PlatformGoal paused pending user UI resume, but original current-turn training authorization is active.',
        'OriginalTR04-08invalid/TR09completed stay closed; TR10 only one original first running.'],
    next_action='Poll exact live exec78116 and same remote invocation, never restart from observation timeout. Collect real sampling/PPO/checkpoint/archive statistics. At terminal reconcile full evidence/costs; only complete training may enter materialization/export/50smoke/480screen, conditional1600confirmation. Full state, original spenttime and explicit route review required for any sole remaining originalsecond. Add pending60CPU preparation seconds once after live runner ends.')
atomic_json(ROOT/'research/autonomy/latest-continuation.json',c)
print({'active_run_id':rid,'exec_session_id':78116,'actual_startup':str(proof_path),
       'budget_snapshot':s['budget_used'],'live_state_modified':False})
