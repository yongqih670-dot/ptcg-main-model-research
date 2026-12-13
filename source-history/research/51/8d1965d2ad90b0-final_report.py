"""Final actual mixed-evidence acceptance, protected costs and optional capsule."""
import datetime,json,time
from pathlib import Path
from performance import ROOT,PROJECT,read,sha,save_new,check_sources,parent,read_job_report

def complete():
 began=time.monotonic()
 if (PROJECT/'research/autonomy/job.lock').exists():raise ValueError('All controlled tasks must be terminal')
 protocol=read(ROOT/'PERFORMANCE_PROTOCOL.json');check_sources(protocol);_,old=parent()
 performance=read(ROOT/'reports/FINAL_PERFORMANCE.json');archive=read(ROOT/'reports/FINAL_ARCHIVE.json');cost=read(ROOT/'reports/FINAL_COST_LEDGER.json')
 if not archive['complete'] or not archive['server_case_census_exactly_covered'] or not archive['all_original_bytes_retained_both_sides']:raise ValueError('All new originals and authoritative census must close')
 if cost['status']!='SEALED_PENDING_ORIGINAL_CONTROLLER_AGGREGATION' or min(cost['ordinary_hours_remaining'].values())<0:raise ValueError('Actual fees and original final reserves must be protected')
 traces=read(ROOT/'reports/SHARED_TRACE_RECONSTRUCTION.json')
 accepted=performance['status']=='PERFORMANCE_PASS' and performance['passed'] is True and all(performance['gates'].values()) and traces['passed']
 delivery=None
 if accepted:
  delivery=read(ROOT/'DELIVERY.json')
  if delivery['status']!='FORMALLY_QUALIFIED_FORWARD_PACKAGE_READY':raise ValueError('Forward capsule missing')
  for name,digest in delivery['files'].items():
   if sha(Path(delivery['release_path'])/name)!=digest:raise ValueError('Forward source capsule bytes changed')
 drift=[]
 for file in sorted((ROOT/'baseline/ptcg_lab').rglob('*')):
  if not file.is_file() or '__pycache__' in file.parts:continue
  current=PROJECT/file.relative_to(ROOT/'baseline');actual=sha(current) if current.exists() else None
  if actual!=sha(file):drift.append({'path':current.relative_to(PROJECT).as_posix(),'frozen_baseline_sha256':sha(file),'working_source_sha256':actual})
 outcomes=[]
 for folder in sorted((ROOT/'reports').glob('job-*')):
  if not (folder/'receipt.json').exists():continue
  row={'case':folder.name.removeprefix('job-'),'original_fee':read(folder/'receipt.json'),'original_fee_sha256':sha(folder/'receipt.json')}
  try:
   report=read_job_report(folder);row.update(original_remote_returncode=report['returncode'],completed_full_PASS=report['returncode']==0 and report.get('summary',{}).get('status')=='PASS')
  except (ValueError,UnicodeDecodeError):row['completed_full_PASS']=False
  outcomes.append(row)
 result={'status':'QUALIFIED_FOR_FORWARD_INTEGRATION' if accepted else 'NOT_QUALIFIED_PERFORMANCE_GATES',
  'completed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'user_objective':'Complete full framework optimization for subsequent formal use; no scientific training.',
  'explicit_authority_sha256':sha(ROOT/'FORWARD_BENCHMARK_AUTHORITY.json'),'frozen_protocol_sha256':sha(ROOT/'PERFORMANCE_PROTOCOL.json'),
  'evidence_mix':{'historical_A_observations':4,'new_B_measurements':4,'all_A_included_without_selection':True,'period_disclosure':protocol['period_disclosure']},
  'original_V4_still_invalid_and_all_records_retained':{'closeout_sha256':sha(old/'reports/INVALID_ATTEMPT_CLOSEOUT.json'),'archive_sha256':sha(old/'reports/FINAL_ARCHIVE.json'),'cost_sha256':sha(old/'reports/FINAL_COST_LEDGER.json')},
  'B_reduction':performance['B_reduction'],'A_regression':performance['A_regression'],'all_gates':{**performance['gates'],'independent_shared_trace_reconstruction':traces['passed']},
  'shared_GPU_policy':protocol['shared_GPU_policy'],'actual_round_only_shared_GPU_authority':read(ROOT/'GPU_SHARED_AUTHORITY.json'),'shared_GPU_authority_sha256':protocol['shared_GPU_authority_sha256'],'shared_trace_reconstruction_sha256':sha(ROOT/'reports/SHARED_TRACE_RECONSTRUCTION.json'),
  'superseded_V5_unissued_revision':read(ROOT/'PARENT_REFERENCE.json')['superseded_unissued_revision'],
  'performance':{'path':'reports/FINAL_PERFORMANCE.json','sha256':sha(ROOT/'reports/FINAL_PERFORMANCE.json')},
  'new_original_archive':{'path':'reports/FINAL_ARCHIVE.json','sha256':sha(ROOT/'reports/FINAL_ARCHIVE.json'),'server_case_roots':archive['authoritative_server_case_roots'],'all_bytes_both_sides':True},
  'all_fees':{'path':'reports/FINAL_COST_LEDGER.json','sha256':sha(ROOT/'reports/FINAL_COST_LEDGER.json'),'cumulative_pending_hours':cost['cumulative_unaggregated_prior_and_v10_hours'],'this_revision_hours':cost['this_revision_hours'],'ordinary_hours_remaining':cost['ordinary_hours_remaining'],'global_ledger_modified':False,'import_parent_exactly_once':True},
  'accepted_original_A_B_numerical_native_PPO_source_binding':protocol['qualification'],
  'all_nine_source_switches_default_OFF':True,'forward_delivery':delivery,'working_source_drift_from_frozen_baseline':drift,
  'production_runtime_activated':False,'scientific_training_started':False,'science_credit':0,
  'old_stages_and_original_paused_Goal_unchanged':True,'no_new_Goal_chat_agent_heartbeat':True,
  'integration_rule':'Use this paired source/profile only through the original controller on a new authorized controlled job. Working source/model/native/environment drift requires necessary exact-input acceptance. Never adopt disposable engineering checkpoints as scientific parents.',
  'job_outcomes_and_original_fees':outcomes,'verification_wall_seconds':time.monotonic()-began}
 save_new(ROOT/'FINAL_ACCEPTANCE.json',result)
 return {k:v for k,v in result.items() if k not in ['forward_delivery','job_outcomes_and_original_fees','accepted_original_A_B_numerical_native_PPO_source_binding','working_source_drift_from_frozen_baseline']}
if __name__=='__main__':print(json.dumps(complete()))
