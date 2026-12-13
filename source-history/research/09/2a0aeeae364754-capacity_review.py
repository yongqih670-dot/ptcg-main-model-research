"""One owned full-round capacity review; no GPU allocation/server writes."""
import ast,datetime,json,math,os,pathlib,shlex,subprocess,time
import psutil
from round_scope import ROOT,PROJECT,read,sha,save
def run():
 from accounting import available
 if available()['CPU']<390:raise RuntimeError('CPU capacity review plus final support cannot fit current ordinary budget')
 if (PROJECT/'research/autonomy/job.lock').exists() or psutil.virtual_memory().available<8*2**30:raise RuntimeError('Heavy job or original RAM reserve')
 start=time.monotonic();stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ');suffix='capacity-'+stamp;original=ROOT.parent/'v13_20261108_full_B_lifecycle';owner={'pid':os.getpid(),'created':psutil.Process().create_time(),'case':'framework-v22-'+suffix,'kind':'CPU_readonly_capacity','science_credit':0};lock=PROJECT/'research/autonomy/job.lock';save(lock,owner)
 try:
  code=ast.literal_eval(next(n.value for n in ast.parse((original/'admission.py').read_text()).body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='CODE' for t in n.targets)))
  old=ROOT.parent/'v4_20261107';largest=read(old/'reports/FINAL_ARCHIVE.json')['original_cases']['framework-v4-20261106T205135Z-615d0cac82']['original_logical_bytes'];growth=math.ceil(1.3*4*largest)+128*2**20+4*128*2**20
  logical=0;census=pathlib.Path('\\\\?\\'+str(PROJECT.resolve())) if os.name=='nt' else PROJECT
  for directory,dirs,names in os.walk(census,followlinks=False):
   for n in dirs+names:
    p=pathlib.Path(directory)/n
    try:
     if p.is_symlink() or p.is_file():logical+=p.lstat().st_size
    except FileNotFoundError:pass
  free=psutil.disk_usage(str(PROJECT)).free
  if logical+growth>240*2**30 or free-growth<20*2**30:raise OSError('Whole remaining B4 cannot fit original local/free limits')
  env=read(original/'reports/job-framework-v13-20261108T100047Z-3c0908958c/stdout.json')['summary']['environment'];expected=next(x for x in env['GPU_driver_rows'] if x.startswith('4,'));packet={'forecast_bytes':growth,'expected_GPU4_row':expected}
  command=['ssh','-T','-i',r'C:/Users/project_user\.ssh\project_key','-p','22022','-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=5','project_user@192.0.2.1','/usr/bin/python3','-B','-c',shlex.quote(code)]
  save(ROOT/'reports'/(suffix+'-source-binding.json'),{'old_accepted_capacity_code_SHA256':__import__('hashlib').sha256(code.encode()).hexdigest(),'original_admission_source_sha256':sha(original/'admission.py'),'packet':packet,'no_GPU_allocation':True})
  result=subprocess.run(command,input=json.dumps(packet)+'\n',capture_output=True,text=True,timeout=190);save(ROOT/'reports'/(suffix+'-raw-result.json'),{'returncode':result.returncode,'stdout':result.stdout,'stderr':result.stderr})
  if result.returncode:raise RuntimeError('Read-only full-round capacity gate failed')
  server=json.loads(result.stdout)
  if server['root_devices']!=[2113,2048]:raise ValueError('Original owned mount devices changed')
  report={'status':'PASS','at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'observed_unix':time.time(),'growth_bytes':growth,'local_logical_bytes':logical,'local_projected_GiB':(logical+growth)/2**30,'local_physical_free_bytes':free,'available_RAM_bytes':psutil.virtual_memory().available,'server':server,'server_projected_GiB':(server['total_logical_bytes']+growth)/2**30,'no_GPU_job_registered':True,'server_files_written':0,'wall_seconds':time.monotonic()-start}
  save(ROOT/'reports'/(suffix+'-PASS.json'),report);(ROOT/'reports/FRESH_ROUND_CAPACITY.json').write_text(json.dumps(report,indent=2),encoding='utf-8');return report
 finally:
  save(ROOT/'reports'/('preparation-'+suffix+'.json'),{'aggregation_id':'framework-v22-'+suffix,'kind':'CPU','charged_seconds':time.monotonic()-start,'method':'Actual one local/server full-round capacity review, no GPU or server writes','science_credit':0})
  if read(lock)==owner:lock.unlink()
if __name__=='__main__':print(json.dumps(run()))
