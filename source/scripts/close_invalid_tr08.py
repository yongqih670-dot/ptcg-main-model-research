"""Close exhausted TR08 from complete actual evidence without changing old counts."""
import argparse,copy,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.stage_control import validate_activation
from ptcg_lab.remote_lease import validate_no_unreconciled_remote

ap=argparse.ArgumentParser();ap.add_argument('--analysis-run',required=True);args=ap.parse_args()
p=Path(__file__).resolve().parents[1];sp=p/'research/autonomy/state.json';s=read_json(sp);before=copy.deepcopy(s)
if s.get('active_job') or (p/'research/autonomy/job.lock').exists():raise RuntimeError('Collect active job first')
validate_activation(p,read_json(p/'research/autonomy/policy.json'),s);validate_no_unreconciled_remote(p,s)
task=s['research_stage']['engineering_tasks']['TR08_FULL_FAILURE_ANALYSIS']
if args.analysis_run not in task['run_ids']:raise ValueError('Analysis outside registered scope')
r=p/'runs'/args.analysis_run;a=read_json(r/'analysis.json');h=s['research_stage']['hypotheses']['TR08']
if h['status']!='started' or len(h['run_ids'])!=2 or h.get('remaining_original_training_attempts')!=0:raise ValueError('Only the original exhausted open TR08 may close')
if not a.get('complete') or a.get('classification')!='invalid_incomplete_training_target_and_attempts_exhausted' or a.get('remaining_original_attempts')!=0 or a['trained_decisions']>=a['target_decisions']:
    raise ValueError('Complete actual invalid postmortem required')
costs=[v for rid in h['run_ids'] for v in read_json(p/'runs'/rid/'attempts.json')]
if len(costs)!=2 or not all(v['status']=='failed' for v in costs) or costs!=a['attempts']:raise ValueError('Original failedattempt expenditure changed')
def ev(path):return {'path':path.relative_to(p).as_posix(),'sha256':sha256(path)}
out=p/'research/autonomy/TR08-result.json'
if out.exists():raise ValueError('Existing TR08 result must never overwrite')
result={'at':utcnow(),'hypothesis_id':'TR08','classification':'invalid','promotion_eligible':False,'failure_analysis':ev(r/'analysis.json'),
    'original_training_run_ids':h['run_ids'],'original_attempts_consumed':2,'remaining_original_training_attempts':0,'original_total_seconds':sum(v['seconds'] for v in costs),
    'trained_decisions':a['trained_decisions'],'target_decisions':a['target_decisions'],'committed_PPO_updates':a['committed_PPO_updates'],
    'untrained_committed_decisions':a['current_committed_untrained_decisions'],'orphan_complete_untrained_decisions':a['orphan_complete_untrained_decisions'],
    'all_original_bytes_models_optimizer_RNG_history_and_costs_preserved':True,'valid_hypothesis_count_and_streak_not_incremented':True,
    'strength_effect':None,'no_third_renamed_fresh_or_partialweight_selection':True,'reason':'Both original attempts failed and training target incomplete. First transportdeadline; second working-set admission while priorcheckpoint pinnedconsumedrollouts under ACKlag.',
    'next':'Repairandactuallyaccept ACKlag two-point consumedreference rotation before any genuinelynew singlevariableH002 research. No TR08continuation.'}
atomic_json(out,result);h.update(status='invalid',classification='invalid',closed_at=utcnow(),promotion_eligible=False,result_path=out.relative_to(p).as_posix(),result_sha256=sha256(out),failure_analysis=ev(r/'analysis.json'))
h.pop('closure_pending',None)
stage=s['research_stage'];stage['completed_invalid_hypotheses']=sum(v.get('classification')=='invalid' for v in stage['hypotheses'].values())
stage['events'].append({'at':utcnow(),'event':'hypothesis_invalid','hypothesis_id':'TR08','evidence':ev(out),'all_old_costs_rawruns_attempts_stops_and_valid_streak_preserved':True})
task.update(status='completed',completed_at=utcnow(),result_evidence=ev(r/'analysis.json'))
for k in ['budget_used','consecutive_valid_runs_without_promotion','champion_run_id','release_anchor_run_id','blocker']:
    if s[k]!=before[k]:raise ValueError('Invalid closure changed protected ledger '+k)
for k in ['completed_valid_hypotheses','consecutive_valid_hypotheses_without_promotion','regular_raw_runs','final_raw_runs']:
    if stage[k]!=before['research_stage'][k]:raise ValueError('Invalid closure changed stage '+k)
s.update(updated_at=utcnow(),current_phase='TR08_INVALID_CLOSED_ACK_LAG_REPAIR_REQUIRED',next_action=result['next']);atomic_json(sp,s)
print({'TR08':'invalid','attempts_remaining':0,'valid_hypotheses':stage['completed_valid_hypotheses'],'valid_no_promotion_streak':stage['consecutive_valid_hypotheses_without_promotion'],'invalid_hypotheses':stage['completed_invalid_hypotheses']})
