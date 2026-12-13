"""Exactly four serial B measurements; no restart/replacement after a failure."""
import datetime,json,os,subprocess,sys,time
import psutil
from performance import ROOT,ORDER,read,save_new,sha,check_sources,registrations,validate_complete,check_actual_environment

def main():
 protocol=read(ROOT/'PERFORMANCE_PROTOCOL.json');check_sources(protocol)
 if registrations():raise ValueError('Never restart a partially issued B4 protocol')
 began=time.monotonic();cpu_started=time.process_time();excluded_cpu=0.;maximum=16*3600
 save_new(ROOT/'reports/FROZEN_BATCH_START.json',{'at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'maximum_safety_seconds':maximum,'fixed_new_order':ORDER,'new_GPU_execution_max_seconds':40800,'historical_A_explicitly_reused':4,'science_credit':0})
 try:
  for index,item in enumerate(ORDER):
   check_sources(protocol)
   waiting=None
   while True:
    if time.monotonic()-began+(4-index)*10200>maximum:raise TimeoutError('Finite controller boundary wait exhausted; no new ticket issued')
    if psutil.virtual_memory().available>=11*2**30:
     from shared_gpu_policy import require_authorization
     require_authorization(ROOT)
     from gpu5_readiness import inspect as cheap_probe
     before_probe_cpu=time.process_time()
     try:probe_ready=cheap_probe()
     finally:excluded_cpu+=time.process_time()-before_probe_cpu
     if not probe_ready:
      if waiting is None:
       waiting=time.monotonic();save_new(ROOT/'reports'/f'boundary-wait-{index:02d}-start.json',{'at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'local_pid':os.getpid(),'created':psutil.Process().create_time(),'index_not_registered':index,'reason':'Approved GPU4 shared memory/identity boundary','no_GPU_job_active':True,'execution_budget_charged':False})
       print(json.dumps({'phase':'GPU4_IDLE_RESOURCE_WAIT','index':index}),flush=True)
      time.sleep(10);continue
     from shared_preflight import inspect as load_inspect
     before_cpu=time.process_time()
     try:
      fresh=ROOT/'reports/FRESH_SHARED_LOAD.json'
      if index==0 and fresh.exists() and time.time()-read(fresh)['at_unix']<600:
       from shared_gpu_policy import validate_preflight
       validate_preflight(read(fresh))
      else:load_inspect()
      from admission import inspect
      admission=inspect(4-index)
     finally:excluded_cpu+=time.process_time()-before_cpu
     if admission['ready_for_new_GPU_case']:break
     reason='GPU4 approved shared resources or local RAM changed during admission'
    else:reason='Local available RAM below11GiB before registration'
    if waiting is None:
     waiting=time.monotonic();save_new(ROOT/'reports'/f'boundary-wait-{index:02d}-start.json',{'at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'local_pid':os.getpid(),'created':psutil.Process().create_time(),'index_not_registered':index,'reason':reason,'no_GPU_job_active':True,'execution_budget_charged':False})
     print(json.dumps({'phase':'BOUNDARY_RESOURCE_WAIT','new_index_not_issued':index,'reason':reason}),flush=True)
    time.sleep(10)
   if waiting is not None:save_new(ROOT/'reports'/f'boundary-wait-{index:02d}-end.json',{'at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'seconds':time.monotonic()-waiting,'index_not_registered_until_now':index,'no_GPU_job_active_during_wait':True})
   command=[sys.executable,'-B',str(ROOT/'run_job.py'),'checkpoint_watchdog.py','B',item['variant'],'--kind','GPU','--seconds','9960','--reserve-gib','6','--cores','4','--interactive-archive','--benchmark-case',str(index)]
   with (ROOT/'reports'/f'benchmark-launch-{index:02d}.stdout').open('x',encoding='utf-8') as out,(ROOT/'reports'/f'benchmark-launch-{index:02d}.stderr').open('x',encoding='utf-8') as err:
    result=subprocess.run(command,stdout=out,stderr=err,timeout=10260)
   if result.returncode:raise RuntimeError('Registered B case failed; preserve all results and STOP without replacement: '+str(index))
   reg=read(ROOT/'reports'/f'benchmark-registration-{index:02d}.json');raw=read(ROOT/'reports'/('job-'+reg['run_case'])/'stdout.json');summary=validate_complete(raw,'B',item['variant']);check_actual_environment(summary,protocol)
   print(json.dumps({'phase':'NEW_B_CASE_FULL_PASS','index':index,'variant':item['variant'],'case':reg['run_case'],'whole_batch_wall_seconds':time.monotonic()-began}),flush=True)
  save_new(ROOT/'reports/FROZEN_BATCH_TERMINAL.json',{'complete':True,'new_B_cases':4,'historical_A_reused':4,'wall_seconds':time.monotonic()-began,'old_protocol_remains_invalid':True,'science_credit':0})
 finally:
  save_new(ROOT/'reports/preparation-B4-controller-administration.json',{'aggregation_id':'framework-v12-B4-controller-administration','kind':'CPU','charged_seconds':max(0,time.process_time()-cpu_started-excluded_cpu),'method':'Actual parent CPU excluding CPU spent inside already fully billed admission/preflight calls. Child job walls separate; blocked resource waits excluded.','science_credit':0})
if __name__=='__main__':main()
