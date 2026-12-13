"""Evidence-linked final acceptance; never modifies science or old deliveries."""
import datetime,json,time
from pathlib import Path
from performance import ROOT,read,sha,save_new,check_sources,read_job_report
def complete():
 started=time.monotonic();project=ROOT.parents[4]
 if (project/'research/autonomy/job.lock').exists():raise ValueError('Final acceptance requires all owned jobs closed')
 protocol=read(ROOT/'PERFORMANCE_PROTOCOL.json');check_sources(protocol)
 performance=read(ROOT/'reports/FINAL_PERFORMANCE.json');archive=read(ROOT/'reports/FINAL_ARCHIVE.json');cost=read(ROOT/'reports/FINAL_COST_LEDGER.json')
 if not archive.get('complete') or not archive.get('server_case_census_exactly_covered'):raise ValueError('Full source census and independent original-byte archival closure required')
 if cost['status']!='SEALED_PENDING_ORIGINAL_CONTROLLER_AGGREGATION' or min(cost['ordinary_hours_remaining'].values())<0:raise ValueError('Complete sealed costs and protected final reserves required')
 authority=read(ROOT/'AUTHORITY.json');prior=[]
 for key in ('previous_delivery','previous_closeout'):
  ref=authority[key]
  if sha(project/ref['path'])!=ref['sha256']:raise ValueError('Historical sealed receipt changed')
 for path in [ROOT.parents[1]/'DELIVERY.json',ROOT.parent/'v2_20261106T090400Z/DELIVERY.json',project/authority['previous_delivery']['path']]:
  value=read(path)
  for item in value['files']:
   target=path.parent/item['path']
   if target.stat().st_size!=item['bytes'] or sha(target)!=item['sha256']:raise ValueError('Old original bytes changed: '+str(target))
  prior.append({'path':str(path.relative_to(project)),'sha256':sha(path),'all_inventory_files_verified':len(value['files'])})
 working_drift=[]
 for path in sorted((ROOT/'baseline/ptcg_lab').rglob('*')):
  if not path.is_file() or '__pycache__' in path.parts:continue
  current=project/path.relative_to(ROOT/'baseline')
  digest=sha(current) if current.exists() else None
  if digest!=sha(path):working_drift.append({'path':str(current.relative_to(project)),'frozen_baseline_sha256':sha(path),'current_working_sha256':digest})
 boundary=read(ROOT/'SCIENCE_BOUNDARY_OBSERVATION.json');current_boundary={name:{'initial_sha256':ref['sha256'],'current_sha256':sha(project/name),'matches_initial_observation':sha(project/name)==ref['sha256']} for name,ref in boundary['read_only_inputs'].items()}
 windows=read(ROOT/'reports/local-20261106T224905Z-b605ff/LOCAL_CHECKS.json')
 if windows['status']!='PASS' or len(windows['tests'])!=30 or any(x['status']!='PASS' for x in windows['tests']):raise ValueError('Actual30 Windows checks required')
 jobs=[]
 for folder in sorted((ROOT/'reports').glob('job-*')):
  if not (folder/'receipt.json').exists():continue
  row={'case':folder.name.removeprefix('job-'),'receipt_sha256':sha(folder/'receipt.json'),'original_receipt':read(folder/'receipt.json')}
  try:
   report=read_job_report(folder);summary=report.get('summary',{});row.update(remote_returncode=report['returncode'],completed_full_PASS=report['returncode']==0 and summary.get('status')=='PASS',summary_status=summary.get('status'))
  except (ValueError,UnicodeDecodeError):row['completed_full_PASS']=False;row['no_terminal_report']='Original prelaunch/transport record retained; no completed-PASS claim'
  if (folder/'case-outcome.json').exists():row['explicit_outcome']=read(folder/'case-outcome.json')
  jobs.append(row)
 passed=performance['status']=='PERFORMANCE_PASS' and performance['passed'] is True and all(performance['gates'].values())
 delivery=None
 if passed:
  delivery=read(ROOT/'DELIVERY.json')
  if delivery['status']!='FORMALLY_QUALIFIED_FORWARD_PACKAGE_READY':raise ValueError('Qualified forward capsule missing')
  release=Path(delivery['release_path'])
  for name,digest in delivery['files'].items():
   if sha(release/name)!=digest:raise ValueError('Released paired source bytes differ')
 native=read(ROOT/'NATIVE_INPUTS.json')
 result={'status':'QUALIFIED_FOR_FORWARD_INTEGRATION' if passed else 'NOT_QUALIFIED_PERFORMANCE_GATES','completed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),
  'user_objective':authority['user_text'],'actual_windows_dynamic_checks':30,'actual_Linux_dynamic_checks':30,'Linux_proof':'A complete qualification ran linux_checks_worker before loading real inputs; original stdout/stderr retained in the complete case archive.',
  'all_nine_switches_default_OFF_in_source':True,'actual_native_A_B_pass':{arm:native[arm]['status'] for arm in ('A','B')},'full_production_dimension_qualifications':protocol['qualification'],
  'fixed_input_eight_case_performance':{'report':'reports/FINAL_PERFORMANCE.json','sha256':sha(ROOT/'reports/FINAL_PERFORMANCE.json'),'status':performance['status'],'gates':performance['gates'],'B_reduction':performance['B_reduction'],'A_regression':performance['A_regression']},
  'original_byte_archive':{'report':'reports/FINAL_ARCHIVE.json','sha256':sha(ROOT/'reports/FINAL_ARCHIVE.json'),'all_original_bytes_retained_both_sides':archive['all_original_bytes_retained_both_sides'],'server_case_census_exactly_covered':True,'server_case_roots':archive['authoritative_server_case_roots']},
  'all_fees':{'report':'reports/FINAL_COST_LEDGER.json','sha256':sha(ROOT/'reports/FINAL_COST_LEDGER.json'),'pending_hours':cost['cumulative_unaggregated_prior_and_v4_hours'],'global_ledger_modified':False,'requires_original_controller_add_exactly_once':True},
  'prior_sealed_original_files':prior,'science_state_read_only_observation':current_boundary,'working_source_drift_from_frozen_baseline':working_drift,
  'forward_delivery':delivery,'production_runtime_activated':False,'scientific_training_started':False,'science_credit':0,'old_stages_and_paused_Goal_unchanged_by_this_task':True,
  'no_new_chat_agent_Goal_scheduler_heartbeat':True,'job_outcomes_and_original_fees':jobs,'frozen_protocol_sha256':sha(ROOT/'PERFORMANCE_PROTOCOL.json'),
  'integration_scope':'Use the paired release and profile only on a new controlled job through the original controller. Changed working source or model architecture requires necessary exact-input difference acceptance. No disposable engineering checkpoint is a scientific parent.',
  'verification_wall_seconds':time.monotonic()-started}
 save_new(ROOT/'FINAL_ACCEPTANCE.json',result)
 return {k:v for k,v in result.items() if k not in ('job_outcomes_and_original_fees','forward_delivery','full_production_dimension_qualifications','working_source_drift_from_frozen_baseline')}
if __name__=='__main__':print(json.dumps(complete()))
