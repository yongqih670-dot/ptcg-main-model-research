"""Exactly four serial cases. Report-only resume never repeats a GPU."""
import argparse,datetime,json,pathlib,subprocess,sys,time
# The production entry, not the test harness, owns the dependency bootstrap.
import os
_ENTRY_ROOT=pathlib.Path(__file__).resolve().parent
_ENTRY_PROJECT=_ENTRY_ROOT.parents[4]
if __name__=='__main__':
 os.environ['CUDA_VISIBLE_DEVICES']=''
 if len(sys.argv)<2 or sys.argv[1] not in ['--cpu-control-check','--cpu-control-serve']:
  raise SystemExit('CPU_ONLY_CAPABILITY: this delivery cannot launch GPU, SSH, science or B cases')
sys.path.insert(0,str(_ENTRY_PROJECT))
from round_scope import ROOT,PROJECT,read,sha,save,authority,protocol_check,latch
from accounting import available,snapshot
from case_evidence import validate_gpu,complete_required
class DomainGateError(RuntimeError):pass

def CPU_call(label,call,maximum=1800):
 need=maximum if maximum<=30 else 120
 if available()['CPU']<need:raise RuntimeError('CPU support plus closure reserve unavailable')
 start=time.monotonic();primary=None
 try:return call()
 except BaseException as error:primary=error;raise
 finally:
  elapsed=time.monotonic()-start
  try:
   save(ROOT/'reports'/('preparation-'+label+'.json'),{'aggregation_id':'framework-v23-'+label,'kind':'CPU','charged_seconds':elapsed,'maximum_seconds':maximum,'science_credit':0})
   if elapsed>maximum:raise TimeoutError('Bounded CPU support stage exceeded: '+label)
  except BaseException as cleanup:
   try:save(ROOT/'reports'/('CPU_SUPPORT_CLEANUP-'+label+'.json'),{'primary_error':None if primary is None else {'type':type(primary).__name__,'error':str(primary)},'cleanup_type':type(cleanup).__name__,'cleanup_error':str(cleanup),'actual_elapsed_CPU_seconds':elapsed})
   except BaseException:pass
   if primary is None:raise

def CPU_performance_stage(action,final_tool=None):
 bound=min(1800,max(0,int(available()['CPU']-120)))
 if bound<10:raise RuntimeError('CPU support hard deadline and final allowance unavailable')
 number=len(list((ROOT/'reports').glob('CPU-'+action+'-*-native-result.json')));label=action+'-'+str(number)
 if number>=2:raise RuntimeError('At most initial and one independent report reconstruction, no infinite report loop')
 output=ROOT/'reports'/('FINAL_PERFORMANCE-'+str(number)+'.json');before=time.monotonic();primary=None
 try:
  if action=='report':
   final_tool=final_tool.resolve()
   if not final_tool.is_relative_to((ROOT/'reports/report-tools').resolve()) or final_tool.is_symlink():raise ValueError('Independent final report tool path')
   command=[sys.executable,'-B',str(final_tool),str(output)]
  else:command=[sys.executable,'-B',str(ROOT/'performance.py'),action]
  result=subprocess.run(command,capture_output=True,text=True,timeout=bound)
  save(ROOT/'reports'/('CPU-'+label+'-native-result.json'),{'returncode':result.returncode,'stdout':result.stdout,'stderr':result.stderr,'hard_seconds':bound,'output':str(output),'tool_sha256':sha(final_tool) if action=='report' else sha(ROOT/'performance.py')})
  if result.returncode:
   failure=output.with_suffix('.failure.json') if action=='report' else ROOT/'reports'/('CPU-'+action+'-failure.json')
   if failure.exists() and read(failure).get('category')=='DOMAIN_OR_INTEGRITY_GATE':raise DomainGateError('Final original/domain gate failed')
   raise RuntimeError('CPU performance stage failed; retain native report: '+action)
 except BaseException as error:primary=error;raise
 finally:
  elapsed=time.monotonic()-before
  try:save(ROOT/'reports'/('preparation-'+label+'.json'),{'aggregation_id':'framework-v23-'+label,'kind':'CPU','charged_seconds':elapsed,'science_credit':0})
  except BaseException as cleanup:
   try:save(ROOT/'reports'/('CPU_SUPPORT_CLEANUP-'+label+'.json'),{'primary_error':None if primary is None else {'type':type(primary).__name__,'error':str(primary)},'cleanup_error':str(cleanup),'actual_elapsed_CPU_seconds':elapsed})
   except BaseException:pass
   if primary is None:raise
 if action=='report':
  proof=read(output);proof['_immutable_report_path']=str(output);return proof
 return read(ROOT/'PERFORMANCE_PROTOCOL.json')

def run_report(index,tool):
 case_dir=ROOT/'reports'/('case-'+str(index));folder=ROOT/'reports/report-tools';tool=tool.resolve()
 if not tool.is_relative_to(folder.resolve()) or tool.is_symlink():raise ValueError('Only separately versioned local report tools, never measurement code')
 if len(list(case_dir.glob('report-attempt-*.json')))>=2:raise RuntimeError('Only one independent report reconstruction; no report loop')
 output=case_dir/('witness-'+str(len(list(case_dir.glob('witness-*.json')))).zfill(3)+'.json');start=time.monotonic()
 result=subprocess.run([sys.executable,'-B',str(tool),str(index),str(output)],capture_output=True,text=True,timeout=min(1800,max(1,available()['CPU']-120)))
 save(case_dir/('report-attempt-'+str(len(list(case_dir.glob('report-attempt-*.json')))).zfill(3)+'.json'),{'tool_sha256':sha(tool),'tool':str(tool),'returncode':result.returncode,'stdout':result.stdout,'stderr':result.stderr,'wall_seconds':time.monotonic()-start,'original_timer_sha256':sha(case_dir/'CASE_REQUIRED_COMPLETE.json'),'measurement_sources_changed':False})
 if result.returncode:
  failure=output.with_suffix('.failure.json')
  if failure.exists() and read(failure).get('category')=='DOMAIN_OR_INTEGRITY_GATE':raise DomainGateError('Independent original gate failed: '+str(read(failure)))
  raise RuntimeError('Independent report-only audit failed; hold later GPU, never rerun case')
 proof=read(output);marker=read(case_dir/'CASE_REQUIRED_COMPLETE.json')
 if proof['status']!='PASS' or proof['case']!=marker['case'] or proof['required_completion_sha256']!=sha(case_dir/'CASE_REQUIRED_COMPLETE.json') or proof['primary_end_to_end_seconds']!=marker['primary_end_to_end_seconds']:raise ValueError('Reconstructed report does not bind immutable completion/timing')
 protocol_check();save(case_dir/'CASE_ACCEPTED.json',proof)
 hold=ROOT/'reports/HOLD.json'
 if hold.exists() and read(hold)['status']=='ACTIVE':
  old=read(hold)
  if old['case']!=marker['case']:raise ValueError('Unrelated active hold')
  save(case_dir/'REPORT_ONLY_HOLD_RESOLUTION.json',{'old_hold':old,'validated_witness':str(output),'witness_sha256':sha(output),'original_timing_unchanged':True,'no_GPU_repeated':True})
  hold.write_text(json.dumps({**old,'status':'RESOLVED_BY_INDEPENDENT_COMPLETE_ORIGINAL_AUDIT','resolution_sha256':sha(case_dir/'REPORT_ONLY_HOLD_RESOLUTION.json')},indent=2),encoding='utf-8')
 return proof

def resume_report_entrance(last):
 case_dir=ROOT/'reports'/('case-'+str(last));marker=read(case_dir/'CASE_REQUIRED_COMPLETE.json');reg=read(ROOT/'reports'/('benchmark-registration-'+str(last).zfill(2)+'.json'))
 if marker['case']!=reg['run_case'] or marker['protocol_sha256']!=sha(ROOT/'PERFORMANCE_PROTOCOL.json') or marker['status']!='REQUIRED_COMPLETION_DURABLE':raise ValueError('Exact immutable completed same-case timer required')
 protocol_check();return case_dir

def resolve_already_accepted_hold(index):
 directory=ROOT/'reports'/('case-'+str(index));proof=read(directory/'CASE_ACCEPTED.json');marker=read(directory/'CASE_REQUIRED_COMPLETE.json');protocol_check()
 if proof['status']!='PASS' or proof['required_completion_sha256']!=sha(directory/'CASE_REQUIRED_COMPLETE.json') or proof['case']!=marker['case'] or proof['protocol_sha256']!=sha(ROOT/'PERFORMANCE_PROTOCOL.json'):raise ValueError('Already accepted original report does not bind unchanged timer')
 hold=ROOT/'reports/HOLD.json'
 if hold.exists() and read(hold)['status']=='ACTIVE':
  prior=read(hold)
  if prior['case']!=proof['case']:raise ValueError('Different case hold')
  save(directory/'ACCEPTED_REPORT_HOLD_RESOLUTION.json',{'prior_hold':prior,'original_accepted_report_sha256':sha(directory/'CASE_ACCEPTED.json'),'original_timer_unchanged':True,'no_GPU_repeated':True});hold.write_text(json.dumps({**prior,'status':'RESOLVED_FROM_EXISTING_ACCEPTED_ORIGINAL_REPORT'},indent=2),encoding='utf-8')

def admission_resume_entrance():
 if not (ROOT/'reports/EXECUTION_START.json').exists() or (ROOT/'PERFORMANCE_PROTOCOL.json').exists() or list((ROOT/'reports').glob('benchmark-registration-*.json')):raise ValueError('Admission-only resume is only the same wholly unregistered round')
 if (ROOT/'reports/STOP_LOSS.json').exists():raise RuntimeError('No stopped-round restart')

def main():
 raise PermissionError('CPU_ONLY_CAPABILITY: legacy GPU dispatch disabled in this delivery')
 parser=argparse.ArgumentParser();parser.add_argument('--resume-report-only',action='store_true');parser.add_argument('--resume-admission-only',action='store_true');parser.add_argument('--report-tool',type=pathlib.Path,default=ROOT/'reports/report-tools/v1.py');parser.add_argument('--final-report-tool',type=pathlib.Path,default=ROOT/'reports/report-tools/final-v1.py');args=parser.parse_args();authority()
 if args.resume_admission_only and args.resume_report_only:raise ValueError('One exact resume role')
 if not (ROOT/'reports/preparation-controller-admin.json').exists():save(ROOT/'reports/preparation-controller-admin.json',{'aggregation_id':'framework-v23-controller-admin','kind':'CPU','charged_seconds':60,'method':'Conservative once-only controller registration/timer/freeze/administration allowance, no GPU waiting charged CPU','science_credit':0})
 if (ROOT/'reports/STOP_LOSS.json').exists() or (PROJECT/'research/autonomy/job.lock').exists():raise RuntimeError('Permanent round stop or active heavy job')
 if not (ROOT/'PERFORMANCE_PROTOCOL.json').exists():
  if args.resume_report_only:raise ValueError('No original frozen round to resume')
  if args.resume_admission_only:admission_resume_entrance()
  elif (ROOT/'reports/EXECUTION_START.json').exists():raise ValueError('Unregistered resource wait requires explicit same-round admission resume, never a new round')
  else:save(ROOT/'reports/EXECUTION_START.json',{'at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'one_fixed_round':True,'attempts_each':1,'no_automatic_replacement':True,'science_credit':0})
  from capacity_review import run
  cap=read(ROOT/'reports/FRESH_ROUND_CAPACITY.json') if (ROOT/'reports/FRESH_ROUND_CAPACITY.json').exists() else None
  if cap is None or time.time()-cap['observed_unix']>1200:run()
  cap=read(ROOT/'reports/FRESH_ROUND_CAPACITY.json')
  if not cap['server']['GPU4_approved_shared_ready'] or cap['available_RAM_bytes']<11*2**30:raise RuntimeError('D_RESOURCE_NOT_ADMITTED: preserve unregistered round; no long preflight, no GPU or replacement')
  from shared_preflight import inspect
  inspect()
  CPU_performance_stage('freeze')
 p=protocol_check();regs=sorted((ROOT/'reports').glob('benchmark-registration-*.json'))
 if regs and not args.resume_report_only:raise RuntimeError('Partly registered round may resume only an already completed immutable report')
 start_index=0
 if args.resume_report_only:
  if not regs:raise ValueError('No completed case report to reconstruct')
  last=len(regs)-1;case_dir=resume_report_entrance(last)
  if not (case_dir/'CASE_ACCEPTED.json').exists():CPU_call('report-resume-'+str(last)+'-'+str(len(list(case_dir.glob('report-attempt-*.json')))),lambda:run_report(last,args.report_tool))
  else:resolve_already_accepted_hold(last)
  start_index=last+1
 try:
  for index in range(start_index,4):
   # Fixed future costs, no adaptation to observed speed or wins.
   future=p['CPU_remaining_forecast_by_case'][index]
   if available()['GPU']<(4-index)*10200 or available()['CPU']<future:raise RuntimeError('Fixed remaining plan and closure cannot fit; no GPU admission')
   case_dir=ROOT/'reports'/('case-'+str(index));case_dir.mkdir(exist_ok=True);start_ns=time.monotonic_ns();save(case_dir/'CASE_TIMING_START.json',{'index':index,'monotonic_ns':start_ns,'at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'protocol_sha256':sha(ROOT/'PERFORMANCE_PROTOCOL.json')})
   before=time.monotonic()
   def delivered_or_prepared_request():
    reg_path=ROOT/'reports'/('benchmark-registration-'+str(index).zfill(2)+'.json')
    return reg_path.exists() and (ROOT/'reports'/('job-'+read(reg_path)['run_case'])/'REQUEST.json').exists()
   try:
    from gpu_supervisor import launch
    result=launch([sys.executable,'-B',str(ROOT/'run_job.py'),'checkpoint_watchdog.py','B',p['order'][index]['variant'],'--kind','GPU','--seconds','9960','--reserve-gib','6','--cores','4','--interactive-archive','--b4-case',str(index)],case_dir,delivered_or_prepared_request)
   except subprocess.TimeoutExpired as first:
    save(case_dir/'GPU_WRAPPER_FIRST_TIMEOUT.json',{'type':type(first).__name__,'error':str(first),'partial_stdout':str(first.stdout or '')[-8192:],'partial_stderr':str(first.stderr or '')[-8192:]})
    try:
     from timeout_support import reconcile
     reconcile(index,first)
    except BaseException as cleanup:save(case_dir/'GPU_WRAPPER_TIMEOUT_CLEANUP.json',{'original_first_error_retained':True,'cleanup_type':type(cleanup).__name__,'cleanup_error':str(cleanup),'retain_lock_if_terminal_unproven':True})
    raise first
   save(case_dir/'GPU_WRAPPER_RESULT.json',{'returncode':result.returncode,'stdout':result.stdout,'stderr':result.stderr,'wall_seconds':time.monotonic()-before})
   reg=read(ROOT/'reports'/('benchmark-registration-'+str(index).zfill(2)+'.json'));folder=ROOT/'reports'/('job-'+reg['run_case']);fee=read(folder/'receipt.json')
   delta=max(0,time.monotonic()-before-fee['charged_seconds']);save(ROOT/'reports'/('preparation-GPU-wrapper-external-'+str(index)+'.json'),{'aggregation_id':'framework-v23-GPU-wrapper-external-'+str(index),'kind':'CPU','charged_seconds':delta,'method':'Measured local wrapper time outside separately booked GPU receipt, no duplicate GPU time','science_credit':0})
   if result.returncode:
    latch(ROOT,reg['run_case'],'GPU wrapper returned nonzero; retained original first error')
    # Only actual successful native computation may enter the predeclared
    # required CPU completion of this SAME case. No GPU/ticket retry.
    validate_gpu(folder,p['order'][index]['variant'],p)
   raw,_=validate_gpu(folder,p['order'][index]['variant'],p)
   from b4_archive import CaseArchive
   CaseArchive(index,folder,raw).run();complete_required(index,reg['run_case'],folder,p,start_ns)
   try:CPU_call('case-witness-'+str(index),lambda:run_report(index,args.report_tool))
   except BaseException as error:
    latch(ROOT,reg['run_case'],'Report audit error after complete mandatory originals/timer: '+str(error));raise
   print(json.dumps({'phase':'CASE_FULLY_ACCEPTED','index':index,'case':reg['run_case'],'primary_E2E_seconds':read(case_dir/'CASE_REQUIRED_COMPLETE.json')['primary_end_to_end_seconds']}),flush=True)
  result=CPU_performance_stage('report',args.final_report_tool)
  hold=ROOT/'reports/HOLD.json'
  if hold.exists() and read(hold)['status']=='ACTIVE':
   original=read(hold);save(ROOT/'reports/FINAL_REPORT_HOLD_RESOLUTION.json',{'original_hold':original,'reconstructed_report':result['_immutable_report_path'],'report_sha256':sha(result['_immutable_report_path']),'all_four_case_timings_unchanged':True,'no_GPU_repeated':True});hold.write_text(json.dumps({**original,'status':'RESOLVED_AFTER_FINAL_REPORT_AUDIT'},indent=2),encoding='utf-8')
  # Prepay the final local audit; all costs remain inside the round CPU cap.
  save(ROOT/'reports/preparation-final-audit.json',{'aggregation_id':'framework-v23-final-audit','kind':'CPU','charged_seconds':120,'method':'Conservative final seal/source/fee/continuation audit','science_credit':0})
  cost=snapshot(True);save(ROOT/'FINAL_ACCEPTANCE.json',{'status':result['status'],'protocol_sha256':sha(ROOT/'PERFORMANCE_PROTOCOL.json'),'performance_report':result['_immutable_report_path'],'performance_sha256':sha(result['_immutable_report_path']),'cost_sha256':sha(ROOT/'reports/FINAL_COST_LEDGER.json'),'no_active_job':True,'formal_enablement':False,'scientific_training_started':False,'old_results_and_fees_retained':True,'no_automatic_replacement_round':True,'science_credit':0});print(json.dumps({'phase':'B4_CLOSED','status':result['status'],'cost':cost['this_revision_seconds']}),flush=True)
 except BaseException as error:
  # A genuine required-completion marker is the sole entrance to a
  # report-only hold; domain/gate failures never become display errors.
  active=next((d for d in reversed(sorted((ROOT/'reports').glob('case-*'))) if (d/'GPU_WRAPPER_RESULT.json').exists()),None)
  completed=active is not None and (active/'CASE_REQUIRED_COMPLETE.json').exists()
  try:protocol_check()
  except BaseException:completed=False
  if isinstance(error,(DomainGateError,TimeoutError,subprocess.TimeoutExpired)):completed=False
  from failure_policy import classify
  evidence={'native0':completed,'full_numeric_restore_checkpoint_monitor_pass':completed,'complete_originals_and_ACKs':completed,'frozen_timer_complete':completed,'measurement_sources_unchanged':completed,'exception_outside_frozen_timer':completed,'report_only':completed}
  category=classify(evidence)
  if completed:
   marker=read(active/'CASE_REQUIRED_COMPLETE.json');latch(ROOT,marker['case'],'Outside-primary report exception: '+str(error))
  if not completed and not (ROOT/'reports/STOP_LOSS.json').exists():save(ROOT/'reports/STOP_LOSS.json',{'status':'INVALID_STOP_LATER_GPU','type':type(error).__name__,'first_error':str(error),'no_GPU_retry_or_replacement_round':True,'science_credit':0})
  save(ROOT/'reports'/('executor-error-'+str(len(list((ROOT/'reports').glob('executor-error-*.json')))).zfill(3)+'.json'),{'type':type(error).__name__,'first_error':str(error),'classification':category,'report_only_reconstruction_eligible':completed,'no_automatic_GPU_retry':True});snapshot(False);raise
if __name__=='__main__':
 from cpu_control_entry import dispatch
 dispatch(sys.argv[1:])
