"""Fresh bounded owned capacity/idle-GPU forecast, before any B registration."""
import argparse,datetime,json,math,os,shlex,subprocess,time,uuid
from pathlib import Path
import psutil
from performance import ROOT,PROJECT,read,sha,save_new,parent
CODE=r'''
import json,os,pathlib,resource,shutil,signal,subprocess,sys,time
signal.alarm(180);resource.setrlimit(resource.RLIMIT_AS,(256*2**20,256*2**20));os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
p=json.loads(sys.stdin.readline(64*1024));roots=[pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3'),pathlib.Path('/srv/storage1/project_user/ptcg-hybrid-v3')];sizes=[]
for root in roots:
 assert root.resolve()==root and root.stat().st_uid==os.getuid()
 assert json.loads((root/'.ptcg-owner.json').read_text())=={'root':str(root),'uid':os.getuid(),'project_id':'00000000-0000-0000-0000-4000ec5b6d9f'}
 total=0
 for current,dirs,names in os.walk(root,followlinks=False):
  for name in dirs+names:
   q=pathlib.Path(current)/name
   try:
    if q.is_symlink() or q.is_file():total+=q.lstat().st_size
   except FileNotFoundError:pass
 sizes.append(total)
growth=p['forecast_bytes'];free=shutil.disk_usage(roots[0]).free
assert sum(sizes)+growth<=256*2**30 and free-growth>=20*2**30
q=subprocess.run(['nvidia-smi','-i','4','--query-gpu=index,uuid,name,driver_version,memory.total,memory.used,utilization.gpu','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True,timeout=5)
gpu=[x.strip() for x in q.stdout.strip().split(',')]
assert ', '.join(gpu[:5])==p['expected_GPU4_row']
ready=int(gpu[5])<=64 and int(gpu[6])==0 and int(gpu[4])-int(gpu[5])>=20480
print(json.dumps({'logical_bytes':sizes,'total_logical_bytes':sum(sizes),'physical_free_bytes':free,'root_devices':[x.stat().st_dev for x in roots],'GPU4':gpu,'GPU4_approved_shared_ready':ready,'server_files_written':0,'at_unix':time.time()}))
'''
def inspect(remaining=4):
 if type(remaining) is not int or not 1<=remaining<=4:raise ValueError('Remaining new B count1..4 required')
 if (PROJECT/'research/autonomy/job.lock').exists():raise ValueError('Resource admission requires no active owned job')
 if psutil.virtual_memory().available<8*2**30:raise MemoryError('Keep local8GiB reserve for CPU preparation')
 _,old=parent();original=read(old/'PERFORMANCE_PROTOCOL.json');growth=math.ceil((read(ROOT/'reports/reused/V9_PLANNING_CENSUS.json')['complete_B4_growth_upper_bound_bytes']-2**30)*remaining/4)+2**30
 started=time.monotonic();suffix=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:6]
 try:
  logical=0;census=Path('\\\\?\\'+str(PROJECT.resolve())) if os.name=='nt' else PROJECT
  for current,dirs,names in os.walk(census,followlinks=False):
   for name in dirs+names:
    path=Path(current)/name
    try:
     if path.is_symlink() or path.is_file():logical+=path.lstat().st_size
    except FileNotFoundError:pass
  free=psutil.disk_usage(str(PROJECT)).free
  if logical+growth>240*2**30 or free-growth<20*2**30:raise OSError('Complete remaining B4 forecast cannot fit original local capacity/free reserve')
  expected=next(x for x in original['environment']['GPU_driver_rows'] if x.startswith('4,'))
  cmd=['ssh','-T','-i',r'C:/Users/project_user\.ssh\project_key','-p','22022','-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=5','project_user@192.0.2.1','/usr/bin/python3','-B','-c',shlex.quote(CODE)]
  result=subprocess.run(cmd,input=json.dumps({'forecast_bytes':growth,'expected_GPU4_row':expected})+'\n',capture_output=True,text=True,timeout=190,check=True);server=json.loads(result.stdout)
  from accounting import availability
  budget=availability(planning_api_version=4)
  if budget['GPU']<remaining*10200/3600-1e-9 or budget['CPU']<1:raise ValueError('Ordinary remaining budget too small; final reserve protected')
  memory=psutil.virtual_memory().available
  value={'status':'PASS','observed_unix':time.time(),'at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'remaining_new_B':remaining,'forecast_new_retained_plus_closure_bytes':growth,
   'local':{'logical_bytes':logical,'physical_free_bytes':free,'available_RAM_bytes':memory},'server':server,'ordinary_hours_remaining':budget,
   'ready_for_new_GPU_case':memory>=11*2**30 and server['GPU4_approved_shared_ready'],'RAM_11GiB_is_separate_start_gate':True,'local240_server256GiB_and20GiB_free_preserved':True,'science_credit':0}
  save_new(ROOT/'reports'/('admission-'+suffix+'.json'),value)
  (ROOT/'reports/FRESH_B4_ADMISSION.json').write_text(json.dumps(value,indent=2),encoding='utf-8')
  return value
 finally:
  save_new(ROOT/'reports'/('preparation-admission-'+suffix+'.json'),{'aggregation_id':'framework-v12-admission-'+suffix,'kind':'CPU','charged_seconds':time.monotonic()-started,'method':'Actual local/server full remaining B forecast, original owner/mount identity and idle GPU4 admission; no GPU work.','science_credit':0})
if __name__=='__main__':
 parser=argparse.ArgumentParser();parser.add_argument('--remaining',type=int,default=4);args=parser.parse_args();print(json.dumps(inspect(args.remaining)))
