"""One foreground full B lifecycle, all originals and fees; never B4/retry."""
import datetime,json,pathlib,subprocess,sys,time
ROOT=pathlib.Path(__file__).resolve().parents[1];PROJECT=ROOT.parents[4];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(PROJECT))
from lifecycle_scope import read,sha,sources,authority,validate_single_result,latch
from single_accounting import availability,snapshot
def save(name,value):
 with (ROOT/name).open('x',encoding='utf-8') as f:json.dump(value,f,indent=2,ensure_ascii=False)
def main():
 authority(ROOT)
 if (ROOT/'reports/SINGLE_EXECUTION_START.json').exists() or (ROOT/'reports/SINGLE_REGISTRATION.json').exists() or (ROOT/'reports/STOP_LOSS.json').exists() or (PROJECT/'research/autonomy/job.lock').exists():raise RuntimeError('No execution restart, extra GPU attempt, or concurrent work')
 started=time.monotonic();parentCPU=time.process_time();stage=0
 def publish(phase,**fields):
  nonlocal stage
  row={'phase':phase,'at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'elapsed_seconds':time.monotonic()-started,'science_credit':0,**fields};save('reports/single-stage-'+str(stage).zfill(3)+'.json',row);stage+=1
  (ROOT/'reports/SINGLE_LIFECYCLE_PROGRESS.json').write_text(json.dumps(row,indent=2),encoding='utf-8');print(json.dumps(row),flush=True)
 save('reports/SINGLE_EXECUTION_START.json',{'at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'one_GPU_job':True,'attempts_max':1,'whole_GPU_max_seconds':10200,'phase_CPU_max_seconds':7200,'no_B4':True,'authority_sha256':sha(ROOT/'SINGLE_LIFECYCLE_AUTHORITY.json'),'science_credit':0})
 proof=read(ROOT/'reports/FULL_PATH_CPU_ACCEPTANCE.json')
 if proof['status']!='PASS' or not all(proof['gates'].values()):raise RuntimeError('Full path CPU contract not accepted')
 for name,digest in proof['source_hashes'].items():
  if sha(ROOT/name)!=digest:raise RuntimeError('CPU-accepted source changed: '+name)
 old=ROOT.parent/'v12_20261108_reviewed_B4_after_exit_repair'
 for arm in ['baseline','candidate']:
  for p in (old/arm).rglob('*'):
   if p.is_file() and '__pycache__' not in p.parts and p.read_bytes()!=(ROOT/arm/p.relative_to(old/arm)).read_bytes():raise ValueError('Frozen implementation/input tree changed')
 if availability(planning_api_version=4)['CPU']*3600<4200 or availability(planning_api_version=4)['GPU']*3600<10200:raise RuntimeError('Cannot preserve original budgets and closure reserve')
 publish('ONE_FULL_LIFECYCLE_READINESS_NO_GPU_YET')
 from shared_preflight import inspect
 inspect()
 cap=read(ROOT/'reports/FRESH_SINGLE_CAPACITY_REVIEW.json')
 if time.time()-cap['observed_unix']>900:
  from fresh_single_capacity import main as refresh_capacity
  refresh_capacity();cap=read(ROOT/'reports/FRESH_SINGLE_CAPACITY_REVIEW.json')
 import psutil
 if psutil.virtual_memory().available<11*2**30:raise MemoryError('11GiB local GPU admission not met')
 if availability(planning_api_version=4)['CPU']*3600<3600:raise RuntimeError('Keep at least1h CPU closure before GPU')
 # The actual client and server each repeat authoritative admission inside
 # the case's fixed whole10200s counter, including its6GiB capacity reserve.
 v4=ROOT.parent/'v4_20261107';original=read(v4/'reports/job-framework-v4-20261107T035132Z-7c9182e2fc/stdout.json')
 protocol={'schema':1,'status':'FROZEN_BEFORE_SINGLE_FULL_LIFECYCLE','frozen_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'scope_sha256':sha(ROOT/'LIFECYCLE_SCOPE.json'),'authority_sha256':sha(ROOT/'SINGLE_LIFECYCLE_AUTHORITY.json'),'source_files':sources(ROOT),'environment':original['summary']['environment'],'input_sources_sha256':sha(ROOT/'INPUT_SOURCES.json'),'full_worker_sha256':sha(ROOT/'full_worker.py'),'full_artifact_contract_sha256':sha(ROOT/'reports/FULL_ARTIFACT_CONTRACT.json'),'CPU_acceptance_sha256':sha(ROOT/'reports/FULL_PATH_CPU_ACCEPTANCE.json'),'complete_case_GPU_max_seconds':10200,'runtime_seconds':9960,'startup_terminal_reserve_seconds':240,'CPU_phase_max_seconds':7200,'CPU_closure_reserved_seconds':3600,'new_GPU_cases':1,'attempts_max':1,'arm':'B','variant':'candidate','performance_sample':False,'science_credit':0,'no_automatic_B4_after_pass':True,'period_disclosure':'Old full same-input GPU qualification and CPU delta evidence are reused; this new real case is on fixed idle GPU4. It is a lifecycle acceptance, not a performance comparison or scientific training.'}
 encoded=json.dumps(protocol,indent=2,ensure_ascii=False).encode()
 if sum(x['bytes'] for x in protocol['source_files'].values())+len(encoded)>8*2**20 or len(protocol['source_files'])+1>650:raise RuntimeError('Exact complete packet cannot fit original bounds')
 save('SINGLE_LIFECYCLE_PROTOCOL.json',protocol)
 publish('ONE_REAL_COMPLETE_B_LIFECYCLE_STARTED',protocol_sha256=sha(ROOT/'SINGLE_LIFECYCLE_PROTOCOL.json'),whole_GPU_max_seconds=10200,full_worker_byte_exact=True)
 with (ROOT/'reports/full-lifecycle-launch.stdout').open('x',encoding='utf-8') as out,(ROOT/'reports/full-lifecycle-launch.stderr').open('x',encoding='utf-8') as err:
  result=subprocess.run([sys.executable,'-B',str(ROOT/'run_job.py'),'checkpoint_watchdog.py','B','candidate','--kind','GPU','--seconds','9960','--reserve-gib','6','--cores','4','--interactive-archive','--lifecycle-single'],stdout=out,stderr=err,timeout=10260)
 GPU_pass=result.returncode==0;case=read(ROOT/'reports/SINGLE_REGISTRATION.json')['run_case'];folder=ROOT/'reports'/('job-'+case)
 if not GPU_pass:latch(ROOT,case,'Full lifecycle attempt failed; preserve and seal, no further GPU')
 if (PROJECT/'research/autonomy/job.lock').exists():raise RuntimeError('Terminal unproven; keep lock, no dependent archive task or restart')
 from performance_legacy import read_job_report
 raw=read_job_report(folder)
 if GPU_pass:validate_single_result(raw)
 publish('GPU_TERMINAL_CPU_SEAL_ONLY',case=case,GPU_pass=GPU_pass,original_returncode=raw['returncode'],original_ExecMainStatus=raw['terminal']['ExecMainStatus'])
 def CPUstage(label,script,args=(),wall=1800,bill=True):
  if availability(planning_api_version=4)['CPU']*3600<wall+120:raise RuntimeError('Next bounded CPU stage would consume final reserve')
  publish('CPU_CLOSURE_'+label);t=time.monotonic()
  try:
   with (ROOT/'reports'/('lifecycle-close-'+label+'.stdout')).open('x',encoding='utf-8') as out,(ROOT/'reports'/('lifecycle-close-'+label+'.stderr')).open('x',encoding='utf-8') as err:
    child=subprocess.run([sys.executable,'-B',str(ROOT/script),*args],stdout=out,stderr=err,timeout=wall)
  finally:
   if bill:save('reports/preparation-lifecycle-close-'+label+'.json',{'aggregation_id':'framework-v13-lifecycle-close-'+label,'kind':'CPU','charged_seconds':time.monotonic()-t,'science_credit':0})
  if child.returncode:raise RuntimeError('CPU closure stage failed; keep originals: '+label)
 CPUstage('SOURCE_ORIGINALS','run_source_archival_queue.py',['--label','1'],2100,False)
 CPUstage('METADATA','seal_archive_metadata.py')
 CPUstage('INDEPENDENT_ORIGINALS','finalize_archives.py')
 if GPU_pass:
  # This reconstructs every retained XML frame and process birth. Four-case
  # statistics are deliberately never invoked on this single-case evidence.
  t=time.monotonic()
  try:
   from shared_trace_check import verify_one
   from shared_gpu_policy import GPU,LIMITS
   verified=read(ROOT/'reports/VERIFIED_LOCAL_ORIGINAL_HASHES.json');trace=verify_one(raw['shared_GPU_load'],verified)
   if trace['GPU']!=GPU or trace['limits']!=LIMITS or not trace['complete'] or trace['coverage']<.99 or trace['maximum_gap_seconds']>5 or trace['violations']:raise RuntimeError('Independent single trace failed')
   save('reports/SINGLE_TRACE_RECONSTRUCTION.json',{'status':'PASS','case':case,'complete_XML_and_process_births_reparsed':True,'coverage':trace['coverage'],'maximum_gap_seconds':trace['maximum_gap_seconds'],'raw_trace_sha256':trace['raw_trace_sha256'],'raw_sensor_trace_sha256':trace['raw_sensor_trace_sha256'],'science_credit':0})
  finally:save('reports/preparation-single-trace-reconstruction.json',{'aggregation_id':'framework-v13-single-trace-reconstruction','kind':'CPU','charged_seconds':time.monotonic()-t,'science_credit':0})
 archive=read(ROOT/'reports/FINAL_ARCHIVE.json')
 if not archive['complete'] or not archive['server_case_census_exactly_covered']:raise RuntimeError('Independent complete original census missing')
 save('reports/preparation-single-parent-CPU.json',{'aggregation_id':'framework-v13-single-parent-CPU','kind':'CPU','charged_seconds':time.process_time()-parentCPU,'method':'Actual foreground parent CPU; blocked children and their separately booked wall time excluded','science_credit':0})
 save('reports/preparation-final-single-audit-allowance.json',{'aggregation_id':'framework-v13-final-single-audit-allowance','kind':'CPU','charged_seconds':120,'method':'Conservative final artifact/source/fee/continuation audit; no duplicate child time','science_credit':0})
 cost=snapshot(True)
 report={'status':'B_FULL_LIFECYCLE_PASS_PERFORMANCE_UNMEASURED' if GPU_pass else 'STOP_LOSS_FULL_LIFECYCLE_NOT_ACCEPTED','completed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'case':case,'protocol_sha256':sha(ROOT/'SINGLE_LIFECYCLE_PROTOCOL.json'),'normal_full_GPU_lifecycle_pass':GPU_pass,'full_artifact_contract_sha256':sha(ROOT/'reports/FULL_ARTIFACT_CONTRACT.json'),'archive_sha256':sha(ROOT/'reports/FINAL_ARCHIVE.json'),'cost_ledger_sha256':sha(ROOT/'reports/FINAL_COST_LEDGER.json'),'actual_GPU_seconds':read(folder/'receipt.json')['charged_seconds'],'this_revision_hours':cost['this_revision_hours'],'cumulative_pending_hours':cost['cumulative_unaggregated_prior_and_v13_hours'],'ordinary_hours_remaining':cost['ordinary_hours_remaining'],'CPU77_no_closed78_increment_reused':True,'old_A_four_and_all_old_results_fees_retained':True,'all_originals_retained_both_sides':True,'no_active_job':True,'performance_15pct_measured':False,'formal_enablement':False,'scientific_training_started':False,'engineering_state_adopted_as_scientific_parent':False,'automatic_GPU_retry':False,'automatic_B4_after_pass':False,'original_Goal_unchanged_paused':True,'science_credit':0}
 save('FINAL_ACCEPTANCE.json',report)
 (ROOT/'reports/CURRENT_EXECUTION_CONTINUATION.json').write_text(json.dumps(report,indent=2),encoding='utf-8');(ROOT.parents[1]/'LATEST_FRAMEWORK_CONTINUATION.json').write_text(json.dumps({**report,'revision':str(ROOT),'live_continuation':str(ROOT/'reports/CURRENT_EXECUTION_CONTINUATION.json')},indent=2),encoding='utf-8')
 publish('SINGLE_FULL_LIFECYCLE_SEALED_NO_AUTOMATIC_B4',status=report['status'],actual_GPU_seconds=report['actual_GPU_seconds'],this_revision_hours=report['this_revision_hours'])
if __name__=='__main__':main()
