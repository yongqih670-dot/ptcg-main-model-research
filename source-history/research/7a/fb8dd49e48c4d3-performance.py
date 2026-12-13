"""Explicit mixed evidence protocol: all historical A4, exactly four NEW B."""
import argparse,datetime,json,math,time
from pathlib import Path
import performance_legacy as legacy
ROOT=Path(__file__).resolve().parent;PROJECT=ROOT.parents[4]
ORDER=[{'arm':'B','variant':v,'case':i+1} for i,v in enumerate(('baseline','candidate','candidate','baseline'))]
read=legacy.read;sha=legacy.sha;save_new=legacy.save_new
read_job_report=legacy.read_job_report;validate_complete=legacy.validate_complete
check_actual_environment=legacy.check_actual_environment;gate_metrics=legacy.gate_metrics
sources=legacy.sources
def parent():
 from accounting import parent_hours
 parent_hours();ref=read(ROOT/'PARENT_REFERENCE.json');folder=PROJECT/ref['parent_revision']
 if folder.resolve()!=folder or not folder.is_relative_to(PROJECT):raise ValueError('Parent reference escaped project')
 return ref,folder
def historical_rows():
 _,old=parent();proof=read(old/'reports/HISTORICAL_A_REUSE_ELIGIBILITY.json')
 if not proof['passed'] or not proof['old_eight_case_protocol_still_invalid'] or not all(proof['gates'].values()):raise ValueError('Complete original A reuse proof required')
 rows=[]
 for original in proof['rows']:
  row=dict(original);folder=old/'reports'/('job-'+row['run_case'])
  if sha(folder/'stdout.json')!=row['report_sha256'] or sha(folder/'receipt.json')!=row['receipt_sha256']:raise ValueError('Historical A observation changed')
  validate_complete(read(folder/'stdout.json'),'A',row['variant'])
  row.update(source_folder=str(folder),evidence_origin='historical_A_before_safety_repair_reused_explicitly')
  rows.append(row)
 if [x['logical_index'] for x in rows]!=list(range(4)):raise ValueError('All four A observations required without selection')
 return rows
def registrations():return sorted((ROOT/'reports').glob('benchmark-registration-*.json'))
def check_sources(protocol):
 if protocol.get('status')!='FROZEN_BEFORE_MEASUREMENT' or protocol.get('order')!=ORDER or protocol.get('new_measurements')!=4:raise ValueError('Exact new B4 frozen protocol required')
 if sources()!=protocol['source_files'] or sha(ROOT/'PARENT_REFERENCE.json')!=protocol['parent_reference_sha256']:raise ValueError('Frozen new source/reference drift')
 parent()
 if historical_rows()!=protocol['historical_A_rows']:raise ValueError('Historical A changed after freeze')
def freeze():
 if (ROOT/'PERFORMANCE_PROTOCOL.json').exists() or registrations():raise ValueError('Never overwrite or restart a frozen protocol')
 from shared_gpu_policy import require_authorization
 require_authorization(ROOT)
 from execution_boundaries import require_preaccept
 require_preaccept(ROOT)
 from control_binding import verify
 verify(ROOT)
 _,old=parent();original=read(old/'PERFORMANCE_PROTOCOL.json');archive=read(old/'reports/FINAL_ARCHIVE.json');original['cost_forecast']['B'].update(bounded_case_seconds=9060,end_to_end_upper_seconds=9300)
 if not archive['complete'] or not archive['server_case_census_exactly_covered']:raise ValueError('Sealed full parent originals required')
 cleanup=read(ROOT/'reports/TERMINAL_DRAFT_ACTUAL_CPU_ACCEPTANCE.json')
 adoption=read(ROOT/'reports/ADOPTED_SUCCESS_PATH_ACCEPTANCE.json')
 tests=read(ROOT/'reports/NEW_SCOPE_REGRESSIONS.json')
 admission=read(ROOT/'reports/FRESH_B4_ADMISSION.json')
 if cleanup['status']!='PASS' or adoption['status']!='PASS' or tests['status']!='PASS' or admission['status']!='PASS':raise ValueError('New control/source/capacity differences not accepted')
 if time.time()-admission['observed_unix']>1200:raise ValueError('Fresh full B4 capacity forecast required')
 if any(sha(ROOT/name)!=digest for name,digest in tests['source_hashes'].items()):raise ValueError('Control authority/source changed after actual regressions')
 if cleanup['draft_sha256']!=sha(ROOT/'fenced_terminal_support.py') or adoption['launcher_sha256']!=sha(ROOT/'run_job.py'):raise ValueError('Adopted control bytes changed after acceptance')
 admission_digest=sha(ROOT/'reports/FRESH_B4_ADMISSION.json')
 admission_receipts=[p for p in sorted((ROOT/'reports').glob('admission-*.json')) if sha(p)==admission_digest]
 if not admission_receipts:raise ValueError('Immutable original admission receipt missing')
 admission_receipt=admission_receipts[-1].relative_to(ROOT).as_posix()
 from ticket_scope import bounds
 policy=read(PROJECT/'research/autonomy/policy.json');limits=bounds(int(policy['execution']['job_wall_hours_max']*3600),ROOT)
 qualified={}
 for arm in ('A','B'):
  item=dict(original['qualification'][arm]);folder=old/'reports'/('job-'+item['case']);raw=read(folder/'stdout.json')
  validate_complete(raw,arm,'candidate')
  if sha(folder/'stdout.json')!=item['report_sha256'] or sha(folder/'receipt.json')!=item['receipt_sha256']:raise ValueError('Original qualification changed')
  item['new_revision_binding']=legacy.qualification_binding(folder);qualified[arm]=item
 protocol={'schema':2,'status':'FROZEN_BEFORE_MEASUREMENT','frozen_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),
  'new_measurements':4,'order':ORDER,'historical_A_rows':historical_rows(),'historical_A_reuse_explicitly_authorized':True,
  'old_protocol_remains_invalid':True,'old_protocol_sha256':sha(old/'PERFORMANCE_PROTOCOL.json'),'parent_invalid_closeout_sha256':sha(old/'reports/INVALID_ATTEMPT_CLOSEOUT.json'),
  'parent_reference_sha256':sha(ROOT/'PARENT_REFERENCE.json'),'source_files':sources(),'qualification':qualified,
  'shared_GPU_policy':require_authorization(ROOT),'shared_GPU_authority_sha256':sha(ROOT/'GPU_SHARED_AUTHORITY.json'),
  'initial_archive_cache_by_arm':original['initial_archive_cache_by_arm'],'environment':original['environment'],'cost_forecast':original['cost_forecast'],
  'new_ticket_policy':{'original_default_whole_job_seconds':7200,'effective_whole_job_seconds':10200,'scope_exception':limits['authority'],'startup_and_terminal_reserve_seconds':240,'maximum_admission_seconds':210,'minimum_terminal_margin_seconds':30},
  'forecast_new_GPU_seconds':37200,'preaccept_GPU_seconds_max':3600,'all_new_GPU_seconds_max':40800,'forecast_server_new_retained_bytes':read(ROOT/'APPROVED_SCOPE_DRAFT.json')['complete_B4_growth_upper_bound_bytes'] if 'complete_B4_growth_upper_bound_bytes' in read(ROOT/'APPROVED_SCOPE_DRAFT.json') else read(ROOT/'reports/FRESH_B4_ADMISSION.json')['forecast_new_retained_plus_closure_bytes'],
  'primary_metric':original['primary_metric'],'native_scope':original['native_scope'],'gates':original['gates'],
  'period_disclosure':'ALL historical A observations used GPU6 before safety repair under the prior no-foreign-process conditions. All NEW B use the same GPU4 under explicitly approved bounded no-foreign-process conditions after repair. Both within-arm comparisons remain homogeneous; no pooled cross-arm timing or universal uncontended-speedup claim. All scientific math/input bytes unchanged; no old B timing used.',
  'acceptance_proof_hashes':{n:sha(ROOT/n) for n in ['reports/ADOPTED_SUCCESS_PATH_ACCEPTANCE.json','reports/NEW_SCOPE_REGRESSIONS.json','reports/TERMINAL_DRAFT_ACTUAL_CPU_ACCEPTANCE.json',admission_receipt]},
  'final_reserves_preserved':{'GPU_hours':8,'CPU_hours':12,'research_raw':6},'science_credit':0,
  'rules':['Exactly four new B cases baseline/candidate/candidate/baseline; all historical A reused without selection.','Every new failure/conflict invalidates this NEW protocol; no replacement samples. Old V4 remains invalid and every fee/outcome is retained.','All NEW B use approved fixed idle GPU4 fixed index/UUID,4CPU,FP32/noAMP/native/PPO/inputs unchanged; localRAM11GiB start and8GiB runtime.','No scientific training, no scientific checkpoint adoption, no Goal/chat/agent/heartbeat or automatic promotion.']}
 from accounting import availability
 remaining=availability(planning_api_version=4)
 if remaining['GPU']<37200/3600-1e-9 or remaining['CPU']<10265.377999999771/3600:raise ValueError('Ordinary budgets cannot cover fixed B4 and closure')
 protocol['ordinary_budget_hours_before_freeze']=remaining
 packet_bytes=sum(x['bytes'] for x in protocol['source_files'].values())
 # Serialize first; exact full packet must fit the original8MiB bound.
 encoded=json.dumps(protocol,indent=2,ensure_ascii=False).encode('utf-8')
 if packet_bytes+len(encoded)>8*2**20 or len(protocol['source_files'])+1>650:raise ValueError('Exact bounded source/protocol packet too large')
 save_new(ROOT/'PERFORMANCE_PROTOCOL.json',protocol);return protocol
def admit_case(index,arm,variant,folder):
 protocol=read(ROOT/'PERFORMANCE_PROTOCOL.json');check_sources(protocol)
 if type(index) is not int or not 0<=index<4 or arm!='B' or ORDER[index]['variant']!=variant:raise ValueError('Only exact four new B identities allowed')
 previous=registrations()
 if len(previous)!=index:raise ValueError('No repeated or skipped measurement')
 for path in previous:
  reg=read(path);result=ROOT/'reports'/('job-'+reg['run_case'])/'stdout.json'
  if not result.exists():raise ValueError('Prior case not fully terminal')
  check_actual_environment(validate_complete(read(result),'B',reg['variant']),protocol)
 save_new(ROOT/'reports'/f'benchmark-registration-{index:02d}.json',{'index':index,'arm':arm,'variant':variant,'run_case':folder.name.removeprefix('job-'),'protocol_sha256':sha(ROOT/'PERFORMANCE_PROTOCOL.json'),'registered_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'evidence_origin':'new_B4'})
 return protocol
def report():
 protocol=read(ROOT/'PERFORMANCE_PROTOCOL.json');check_sources(protocol);rows=historical_rows()
 if len(registrations())!=4:raise ValueError('All four new registrations required')
 for path in registrations():
  reg=read(path);folder=ROOT/'reports'/('job-'+reg['run_case']);raw=read(folder/'stdout.json');s=validate_complete(raw,'B',reg['variant']);fee=read(folder/'receipt.json')
  check_actual_environment(s,protocol);ar=read(folder/'archive-receipt.json');expected=protocol['initial_archive_cache_by_arm']['B']
  if ar['initial_cache_policy']!=expected['policy'] or ar['initial_cache_hashes']!=expected['hashes']:raise ValueError('Frozen original-input-only initial cache required')
  if raw['watchdog']['child_returncode']!=0 or raw['watchdog']['RSS_samples']<1 or not fee['terminal_proven']:raise ValueError('Independent real RSS and terminal evidence required')
  if fee['charged_seconds']>10200:raise ValueError('Original new whole-case bound exceeded')
  rows.append({'arm':'B','variant':reg['variant'],'logical_index':4+reg['index'],'new_execution_index':reg['index'],'run_case':reg['run_case'],'source_folder':str(folder),'evidence_origin':'new_B4_after_safety_repair',
   'end_to_end_seconds':fee['charged_seconds'],'RSS_bytes':raw['watchdog']['peak_owned_process_RSS_bytes']+raw['local_controller_process_RSS_upper_bound_bytes'],'cold_seconds':sum(x['wall_seconds'] for x in s['two_fresh_process_cold_points']),
   'retained_bytes':s['retained_logical_bytes'],'report_sha256':sha(folder/'stdout.json'),'receipt_sha256':sha(folder/'receipt.json')})
 from shared_gpu_policy import performance_gate
 shared_summaries=[read_job_report(ROOT/'reports'/('job-'+read(path)['run_case']))['shared_GPU_load'] for path in registrations()]
 shared_error=None
 try:shared_ok=performance_gate(shared_summaries)
 except ValueError as error:shared_ok=False;shared_error=str(error)
 metrics=gate_metrics(rows)
 metrics['gates']['all_four_complete_balanced_shared_load_traces']=shared_ok
 from final_state_check import compare
 correctness=compare(protocol,rows);metrics['gates'].update(correctness['gates']);metrics['gates'].update(historical_A_reuse_and_source_equivalence=True,identical_frozen_initial_archive_cache=True)
 metrics['passed']=all(metrics['gates'].values())
 result={'status':'PERFORMANCE_PASS' if metrics['passed'] else 'PERFORMANCE_FAIL','rows':rows,**metrics,'complete_state_and_workload_comparison':correctness,'protocol_sha256':sha(ROOT/'PERFORMANCE_PROTOCOL.json'),'historical_A_reused_count':4,'new_B_measured_count':4,'old_protocol_remains_invalid':True,'period_disclosure':protocol['period_disclosure'],'shared_GPU_traces':shared_summaries,'shared_load_gate_error':shared_error,'science_credit':0}
 save_new(ROOT/'reports/FINAL_PERFORMANCE.json',result);return result
if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('action',choices=['freeze','report']);args=parser.parse_args();r=freeze() if args.action=='freeze' else report();print(json.dumps({k:v for k,v in r.items() if k not in ['source_files','qualification','historical_A_rows','rows','environment','initial_archive_cache_by_arm']}))
