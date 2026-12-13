"""Original failed RSS-monitor case, all originals and once-only costs."""
import datetime,json,pathlib,subprocess,sys,time
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from performance import read,read_job_report,sha,save_new,check_sources,PROJECT
from accounting import availability,snapshot
def main():
 assert not (PROJECT/'research/autonomy/job.lock').exists()
 protocol=read(ROOT/'PERFORMANCE_PROTOCOL.json');check_sources(protocol)
 case='framework-v10-20261108T070512Z-e4140db510';folder=ROOT/'reports'/('job-'+case);raw=read_job_report(folder)
 assert raw['returncode']==1 and raw['terminal']['MainPID']=='0' and not raw['terminal']['ControlGroup']
 assert 'ProcessLookupError: [Errno 3] No such process' in raw['stderr'] and 'sample_RSS' in raw['stderr']
 assert len(list((ROOT/'reports').glob('benchmark-registration-*.json')))==1
 trace=raw['shared_GPU_load']
 invalid={'status':'INVALID_PROCESS_EXIT_RSS_SAMPLING_RACE','at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'case':case,'original_report_sha256':sha(folder/'stdout.json'),'original_native_returncode':1,'original_GPU_seconds':read(folder/'receipt.json')['charged_seconds'],'native_error':raw['stderr'],'latest_observed_durable_generation':0,'latest_observed_model_revision':171,'no_new_PPO_update_observed':True,'GPU_trace_coverage':trace['coverage'],'GPU_trace_maximum_gap_seconds':trace['maximum_gap_seconds'],'GPU_trace_violations':trace['violations'],'new_B_registered':1,'unissued_B_indices':[1,2,3],'replacement_measurements':0,'performance_15pct_assessable':False,'formal_enablement':False,'scientific_credit':0,'old_all_results_originals_fees_preserved':True}
 save_new(ROOT/'reports/FROZEN_PROTOCOL_INVALIDATION.json',invalid)
 (ROOT/'reports/CURRENT_EXECUTION_CONTINUATION.json').write_text(json.dumps(invalid,indent=2),encoding='utf-8')
 if availability(planning_api_version=4)['CPU']*3600<4*1800+150:raise RuntimeError('Protect bounded archival closure and final reserves')
 for name,script,args,bound,bill in [('all-source-originals','run_source_archival_queue.py',['--label','1'],4300,False),('metadata','seal_archive_metadata.py',[],1800,True),('independent-originals','finalize_archives.py',[],1800,True)]:
  began=time.monotonic();print(json.dumps({'CPU_closeout_stage':name}),flush=True)
  try:
   with (ROOT/'reports'/('invalid-close-'+name+'.stdout')).open('x',encoding='utf-8') as out,(ROOT/'reports'/('invalid-close-'+name+'.stderr')).open('x',encoding='utf-8') as err:
    result=subprocess.run([sys.executable,'-B',str(ROOT/script),*args],stdout=out,stderr=err,timeout=bound)
  finally:
   if bill:save_new(ROOT/'reports'/('preparation-invalid-close-'+name+'.json'),{'aggregation_id':'framework-v10-invalid-close-'+name,'kind':'CPU','charged_seconds':time.monotonic()-began,'science_credit':0})
  if result.returncode:raise RuntimeError('Preserve failed closure and review: '+name)
 archive=read(ROOT/'reports/FINAL_ARCHIVE.json');assert archive['complete'] and archive['server_case_census_exactly_covered']
 began=time.monotonic()
 try:
  from shared_trace_check import verify_one
  actual=verify_one(trace,read(ROOT/'reports/VERIFIED_LOCAL_ORIGINAL_HASHES.json'))
  assert actual['coverage']>=.99 and actual['maximum_gap_seconds']<=5 and not actual['violations']
  save_new(ROOT/'reports/FAILED_CASE_TRACE_ORIGINAL_VERIFICATION.json',{'status':'PASS_TRACE_CORRECTNESS_ONLY_FAILED_ROUND_STAYS_INVALID','all_raw_XML_and_parsed_SHA_verified':True,'samples':actual['samples'],'coverage':actual['coverage'],'maximum_gap_seconds':actual['maximum_gap_seconds'],'external_identity':actual['external_identity'],'science_credit':0})
 finally:save_new(ROOT/'reports/preparation-invalid-trace-reconstruction.json',{'aggregation_id':'framework-v10-invalid-trace-reconstruction','kind':'CPU','charged_seconds':time.monotonic()-began,'science_credit':0})
 save_new(ROOT/'reports/preparation-invalid-final-audit.json',{'aggregation_id':'framework-v10-invalid-final-audit','kind':'CPU','charged_seconds':90,'method':'Conservative final no-science/source/accounting/continuation audit allowance.','science_credit':0})
 cost=snapshot(True)
 row={'status':'INVALID_RSS_PROCESS_EXIT_RACE_FULLY_ARCHIVED','completed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'protocol_sha256':sha(ROOT/'PERFORMANCE_PROTOCOL.json'),'invalidation_sha256':sha(ROOT/'reports/FROZEN_PROTOCOL_INVALIDATION.json'),'archive_sha256':sha(ROOT/'reports/FINAL_ARCHIVE.json'),'cost_ledger_sha256':sha(ROOT/'reports/FINAL_COST_LEDGER.json'),'all_originals_retained_both_sides':True,'new_B_registered':1,'unissued_B':3,'replacement_measurements':0,'original_GPU_case_seconds':read(folder/'receipt.json')['charged_seconds'],'this_revision_hours':cost['this_revision_hours'],'cumulative_pending_hours':cost['cumulative_unaggregated_prior_and_v10_hours'],'ordinary_hours_remaining':cost['ordinary_hours_remaining'],'original_4_5_CPU_scope_remaining_hours':cost['scope_hours_remaining']['CPU'],'performance_15pct_assessable':False,'production_activated':False,'all_source_flags_default_OFF':True,'scientific_credit':0,'user_objective_completed':False,'next':'CPU-only deterministic actual Linux process-exit syscall reproduction and fail-closed RSS repair. No GPU or replacement measurement before fresh complete-round authority.'}
 save_new(ROOT/'reports/INVALID_ROUND_CLOSEOUT.json',row);save_new(ROOT/'FINAL_ACCEPTANCE.json',row)
 (ROOT/'reports/CURRENT_EXECUTION_CONTINUATION.json').write_text(json.dumps(row,indent=2),encoding='utf-8');print(json.dumps(row),flush=True)
if __name__=='__main__':main()
