"""One finite foreground B4/correctness/originals/fees/conditional-package executor."""
import datetime,json,subprocess,sys,time
from performance import ROOT,PROJECT,read,save_new,sha,check_sources,registrations
from accounting import availability

def main():
 if registrations() or (PROJECT/'research/autonomy/job.lock').exists():raise ValueError('No restart or concurrent controlled job')
 protocol=read(ROOT/'PERFORMANCE_PROTOCOL.json');check_sources(protocol)
 started=time.monotonic();cpu=time.process_time();maximum=24*3600;stage=0
 journal=ROOT/'reports/VERIFIED_FRAMEWORK_PROGRESS.json'
 if journal.exists():raise ValueError('Never overwrite an old finite executor')
 def publish(phase,**fields):
  nonlocal stage
  row={'phase':phase,'at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'elapsed_seconds':time.monotonic()-started,'finite_safety_window_seconds':maximum,'scientific_credit':0,**fields}
  save_new(ROOT/'reports'/f'completion-stage-{stage:03d}.json',row);stage+=1;journal.write_text(json.dumps(row,indent=2),encoding='utf-8');print(json.dumps(row),flush=True)
 def run(name,script,args=(),seconds=1800,bill=False):
  check_sources(protocol)
  if time.monotonic()-started+seconds>maximum:raise TimeoutError('Finite safety window cannot contain next stage')
  if bill and availability(planning_api_version=4)['CPU']*3600<seconds+60:raise RuntimeError('Ordinary CPU cannot cover next full bounded stage')
  publish(name,script=script,stage_bound_seconds=seconds);began=time.monotonic()
  try:
   with (ROOT/'reports'/f'completion-{name}.stdout').open('x',encoding='utf-8') as out,(ROOT/'reports'/f'completion-{name}.stderr').open('x',encoding='utf-8') as err:
    result=subprocess.run([sys.executable,'-B',str(ROOT/script),*args],stdout=out,stderr=err,timeout=seconds)
  finally:
   if bill:save_new(ROOT/'reports'/f'preparation-completion-{name}.json',{'aggregation_id':'framework-v11-completion-'+name,'kind':'CPU','charged_seconds':time.monotonic()-began,'method':'Actual bounded local/read-only CPU closure stage; controlled remote job receipts counted separately.','science_credit':0})
  if result.returncode:raise RuntimeError('Bounded stage failed; preserve and stop: '+name)
 try:
  publish('AUTHORIZED_NEW_B4_STARTED',protocol_sha256=sha(ROOT/'PERFORMANCE_PROTOCOL.json'),authority_sha256=sha(ROOT/'FORWARD_BENCHMARK_AUTHORITY.json'))
  run('FIXED_NEW_B4','run_B_four.py',seconds=16*3600+30)
  if not read(ROOT/'reports/FROZEN_BATCH_TERMINAL.json')['complete']:raise ValueError('All four genuine complete cases required')
  run('PERFORMANCE_AND_ALL_FINAL_STATES','performance.py',['report'],bill=True)
  performance=read(ROOT/'reports/FINAL_PERFORMANCE.json');publish('ALL_EVIDENCE_MEASURED_RESULT',status=performance['status'],B_reduction=performance['B_reduction'],A_regression=performance['A_regression'],gates=performance['gates'])
  run('FULL_NEW_SOURCE_ORIGINALS','run_source_archival_queue.py',['--label','1'],seconds=4*3600+30)
  status=read(ROOT/'reports/VERIFIED_FRAMEWORK_PROGRESS-source-archive-1.json')
  if status['phase']!='CURRENT_ORIGINAL_SOURCE_ARCHIVAL_QUEUE_COMPLETE' or status['remaining']!=0:raise RuntimeError('Archive queue did not complete; no blind repeat')
  run('ARCHIVAL_METADATA_CENSUS','seal_archive_metadata.py',bill=True)
  run('INDEPENDENT_ORIGINAL_RECONSTRUCTION','finalize_archives.py',bill=True)
  run('SHARED_TRACE_RECONSTRUCTION','shared_trace_check.py',bill=True)
  if performance['status']=='PERFORMANCE_PASS' and performance['passed'] and read(ROOT/'reports/SHARED_TRACE_RECONSTRUCTION.json')['passed']:run('FORWARD_PACKAGE','release_tools.py',['--build'],bill=True)
  save_new(ROOT/'reports/preparation-foreground-executor-CPU.json',{'aggregation_id':'framework-v11-foreground-executor-CPU','kind':'CPU','charged_seconds':time.process_time()-cpu,'method':'Actual foreground executor CPU time; child stages and blocked waits not counted twice.','science_credit':0})
  if availability(planning_api_version=4)['CPU']*3600<60:raise RuntimeError('Final ordinary CPU verification reserve unavailable')
  save_new(ROOT/'reports/preparation-final-audit-allowance.json',{'aggregation_id':'framework-v11-final-audit-allowance','kind':'CPU','charged_seconds':60,'method':'Conservative60seconds for fee seal, final source/evidence audit and terminal journal; actual elapsed below, no duplicate charge.','science_credit':0})
  audit=time.monotonic();run('SEAL_ALL_FEES','accounting.py',['--seal'],seconds=10)
  run('FINAL_ACCEPTANCE','final_report.py',seconds=max(1,60-(time.monotonic()-audit)))
  final=read(ROOT/'FINAL_ACCEPTANCE.json');publish('FINITE_COMPLETION_TERMINAL',status=final['status'],production_runtime_activated=False,scientific_training_started=False,final_audit_actual_seconds=time.monotonic()-audit)
 except BaseException as error:
  # The source/job/fee records and exact lock are intentionally retained. A
  # failure is never silently converted into a replacement measurement.
  if not (ROOT/'reports/preparation-foreground-executor-CPU.json').exists():save_new(ROOT/'reports/preparation-foreground-executor-CPU.json',{'aggregation_id':'framework-v11-foreground-executor-CPU','kind':'CPU','charged_seconds':time.process_time()-cpu,'method':'Actual foreground parent CPU through failed stage; all failed child receipts retained.','science_credit':0})
  publish('STOPPED_PRESERVE_ALL_RESULTS_FEES_AND_ORIGINALS',error_type=type(error).__name__,error=str(error));raise
if __name__=='__main__':main()
