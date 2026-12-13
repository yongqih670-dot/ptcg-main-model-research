"""One managed foreground real GPU preaccept; never launches the long batch."""
import datetime,json,pathlib,subprocess,sys,time
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from performance import read,save_new,sha,PROJECT
from accounting import availability
def main():
 started=time.process_time()
 from control_binding import verify
 from execution_boundaries import require_control_chain,require_preaccept,latch_failure
 verify(ROOT);require_control_chain(ROOT)
 assert not (PROJECT/'research/autonomy/job.lock').exists()
 assert not (ROOT/'reports/PREACCEPT_REGISTRATION.json').exists()
 before=availability(planning_api_version=4)
 assert before['GPU']>=40800/3600-1e-9 and before['CPU']*3600>=10265.377999999771+400
 print(json.dumps({'phase':'PREACCEPT_READINESS','ordinary_remaining':before,'GPU_preaccept_whole_max':3600,'then_four_whole_max_each':9300,'unchanged_total_GPU_seconds':40800}),flush=True)
 from shared_preflight import inspect as gpu_inspect
 from admission import inspect as capacity_inspect
 gpu_inspect();cap=capacity_inspect(4)
 if not cap['ready_for_new_GPU_case']:raise RuntimeError('Current RAM/GPU4 admission unavailable; no job issued')
 command=[sys.executable,'-B',str(ROOT/'run_job.py'),'checkpoint_watchdog.py','--control-preaccept','--kind','GPU','--seconds','3360','--reserve-gib','6','--cores','4','--interactive-archive']
 print(json.dumps({'phase':'ONE_REAL_GPU_CONTROL_PREACCEPT_STARTED','maximum_whole_seconds':3600,'performance_sample':False}),flush=True)
 with (ROOT/'reports/preaccept-launch.stdout').open('x',encoding='utf-8') as out,(ROOT/'reports/preaccept-launch.stderr').open('x',encoding='utf-8') as err:
  result=subprocess.run(command,stdout=out,stderr=err,timeout=3660)
 if result.returncode:
  latch_failure(ROOT,read(ROOT/'reports/PREACCEPT_REGISTRATION.json')['run_case'] if (ROOT/'reports/PREACCEPT_REGISTRATION.json').exists() else 'pre-registration','Real GPU preaccept failed; no four-case batch or automatic retry')
  raise RuntimeError('STOP: preaccept failed, preserve all originals and charges, consolidate review')
 proof=require_preaccept(ROOT)
 save_new(ROOT/'reports/REAL_GPU_PREACCEPT_ACCEPTANCE.json',{**proof,'at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'is_performance_sample':False,'long_measurements_started':False,'science_credit':0})
 print(json.dumps({'phase':'REAL_GPU_PREACCEPT_FULL_PASS','proof':proof,'long_measurements_started':False}),flush=True)
 save_new(ROOT/'reports/preparation-preaccept-parent-CPU.json',{'aggregation_id':'framework-v12-preaccept-parent-CPU','kind':'CPU','charged_seconds':time.process_time()-started,'method':'Actual parent CPU excluding blocked children and their separately billed job/preflight/admission wall time','science_credit':0})
if __name__=='__main__':main()
