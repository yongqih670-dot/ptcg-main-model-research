"""Finite one-attempt full B role and CPU-only original archival, nothing else."""
import argparse,base64,datetime,hashlib,json,os,shlex,subprocess,sys,time,uuid
from pathlib import Path
import psutil
from lifecycle_scope import ROOT,read,sha,sources,authority,validate_role,admit_single,latch
PROJECT=ROOT.parents[4]
def main():
 p=argparse.ArgumentParser();p.add_argument('worker');p.add_argument('arguments',nargs='*');p.add_argument('--kind',choices=['CPU','GPU'],default='CPU');p.add_argument('--seconds',type=int,default=1800);p.add_argument('--reserve-gib',type=float,default=1);p.add_argument('--cores',type=int,default=1);p.add_argument('--interactive-archive',action='store_true');p.add_argument('--lifecycle-single',action='store_true');p.add_argument('--archive-case');a=p.parse_args()
 validate_role(a.kind,a.worker,a.arguments,a.seconds,a.cores,a.interactive_archive,a.lifecycle_single,a.archive_case is not None)
 authority(ROOT);protocol=admit_single(ROOT) if a.kind=='GPU' else None
 state=read(PROJECT/'research/autonomy/state.json')
 if state.get('active_job') or state.get('active_run_id') or (PROJECT/'research/autonomy/job.lock').exists():raise RuntimeError('Another controlled job exists')
 if psutil.virtual_memory().available<(11 if a.kind=='GPU' else 8)*2**30:raise MemoryError('Original local RAM reserve')
 from accounting import availability,pending,parent_hours
 totals,_=pending();ownCPU=totals['CPU']-parent_hours()['CPU']*3600
 if a.kind=='GPU' and (ownCPU>3600 or availability(planning_api_version=4)['CPU']*3600<3600):raise RuntimeError('Prelaunch1h or protected closure1h bound cannot fit')
 if a.kind=='CPU' and sum(read(q)['kind']=='CPU' for q in (ROOT/'reports').glob('job-*/REQUEST.json'))>=4:raise RuntimeError('CPU controlled-job cap4 exhausted')
 if availability(planning_api_version=4)[a.kind]*3600<a.seconds+(240 if a.kind=='GPU' else 0):raise RuntimeError('Single-scope or final protected budget insufficient')
 suffix=uuid.uuid4().hex[:10];case='framework-v13-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+suffix;out=ROOT/'reports'/('job-'+case);out.mkdir()
 started=time.monotonic();started_unix=time.time();terminal=False;launched=False;success=False
 owner={'pid':os.getpid(),'created':psutil.Process().create_time(),'case':case,'kind':'isolated_framework_engineering','science_credit':0};lock=PROJECT/'research/autonomy/job.lock'
 with lock.open('x') as f:json.dump(owner,f);f.flush();os.fsync(f.fileno())
 try:
  if a.kind=='GPU':
   with (ROOT/'reports/SINGLE_REGISTRATION.json').open('x',encoding='utf-8') as f:json.dump({'run_case':case,'attempt':1,'whole_seconds_max':10200,'protocol_sha256':sha(ROOT/'SINGLE_LIFECYCLE_PROTOCOL.json'),'science_credit':0},f,indent=2)
  logical=0;census=Path('\\\\?\\'+str(PROJECT.resolve())) if os.name=='nt' else PROJECT
  for directory,dirs,names in os.walk(census,followlinks=False):
   for name in dirs+names:
    q=Path(directory)/name
    try:
     if q.is_symlink() or q.is_file():logical+=q.lstat().st_size
    except FileNotFoundError:pass
  reserve=int(a.reserve_gib*2**30);free=psutil.disk_usage(str(PROJECT)).free
  if logical+reserve>240*2**30 or free-reserve<20*2**30:raise OSError('Actual local capacity/free reserve')
  (out/'local-capacity-admission.json').write_text(json.dumps({'actual_logical_bytes':logical,'reserved_new_bytes':reserve,'hard_bytes':240*2**30,'physical_free_bytes':free},indent=2),encoding='utf-8')
  selected=sources(ROOT);files=[]
  if a.kind=='GPU':selected['SINGLE_LIFECYCLE_PROTOCOL.json']={'sha256':sha(ROOT/'SINGLE_LIFECYCLE_PROTOCOL.json'),'bytes':(ROOT/'SINGLE_LIFECYCLE_PROTOCOL.json').stat().st_size}
  if a.archive_case:
   from archive_index import existing_sources,sizes
   from performance_legacy import read_job_report
   old=read_job_report(ROOT/'reports'/('job-'+a.archive_case))
   if old['terminal']['MainPID']!='0':raise ValueError('Original case is not terminal')
   request={'case':a.archive_case,'manifest_sha256':old['ticket']['manifest_sha256'],'known_local_hashes':sizes(existing_sources())}
   (out/'ARCHIVE_REQUEST.json').write_text(json.dumps(request,separators=(',',':')),encoding='utf-8');selected['ARCHIVE_REQUEST.json']={'sha256':sha(out/'ARCHIVE_REQUEST.json'),'bytes':(out/'ARCHIVE_REQUEST.json').stat().st_size}
  for name,row in sorted(selected.items()):
   data=(out/name if name=='ARCHIVE_REQUEST.json' else ROOT/name).read_bytes()
   if len(data)!=row['bytes'] or hashlib.sha256(data).hexdigest()!=row['sha256']:raise ValueError('Prepared packet source changed')
   files.append({'path':name,**row,'data':base64.b64encode(data).decode()})
  if len(files)>650 or sum(x['bytes'] for x in files)>8*2**20:raise ValueError('Original source packet bound')
  manifest=[{k:v for k,v in x.items() if k!='data'} for x in files];(out/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
  packet={'case':case,'suffix':suffix,'files':files,'project_id':'00000000-0000-0000-0000-4000ec5b6d9f','client_time':time.time(),'kind':a.kind,'maximum_seconds':a.seconds,'reserved_bytes':reserve,'CPU_cores':a.cores,'worker':a.worker,'arguments':a.arguments,'interactive_archive':a.interactive_archive,'authority':'Single full B lifecycle only; new primary authority is separately hash-bound; no science or B4.','manifest_sha256':hashlib.sha256(json.dumps(manifest,sort_keys=True).encode()).hexdigest()}
  if a.kind=='GPU':packet.update(lifecycle_single=True,case_started_unix=started_unix,end_to_end_deadline_unix=started_unix+10200,protocol_sha256=sha(ROOT/'SINGLE_LIFECYCLE_PROTOCOL.json'))
  else:
   packet.update(CPU_whole_started_unix=started_unix,CPU_whole_deadline_unix=started_unix+1800,archive_reuse=True)
   packet['maximum_seconds']=min(a.seconds,int(started_unix+1800-time.time()-30))
   if packet['maximum_seconds']<60:raise TimeoutError('CPU preparation exhausted fixed whole1800s')
  (out/'REQUEST.json').write_text(json.dumps({k:v for k,v in packet.items() if k!='files'},indent=2),encoding='utf-8')
  bootstrap="import os,pathlib,json; q=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3'); assert q.resolve()==q and q.stat().st_uid==os.getuid() and not q.stat().st_mode&0o077; assert json.loads((q/'.ptcg-owner.json').read_text())=={'root':str(q),'uid':os.getuid(),'project_id':'00000000-0000-0000-0000-4000ec5b6d9f'}; print('PTCG_V13_READONLY_AUTHENTICATED_READY',flush=True); "
  code=bootstrap+'import base64;exec(base64.b64decode('+repr(base64.b64encode((ROOT/'remote_job.py').read_bytes()).decode())+'))'
  deadline=packet['end_to_end_deadline_unix'] if a.kind=='GPU' else packet['CPU_whole_deadline_unix']
  command=['ssh','-T','-i',r'C:/Users/project_user\.ssh\project_key','-p','22022','-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=10','project_user@192.0.2.1','/usr/bin/python3','-B','-c',shlex.quote(code)]
  command=[sys.executable,'-B',str(ROOT/'ssh_preinitialize.py'),'--output-dir',str(out),'--deadline',str(deadline-30),'--',*command]
  sys.path.insert(0,str(PROJECT));from archive_controller import exchange
  launched=True;raw=exchange(command,packet,out,PROJECT,max(1,deadline-time.time()-30));terminal=raw['terminal']['MainPID']=='0'
  if raw['returncode']!=0 or not terminal or raw.get('summary',{}).get('status')!='PASS':raise RuntimeError('Actual terminal/full summary failed; preserve original native result')
  if a.kind=='GPU':
   from lifecycle_scope import validate_single_result
   validate_single_result(raw)
   if raw['terminal']['ExecMainStatus']!='0' or not raw['shared_GPU_load']['complete'] or raw['watchdog']['child_returncode']!=0:raise RuntimeError('Normal native/monitor/watchdog completion missing')
  if time.monotonic()-started>(10200 if a.kind=='GPU' else 1800):raise TimeoutError('Fixed whole-job bound exceeded')
  success=True;print(json.dumps({'case':case,'status':'PASS','kind':a.kind,'whole_seconds':time.monotonic()-started,'performance_sample':False,'science_credit':0}),flush=True)
 finally:
  if a.kind=='GPU' and not success:latch(ROOT,case,'One full lifecycle failed; no retry, no replacement and no automatic B4')
  if launched and not terminal:
   try:
    from fenced_terminal_support import finish_failed_exchange
    terminal=finish_failed_exchange(packet,out)['terminal_proven'] is True
   except BaseException as e:
    with (out/'failed-exchange-terminal-error.json').open('x') as f:json.dump({'error':str(e),'terminal_proven':False,'retain_original_lock':True},f)
  (out/'receipt.json').write_text(json.dumps({'aggregation_id':case,'kind':a.kind,'charged_seconds':time.monotonic()-started,'terminal_proven':terminal,'no_wait_exemption':True,'science_credit':0},indent=2),encoding='utf-8')
  if terminal or not launched:
   current=read(lock)
   if current.get('pid')==owner['pid'] and current.get('created')==owner['created']:lock.unlink()
if __name__=='__main__':main()
