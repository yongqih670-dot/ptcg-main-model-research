"""Original gates, four original A rows and four new full-E2E B rows."""
import datetime,json,time
from round_scope import ROOT,PROJECT,ORDER,read,sha,save,sources,authority,protocol_check
from performance_legacy import gate_metrics,validate_complete,read_job_report

def historical_rows():
 ref=read(ROOT/'PARENT_REFERENCE.json');old=PROJECT/ref['parent_revision'];proof=read(old/'reports/HISTORICAL_A_REUSE_ELIGIBILITY.json')
 if not proof['passed'] or not all(proof['gates'].values()):raise ValueError('Historical A exact complete reuse proof required')
 expected=ref['evidence'][str((old/'reports/HISTORICAL_A_REUSE_ELIGIBILITY.json').relative_to(PROJECT)).replace('\\','/')]
 if sha(old/'reports/HISTORICAL_A_REUSE_ELIGIBILITY.json')!=expected:raise ValueError('A proof changed')
 result=[]
 for row in proof['rows']:
  folder=old/'reports'/('job-'+row['run_case'])
  if sha(folder/'stdout.json')!=row['report_sha256'] or sha(folder/'receipt.json')!=row['receipt_sha256']:raise ValueError('Old A observations changed')
  result.append({**row,'source_folder':str(folder),'evidence_origin':'historical_A_original_frozen_metric_unchanged'})
 if len(result)!=4 or [r['logical_index'] for r in result]!=list(range(4)):raise ValueError('Exactly all four A, no selection')
 return result

def freeze():
 authority();scope=read(ROOT/'B4_SCOPE.json')
 if (ROOT/'PERFORMANCE_PROTOCOL.json').exists() or list((ROOT/'reports').glob('benchmark-registration-*.json')):raise ValueError('No re-freeze or restart')
 ref=read(ROOT/'PARENT_REFERENCE.json');v13=ROOT.parent/'v13_20261108_full_B_lifecycle';raw=read(v13/'reports/job-framework-v13-20261108T100047Z-3c0908958c/stdout.json');summary=validate_complete(raw,'B','candidate');ar=read(v13/'reports/job-framework-v13-20261108T100047Z-3c0908958c/archive-receipt.json')
 for name,digest in ref['evidence'].items():
  if sha(PROJECT/name)!=digest:raise ValueError('Prior accepted evidence changed')
 if read(ROOT/'reports/CPU_DIFFERENCE_ACCEPTANCE.json')['status']!='PASS':raise ValueError('New role/archive/timer/failure-policy CPU checks required')
 for name,digest in read(ROOT/'reports/CPU_DIFFERENCE_ACCEPTANCE.json')['source_hashes'].items():
  if sha(ROOT/name)!=digest:raise ValueError('CPU-accepted new control source changed')
 capacity=read(ROOT/'reports/FRESH_ROUND_CAPACITY.json');load=read(ROOT/'reports/FRESH_SHARED_LOAD.json')
 if time.time()-capacity['observed_unix']>1200 or time.time()-load['at_unix']>1200:raise ValueError('Fresh full-round capacity and GPU4 admission required')
 proposal=read(ROOT/'reports/BUDGET_PROPOSAL.json')
 if scope['CPU_total_seconds_max']!=proposal['round_CPU_seconds'] or scope['project_CPU_cap']!=proposal['project_CPU_hours']:raise ValueError('Exact final prospective budget required')
 from shared_gpu_policy import validate_preflight
 validate_preflight(load)
 original=read(PROJECT/ref['parent_revision']/'PERFORMANCE_PROTOCOL.json')
 p={'schema':3,'status':'FROZEN_BEFORE_MEASUREMENT','frozen_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'source_files':sources(),'scope_sha256':sha(ROOT/'B4_SCOPE.json'),'authority_sha256':sha(ROOT/'B4_AUTHORITY.json'),'order':[{'arm':'B','variant':v,'case':i+1} for i,v in enumerate(ORDER)],'historical_A_rows':historical_rows(),'environment':summary['environment'],'expected_positive_optimizer_steps':summary['positive_optimizer_steps'],'expected_actual_batch_sizes':summary['actual_batch_sizes'],'qualification':{'B':{'expected_actual_batch_sizes':summary['actual_batch_sizes'],'expected_positive_optimizer_steps':summary['positive_optimizer_steps'],'expected_successful_epoch_unique':8335,'expected_successful_first_epoch_unique':8335}},'initial_archive_cache_by_arm':{'B':{'policy':ar['initial_cache_policy'],'hashes':ar['initial_cache_hashes']}},'new_ticket_policy':{'scope_exception':None,'GPU_whole_seconds':10200,'GPU_runtime_seconds':9960},'cost_forecast':{'B':{'bounded_case_seconds':9960,'end_to_end_upper_seconds':12300}},'gates':original['gates'],'timing_contract':{'B_primary_start':'controller monotonic start before the case GPU wrapper admission','B_primary_end':'all mandatory complete GPU native/numerics/two cold points/full ACKs/normal monitor/native0, plus full source inventory, fresh hashes, missing exact-byte retention and final census, original CPU cost/proof durability','B_required_CPU_original_archive_in_primary':True,'archive_retransmissions_and_same_ticket_completion_in_primary':True,'report_only_outside_primary':['independent original XML reconstruction','read-only full-state/statistical comparison','display/report formatting'],'GPU_whole_170min_guard_and_charge_remain_GPU_phase_only':True,'all_required_CPU_wall_is_separately_charged_CPU_and_in_primary':True,'case_reliable_monotonic_timer_never_reset':True,'both_B_variants_identical_boundaries':True,'old_A_timers_never_rewritten_or_pooled_with_new_B':True},'failure_rules':read(ROOT/'FAILURE_RULES.json'),'period_disclosure':'Historical A four retain original GPU6/source/timing metric and exact prior eligibility. New B four use fixed idle GPU4 and the same new complete-archival E2E boundary in both variants. No pooled cross-arm speed claim. All scientific input/model/PPO/native/precision bytes unchanged.','fresh_capacity_sha256':sha(ROOT/'reports/FRESH_ROUND_CAPACITY.json'),'source_and_CPU_acceptance_sha256':sha(ROOT/'reports/CPU_DIFFERENCE_ACCEPTANCE.json'),'CPU_seconds_max':scope['CPU_total_seconds_max'],'science_credit':0}
 contract=read(v13/'reports/FULL_ARTIFACT_CONTRACT.json')
 if sha(v13/'reports/FULL_ARTIFACT_CONTRACT.json')!=read(v13/'SINGLE_LIFECYCLE_PROTOCOL.json')['full_artifact_contract_sha256']:raise ValueError('Original complete artifact contract changed')
 p['required_artifacts']=contract['required_files'];p['required_artifact_contract_sha256']=sha(v13/'reports/FULL_ARTIFACT_CONTRACT.json')
 p['CPU_remaining_forecast_by_case']=proposal['CPU_remaining_forecast_by_case']
 encoded=json.dumps(p,indent=2).encode()
 if len(p['source_files'])+1>650 or sum(r['bytes'] for r in p['source_files'].values())+len(encoded)>8*2**20:raise ValueError('Complete fixed packet exceeds original8MiB/650files')
 save(ROOT/'PERFORMANCE_PROTOCOL.json',p);return p

def report():
 p=protocol_check();rows=historical_rows()
 for i in range(4):
  result=read(ROOT/'reports'/('case-'+str(i))/'CASE_ACCEPTED.json')
  if result['status']!='PASS' or result['protocol_sha256']!=sha(ROOT/'PERFORMANCE_PROTOCOL.json'):raise ValueError('Four complete independent accepted B cases required')
  rows.append(result['row'])
 from final_state_check import compare
 exact=compare(p,rows);metrics=gate_metrics(rows)
 from shared_gpu_policy import performance_gate
 traces=[read_job_report(ROOT/'reports'/('job-'+r['run_case']))['shared_GPU_load'] for r in rows if r['arm']=='B'];shared=performance_gate(traces)
 metrics['gates'].update(exact['gates']);metrics['gates']['all_four_complete_balanced_shared_load_traces']=shared;metrics['gates']['historical_A_reuse_exact']=True;metrics['passed']=all(metrics['gates'].values())
 result={'status':'PERFORMANCE_PASS' if metrics['passed'] else 'PERFORMANCE_FAIL','rows':rows,**metrics,'complete_B_state_comparison':exact,'period_disclosure':p['period_disclosure'],'B_primary_includes_all_required_CPU_original_archival':True,'old_A_original_gate_reused_without_new_timing_claim':True,'no_significance_or_extra_samples':True,'no_automatic_replacement_round':True,'formal_enablement':False,'science_credit':0};save(ROOT/'reports/FINAL_PERFORMANCE.json',result);return result
if __name__=='__main__':
 import sys
 try:
  result=freeze() if sys.argv[1]=='freeze' else report() if sys.argv[1]=='report' else (_ for _ in ()).throw(ValueError('freeze/report only'))
  print(json.dumps({'status':result['status'],'science_credit':0}))
 except BaseException as error:
  category='REPORT_PARSE_OR_CONSUMER_ERROR' if isinstance(error,(json.JSONDecodeError,KeyError,TypeError,AttributeError)) else 'DOMAIN_OR_INTEGRITY_GATE' if isinstance(error,ValueError) else 'REPORT_CONSUMER_ERROR'
  save(ROOT/'reports'/('CPU-'+sys.argv[1]+'-failure.json'),{'category':category,'type':type(error).__name__,'error':str(error)});raise
