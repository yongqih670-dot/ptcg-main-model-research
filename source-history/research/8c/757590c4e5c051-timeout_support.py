"""One owned terminal reconciliation after outer wrapper timeout, no retry."""
import time
import psutil
from round_scope import ROOT,PROJECT,read,sha,save
def reconcile(index,original_error):
 started=time.monotonic();reg_path=ROOT/'reports'/('benchmark-registration-'+str(index).zfill(2)+'.json')
 if not reg_path.exists():
  case_start=read(ROOT/'reports'/('case-'+str(index))/'CASE_TIMING_START.json');elapsed=(time.monotonic_ns()-case_start['monotonic_ns'])/1e9
  save(ROOT/'reports'/('preparation-predispatch-timeout-'+str(index)+'.json'),{'aggregation_id':'framework-v23-predispatch-timeout-'+str(index),'kind':'CPU','charged_seconds':elapsed,'method':'Failed bounded pre-registration CPU preparation, no GPU packet or ticket existed','science_credit':0})
  return {'server_job_possible':False,'no_GPU_retry':True}
 reg=read(reg_path);folder=ROOT/'reports'/('job-'+reg['run_case']);request=folder/'REQUEST.json';lock=PROJECT/'research/autonomy/job.lock';terminal=False
 try:
  if not request.exists():
   # Launcher persists REQUEST before any SSH process may be created.
   terminal=True;proof={'server_job_possible':False,'terminal_proven':True,'basis':'No original REQUEST, so no packet delivery or server write possible'}
   if not (folder/'receipt.json').exists():
    case_start=read(ROOT/'reports'/('case-'+str(index))/'CASE_TIMING_START.json');elapsed=(time.monotonic_ns()-case_start['monotonic_ns'])/1e9
    save(folder/'receipt.json',{'aggregation_id':reg['run_case'],'kind':'GPU','charged_seconds':elapsed,'terminal_proven':True,'method':'Conservative registered GPU-job wall before delivery through proven local wrapper termination; no GPU work claimed','science_credit':0})
  else:
   packet=read(request)
   from fenced_terminal_support import finish_failed_exchange
   proof=finish_failed_exchange(packet,folder);terminal=proof['terminal_proven'] is True
   # Conservative observed-to-terminal fee; never backdate an unknown exit,
   # clamp a violation, overwrite an old fee or restart a ticket.
   seconds=max(0,time.time()-packet['case_started_unix']);fee=folder/'receipt.json'
   if fee.exists():
    delta=max(0,seconds-read(fee)['charged_seconds'])
    if delta:save(ROOT/'reports'/('supplemental-cost-'+str(index)+'.json'),{'aggregation_id':reg['run_case']+'-outer-terminal-delta','kind':'GPU','charged_seconds':delta,'original_fee_sha256':sha(fee),'method':'Conservative missing original wall through observed owned terminal; no wait exemption','science_credit':0})
   else:save(fee,{'aggregation_id':reg['run_case'],'kind':'GPU','charged_seconds':seconds,'terminal_proven':terminal,'original_local_wrapper_exit_code':'UNKNOWN_KILLED_BY_OUTER_HARD_BOUND','method':'Reconstructed from original REQUEST clock through actual owned terminal proof','science_credit':0})
  save(folder/'OUTER_TIMEOUT_RECONCILIATION.json',{'original_first_exception':str(original_error),'proof':proof,'terminal_proven':terminal,'no_GPU_retry_or_new_attempt':True,'case_remains_failed':True})
  if terminal and lock.exists():
   owner=read(lock)
   if owner['case']!=reg['run_case']:raise ValueError('Unrelated lock must remain untouched')
   try:alive=psutil.Process(owner['pid']).create_time()==owner['created']
   except psutil.NoSuchProcess:alive=False
   if not alive and read(lock)==owner:lock.unlink()
  return proof
 finally:save(ROOT/'reports'/('preparation-outer-timeout-support-'+str(index)+'.json'),{'aggregation_id':'framework-v23-outer-timeout-support-'+str(index),'kind':'CPU','charged_seconds':time.monotonic()-started,'method':'One bounded exact-owned terminal support, original error and GPU fees retained','science_credit':0})
