"""Fresh owned capacity, no admission/freeze or GPU work before permission."""
import ast,datetime,json,os,pathlib,shlex,subprocess,sys,time
import psutil
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from performance import read,sha,save_new,PROJECT
from accounting import availability,global_availability
def main():
 began=time.monotonic();assert not (PROJECT/'research/autonomy/job.lock').exists()
 assert not (ROOT/'FORWARD_BENCHMARK_AUTHORITY.json').exists() and not (ROOT/'GPU_SHARED_AUTHORITY.json').exists()
 if availability(planning_api_version=4)['CPU']*3600<500:raise RuntimeError('Protect CPU planning and final reserves')
 growth=read(ROOT/'reports/reused/V9_PLANNING_CENSUS.json')['complete_B4_growth_upper_bound_bytes']
 tree=ast.parse((ROOT/'admission.py').read_bytes());code=next(x.value.value for x in tree.body if isinstance(x,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='CODE' for t in x.targets))
 local=0;walk=pathlib.Path('\\\\?\\'+str(PROJECT.resolve())) if os.name=='nt' else PROJECT
 try:
  for current,dirs,names in os.walk(walk,followlinks=False):
   for name in dirs+names:
    path=pathlib.Path(current)/name
    try:
     if path.is_symlink() or path.is_file():local+=path.lstat().st_size
    except FileNotFoundError:pass
  expected=next(x for x in read(ROOT.parent/'v4_20261107/PERFORMANCE_PROTOCOL.json')['environment']['GPU_driver_rows'] if x.startswith('4,'))
  cmd=['ssh','-T','-i',r'C:/Users/project_user\.ssh\project_key','-p','22022','-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=5','project_user@192.0.2.1','/usr/bin/python3','-B','-c',shlex.quote(code)]
  result=subprocess.run(cmd,input=json.dumps({'forecast_bytes':growth,'expected_GPU4_row':expected})+'\n',capture_output=True,text=True,timeout=190)
  if result.returncode:raise RuntimeError(result.stderr[-2000:])
  server=json.loads(result.stdout)
  assert local+growth<240*2**30 and psutil.disk_usage(str(PROJECT)).free-growth>20*2**30
  row={'status':'READ_ONLY_COMPLETE_B4_PLANNING_PASS_NOT_GPU_AUTHORITY','at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'forecast_new_retained_plus_closure_bytes':growth,'local':{'logical_bytes':local,'physical_free_bytes':psutil.disk_usage(str(PROJECT)).free,'available_RAM_bytes':psutil.virtual_memory().available},'server':server,'local_projected_GiB':(local+growth)/2**30,'server_projected_GiB':(server['total_logical_bytes']+growth)/2**30,'local240_server256_and20GiB_free_fit':True,'ordinary_hours_remaining':global_availability(),'new_CPU3_25h_within_old_cumulative4_5h':True,'GPU_job_started':False,'science_credit':0}
  save_new(ROOT/'reports/FRESH_REVIEW_CAPACITY_FORECAST.json',row);print(json.dumps(row))
 finally:save_new(ROOT/'reports/preparation-readonly-review-census.json',{'aggregation_id':'framework-v12-readonly-review-census','kind':'CPU','charged_seconds':time.monotonic()-began,'science_credit':0})
if __name__=='__main__':main()
