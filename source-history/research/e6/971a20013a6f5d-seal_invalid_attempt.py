"""Seal actual incomplete attempt, original archives and all append-only fees.

Requires complete archives and no active controlled work. Never releases a
profile or calls the scientific controller. Original frozen helpers stay exact.
"""
import datetime,json,math,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];PROJECT=ROOT.parents[4]
sys.path.insert(0,str(ROOT))
from performance import read,save_new,sha,check_sources
from accounting import pending

def main():
 started=time.monotonic()
 if (PROJECT/'research/autonomy/job.lock').exists():raise RuntimeError('Close all exact owned jobs first')
 if (ROOT/'reports/FINAL_COST_LEDGER.json').exists() or (ROOT/'FINAL_ACCEPTANCE.json').exists():raise RuntimeError('Never overwrite sealed evidence')
 check_sources(read(ROOT/'PERFORMANCE_PROTOCOL.json'))
 invalid=read(ROOT/'reports/FROZEN_PROTOCOL_INVALIDATION.json')
 performance=read(ROOT/'reports/FINAL_PERFORMANCE.json')
 archive=read(ROOT/'reports/FINAL_ARCHIVE.json')
 if invalid['registered_count']!=5 or invalid['unissued_indices']!=[5,6,7] or performance['status']!='INVALID_INCOMPLETE_FROZEN_EIGHT':raise ValueError('Original invalid attempt identity differs')
 if not archive['complete'] or not archive['server_case_census_exactly_covered']:raise ValueError('All actual original server roots must be covered')
 save_new(ROOT/'reports/preparation-serial-archive-controller-administration.json',{
  'aggregation_id':'framework-v4-serial-archive-controller-administration','kind':'CPU','charged_seconds':60,
  'method':'Conservative60s for serial queue1/2/3 inventory, publication and administrative CPU. Controlled child job walls and local bundle inverse stages already have separate actual receipts; blocked subprocess waiting is not charged again as a CPU job.',
  'original_journals_sha256':{str(p.relative_to(ROOT)):sha(p) for p in sorted((ROOT/'reports').glob('VERIFIED_FRAMEWORK_PROGRESS-source-archive-*.json'))},'science_credit':0})
 save_new(ROOT/'reports/preparation-invalid-attempt-final-audit-reserve.json',{
  'aggregation_id':'framework-v4-invalid-attempt-final-audit-reserve','kind':'CPU','charged_seconds':60,
  'method':'Conservative60second allowance for this final fee seal, old-original verification, final report and closeout. No later fee-producing monitor may run; record actual elapsed below.','science_credit':0})
 totals,components=pending()
 supplement_path=ROOT/'reports/SUPPLEMENTAL_GPU_EXIT_COST.json';supplement=read(supplement_path)
 original=ROOT/'reports'/('job-'+supplement['case'])/'receipt.json'
 if supplement['kind']!='GPU' or sha(original)!=supplement['original_receipt_sha256']:raise ValueError('Original GPU fee changed')
 if not math.isfinite(supplement['charged_seconds']) or supplement['charged_seconds']<0:raise ValueError('Invalid supplemental fee')
 if sha(ROOT/'reports/FAILED_FIXED_B_ORIGINAL_TERMINAL_TIMING.json')!=supplement['terminal_timing_proof_sha256']:raise ValueError('Original exit timing proof changed')
 if any(x['aggregation_id']==supplement['aggregation_id'] for x in components):raise ValueError('GPU exit tail already counted')
 totals['GPU']+=supplement['charged_seconds']
 components.append({'aggregation_id':supplement['aggregation_id'],'kind':'GPU','seconds':supplement['charged_seconds'],'receipt':supplement_path.relative_to(ROOT).as_posix(),'sha256':sha(supplement_path),'included_in_total':True,'supplement_to_original_unmodified_fee':True})
 ids=[x['aggregation_id'] for x in components]
 if len(ids)!=len(set(ids)):raise ValueError('Duplicate expense aggregation IDs')
 state=read(PROJECT/'research/autonomy/state.json');policy=read(PROJECT/'research/autonomy/policy.json')['budget']
 remaining={kind:policy[kind.lower()+'_job_wall_hours_max']-policy[kind.lower()+'_job_wall_hours_reserved_final']-state['budget_used'][kind.lower()+'_job_wall_hours']-totals[kind]/3600 for kind in ('CPU','GPU')}
 if min(remaining.values())<0:raise ValueError('Ordinary budget exhausted; no final reserve use')
 cost={'aggregation_id':'framework-v4-20261107-all-expenses','status':'SEALED_PENDING_ORIGINAL_CONTROLLER_AGGREGATION','observed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),
       'cumulative_unaggregated_prior_and_v4_hours':{k:v/3600 for k,v in totals.items()},
       'prior_versions_unchanged_hours':{'CPU':1.6655555555555555,'GPU':.0881074999999934},
       'this_revision_hours':{'CPU':totals['CPU']/3600-1.6655555555555555,'GPU':totals['GPU']/3600-.0881074999999934},
       'ordinary_hours_remaining':remaining,'components':components,
       'supplemental_GPU_exit_tail_included_exactly_once':True,
       'all_failed_stopped_prelaunch_and_successful_jobs_preserved':True,
       'preparation_concurrent_remote_jobs_conservatively_double_charged':True,
       'local_light_test_receipts_included_in_conservative_preparation_not_added_twice':True,
       'wait_exemption_seconds':0,'science_credit':0,
       'scientific_experiment_counter_unchanged':state['budget_used']['executed_research_experiments'],
       'global_policy_sha256':sha(PROJECT/'research/autonomy/policy.json'),'global_state_sha256':sha(PROJECT/'research/autonomy/state.json'),
       'global_ledger_modified':False,
       'aggregation_rule':'Add each aggregation once. Prior1.6655555556CPU/.0881075GPU is separately shown; do not add already imported versions twice. Original B619.547GPU remains, positive exit tail is a distinct additional component.'}
 save_new(ROOT/'reports/FINAL_COST_LEDGER.json',cost)
 from final_report import complete
 final=complete()
 elapsed=time.monotonic()-started
 closeout={'status':'INVALID_ATTEMPT_FULLY_ARCHIVED_NOT_FORMALLY_QUALIFIED','at':datetime.datetime.now(datetime.timezone.utc).isoformat(),
           'objective_completed':False,'framework_formal_activation_allowed':False,'scientific_training_started':False,
           'registered_measurements':5,'full_PASS_measurements':4,'failed_measurement_index':4,'unissued_measurement_indices':[5,6,7],
           'B_15pct_performance_judgment':'NOT_AVAILABLE','all_nine_switches_default_OFF':True,
           'full_archival_census_roots':archive['authoritative_server_case_roots'],
           'ordinary_hours_remaining':remaining,'all_original_expenses_and_failed_cases_retained':True,
           'original_and_supplemental_GPU_fees':{'original_seconds':supplement['original_charged_seconds'],'supplemental_seconds':supplement['charged_seconds']},
           'frozen_v4_source_byte_exact':True,
           'next_step':'Review an explicitly NEW protocol after exact owned terminal cleanup and stronger initial host-memory admission. Historical A may be reused only after the separate full-state/passing-path eligibility proof and explicit new-protocol approval; otherwise use a new full eight. The old protocol remains invalid and its failed B/costs remain. The prior exactly-eight135minute authority is not reused.',
           'final_audit_actual_wall_seconds':elapsed,'conservative_final_audit_allowance_seconds':60,
           'final_audit_within_allowance':elapsed<=60,
           'files':{name:sha(ROOT/name) for name in ['reports/FINAL_PERFORMANCE.json','reports/FINAL_ARCHIVE.json','reports/FINAL_COST_LEDGER.json','FINAL_ACCEPTANCE.json','reports/FROZEN_PROTOCOL_INVALIDATION.json','reports/HISTORICAL_A_REUSE_ELIGIBILITY.json','reports/NEXT_REVISION_CONCRETE_PROPOSAL.json','reports/DRAFT_FORWARD_PROTOCOL_REUSE_A_NEW_B4.json','reports/TERMINAL_DRAFT_ACTUAL_CPU_ACCEPTANCE.json','reports/next-revision-draft/DRAFT_REVIEW.json']},
           'science_credit':0,'no_new_Goal_chat_agent_heartbeat':True}
 save_new(ROOT/'reports/INVALID_ATTEMPT_CLOSEOUT.json',closeout)
 if elapsed>60:raise RuntimeError('Record append-only extra final audit cost; sealed original must remain')
 print(json.dumps({k:v for k,v in closeout.items() if k not in ['files']}))
if __name__=='__main__':main()
