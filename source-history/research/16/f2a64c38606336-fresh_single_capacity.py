"""One read-only single-case capacity snapshot, never a GPU admission ticket."""
import ast,datetime,json,math,os,pathlib,shlex,subprocess,sys,time
import psutil
ROOT=pathlib.Path(__file__).resolve().parents[1];PROJECT=ROOT.parents[4];sys.path.insert(0,str(ROOT))
from lifecycle_scope import read,sha
from accounting import global_availability
def main():
 began=time.monotonic();stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
 try:
  assert not (PROJECT/'research/autonomy/job.lock').exists();assert psutil.virtual_memory().available>=8*2**30
  tree=ast.parse((ROOT/'admission.py').read_bytes());code=ast.literal_eval(next(n.value for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='CODE' for t in n.targets)))
  basis=read(ROOT/'reports/reused/V9_PLANNING_CENSUS.json')['complete_B4_growth_upper_bound_bytes'];growth=math.ceil((basis-2**30)/4)+2**30
  census=pathlib.Path('\\\\?\\'+str(PROJECT.resolve())) if os.name=='nt' else PROJECT;logical=0
  for current,dirs,names in os.walk(census,followlinks=False):
   for n in dirs+names:
    p=pathlib.Path(current)/n
    try:
     if p.is_symlink() or p.is_file():logical+=p.lstat().st_size
    except FileNotFoundError:pass
  free=psutil.disk_usage(str(PROJECT)).free;assert logical+growth<=240*2**30 and free-growth>=20*2**30
  v4=ROOT.parent/'v4_20261107';env=read(v4/'PERFORMANCE_PROTOCOL.json')['environment'];expected=next(x for x in env['GPU_driver_rows'] if x.startswith('4,'))
  command=['ssh','-T','-i',r'C:/Users/project_user\.ssh\project_key','-p','22022','-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=5','project_user@192.0.2.1','/usr/bin/python3','-B','-c',shlex.quote(code)]
  result=subprocess.run(command,input=json.dumps({'forecast_bytes':growth,'expected_GPU4_row':expected})+'\n',capture_output=True,text=True,timeout=190)
  (ROOT/'reports'/('readonly-capacity-'+stamp+'.stdout')).write_text(result.stdout,encoding='utf-8');(ROOT/'reports'/('readonly-capacity-'+stamp+'.stderr')).write_text(result.stderr,encoding='utf-8')
  if result.returncode:raise RuntimeError('Read-only current single capacity failed: '+result.stderr[-1500:])
  server=json.loads(result.stdout);assert server['root_devices']==[2113,2048]
  budget=global_availability();assert budget['CPU']>=2 and budget['GPU']>=10200/3600
  row={'status':'READ_ONLY_SINGLE_CAPACITY_FITS_NOT_A_GPU_TICKET','at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'observed_unix':time.time(),'forecast_single_new_retained_plus_closure_bytes':growth,'local':{'logical_bytes':logical,'free_bytes':free,'RAM_available_bytes':psutil.virtual_memory().available,'projected_GiB':(logical+growth)/2**30},'server':server,'server_projected_GiB':(server['total_logical_bytes']+growth)/2**30,'also_fits_original_server240GiB':server['total_logical_bytes']+growth<=240*2**30,'ordinary_CPU77_hours_remaining':budget['CPU'],'ordinary_GPU_hours_remaining':budget['GPU'],'fresh300_idle_samples_still_required_after_primary_authority':True,'no_GPU_job_registered':True,'scope_authority_file_exists':(ROOT/'SINGLE_LIFECYCLE_AUTHORITY.json').exists(),'science_credit':0}
  with (ROOT/'reports'/('SINGLE_CAPACITY_REVIEW-'+stamp+'.json')).open('x',encoding='utf-8') as f:json.dump(row,f,indent=2)
  (ROOT/'reports/FRESH_SINGLE_CAPACITY_REVIEW.json').write_text(json.dumps(row,indent=2),encoding='utf-8')
  print(json.dumps(row))
 finally:
  with (ROOT/'reports'/('preparation-capacity-review-'+stamp+'.json')).open('x',encoding='utf-8') as f:json.dump({'aggregation_id':'framework-v13-capacity-review-'+stamp,'kind':'CPU','charged_seconds':time.monotonic()-began,'science_credit':0},f,indent=2)
if __name__=='__main__':main()
