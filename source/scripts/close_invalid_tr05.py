"""Close failed TR05 while preserving all attempt, budget and stop history."""
import copy
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.stage_control import validate_activation

root=Path(__file__).resolve().parents[1];sp=root/'research/autonomy/state.json';state=read_json(sp)
if state.get('active_job') or (root/'research/autonomy/job.lock').exists():raise RuntimeError('Collect active job first')
validate_no_unreconciled_remote(root,state);validate_activation(root,read_json(root/'research/autonomy/policy.json'),state)
row=state['research_stage']['hypotheses']['TR05']
if row['status']!='started':raise RuntimeError('TR05 already closed; do not repeat closure')
run=root/'runs/20261025T193613Z_tr05-full-forensics_532d03';report=read_json(run/'analysis.json')
if not report['complete'] or report['classification']!='invalid_incomplete_training_target_and_attempts_exhausted' or report['attempts']['remaining']!=0 or report['attempts']['count']!=2:
    raise RuntimeError('Actual full invalid/exhausted evidence is required')
if report['committed_model_cursor']!={'version':1,'trained_decisions':8283,'next_series_id':56} or report['missing_trained_decisions']!=24485:
    raise ValueError('Reinspect unexpected real progress')
before=copy.deepcopy(state)
protected={p:sha256(root/p) for p in ['research/opponents/release_anchor.json','research/opponents/final_holdout_v2.json','research/autonomy/CYCLE_REPORT_2026-10-23.md']}
def evidence(p):return {'path':p.relative_to(root).as_posix(),'sha256':sha256(p)}
result={'at':utcnow(),'hypothesis':'TR05','classification':'invalid','promotion_eligible':False,
    'reason':'Target32768 incomplete; first attempt cleanly stopped for externalGPU occupancy, second terminated when legacy512KiB resource journal filled. Both original training attempts are consumed.',
    'trained_decisions':report['trained_decisions'],'target_decisions':32768,'missing_decisions':report['missing_trained_decisions'],
    'complete_BO3':report['complete_BO3'],'committed_PPO_updates':1,'PPO_minibatch_updates':report['PPO_minibatch_rows'],
    'full_model_and_optimizer_finite':report['all_committed_model_and_optimizer_tensors_finite'],
    'actor_oracle_checks_passed':report['actor_oracle_checks_passed'],'published_checkpoint_sha256':report['published_checkpoint_sha256'],
    'attempts':report['attempts'],'full_failure_archive':'runs/20261025T192352Z_tr05-failure-archive_c69021',
    'forensic_evidence':evidence(run/'analysis.json'),'original_raw_sources_unchanged':True,
    'engineering_root_cause':report['failure_causality'],'competitive_value_gradient_effect':None,
    'champion_unchanged':state['champion_run_id'],'release_anchor_unchanged':state['release_anchor_run_id'],
    'final_holdout_used':False,'valid_hypothesis_count_unchanged':state['research_stage']['completed_valid_hypotheses'],
    'valid_no_promotion_streak_unchanged':state['research_stage']['consecutive_valid_hypotheses_without_promotion'],
    'future_repairs':{'journal':'ptcg_lab/resource_journal.py:8MiB cap/8KiB records, lossless oversized-record encoding;724 planned maximum records for7200s+4children;31localtests passed, actualservercapacitycheck pending.',
        'checkpoint_IO':'Optional one-safe-point identity-checked hash reuse,49localtests passed; actualserverfullstateIOproof pending. Current failed frozen source/config unchanged.',
        'local_capacity':'58.04GiB current footprint. Verify and retire only redundant1.514GiB unzipped installcache backedbyretainedpinnedwheel via controlledlocaljob; preserve allscientificrawrecords/model/config/attempts. Not yet performed.',
        'local_Linux':'Bounded2GiB RAM-guest implementation19testspassed; actualLinuxruntime/4BO3parity not yet run. Originalsetupattempt/timecaps and finalstandards remain.'},
    'next_action':'No furtherTR05attempt, freshinitializer or relabelling. Verify journal/IO changes with an actual bounded CPU-only server chain check; restore localstorage margin and realLinuxCPU validation. Then preregister a genuinely distinct single-variable scientific hypothesis from validatedfullH002, using unchanged final gates and originalledger. Engineeringtestweights cannot qualify.'}
rp=root/'research/autonomy/TR05-result.json'
if rp.exists():raise RuntimeError('Never overwrite closed scientific result')
atomic_json(rp,result)
row.update(status='invalid',classification='invalid',closed_at=utcnow(),promotion_eligible=False,
    result_path=rp.relative_to(root).as_posix(),result_sha256=sha256(rp),failure_analysis=result['forensic_evidence'],
    remaining_original_training_attempts=0,original_training_attempts_consumed=2)
stage=state['research_stage'];stage['events'].append({'at':utcnow(),'event':'hypothesis_invalid','hypothesis_id':'TR05',
    'evidence':result['forensic_evidence'],'valid_count_and_streak_not_incremented':True,'all_costs_attempts_raw_runs_preserved':True})
stage['completed_invalid_hypotheses']=sum(h.get('status')=='invalid' for h in stage['hypotheses'].values())
stage['engineering_tasks']['TR05_FAILURE_ANALYSIS'].update(status='completed',result_evidence=result['forensic_evidence'])
pause=root/'runs/20261025T174630Z_tr05-value-head-only_0d9af6/remote-results/cooperative-pause-acceptance.json'
actual=read_json(pause)
if not actual['complete'] or actual['kernel_frozen']!='0' or actual['resume']['resource_pause_seconds']<5:raise ValueError('Actual cooperative pause proof differs')
state['shared_server_safety'].update(cooperative_pause_runtime_verified=True,cooperative_pause_runtime_evidence=evidence(pause),
    future_long_training_requires_journal_capacity_and_IO_acceptance=True)
state['hybrid_execution']['remote_training_active']=False
state.update(updated_at=utcnow(),current_phase='TR05_INVALID_FUTURE_JOURNAL_IO_AND_LOCAL_CAPACITY_REPAIR',next_action=result['next_action'])
for key in ['budget_used','consecutive_valid_runs_without_promotion','champion_run_id','release_anchor_run_id','blocker']:
    if state[key]!=before[key]:raise ValueError('Invalid closure changed protected ledger '+key)
for key in ['completed_valid_hypotheses','consecutive_valid_hypotheses_without_promotion','regular_raw_runs','final_raw_runs','diagnostic_hypotheses_started']:
    if state['research_stage'][key]!=before['research_stage'][key]:raise ValueError('Invalid closure changed valid/stopping counter '+key)
for path,digest in protected.items():
    if sha256(root/path)!=digest:raise ValueError('Protected history/pool changed')
atomic_json(sp,state)
c=read_json(root/'research/autonomy/latest-continuation.json');c.update(at=utcnow(),goal_status='active',goal_complete=False,
    current_phase=state['current_phase'],active_run_id=None,active_exec_session_id=None,active_job_identity=None,
    gpu_training_currently_active=False,TR05_original_attempts_exhausted=True,TR05_third_attempt_allowed=False,
    TR05_classification='invalid',TR05_result_evidence=evidence(rp),budgets_as_of=state['budget_used'],
    current_scientific_result='TR05 invalid:56completeBO3/8283decisions/1PPOupdate(66minibatches) finite127model/97optimizer/nooracle, but32768targetincomplete.393files523414753bytesfullfailurearchive and forensiccheckpassed.2attempts4894s retained. No strengthverdict/promotion; validstreak3unchanged.',
    next_action=[result['next_action']])
atomic_json(root/'research/autonomy/latest-continuation.json',c)
print({'TR05':'invalid','trained_decisions':8283,'complete_BO3':56,'training_attempts_remaining':0,
    'valid_hypothesis_count':stage['completed_valid_hypotheses'],'no_promotion_streak':stage['consecutive_valid_hypotheses_without_promotion'],
    'champion_unchanged':True,'all_old_fees_preserved':True,'goal_complete':False})
