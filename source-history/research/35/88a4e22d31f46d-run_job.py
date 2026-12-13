"""Exclusive finite engineering launcher, independent immutable receipts."""
import argparse,ast,base64,datetime,hashlib,json,os,shlex,subprocess,sys,time,uuid
from pathlib import Path
import psutil
ROOT=Path(__file__).resolve().parent;PROJECT=ROOT.parents[4]
def main():
 p=argparse.ArgumentParser();p.add_argument('worker');p.add_argument('--kind',choices=['CPU','GPU'],default='CPU');p.add_argument('--seconds',type=int,default=1800);p.add_argument('--reserve-gib',type=float,default=2);p.add_argument('--cores',type=int,default=1);p.add_argument('--interactive-archive',action='store_true');p.add_argument('--qualification',action='store_true');p.add_argument('--benchmark-case',type=int);p.add_argument('--archive-case');p.add_argument('--control-preaccept',action='store_true');p.add_argument('arguments',nargs='*');a=p.parse_args()
 if a.control_preaccept:
  if a.arguments:raise ValueError('No extra preaccept arguments')
  a.arguments=['--control-preaccept']
  if a.kind!='GPU' or a.worker!='checkpoint_watchdog.py' or a.seconds!=3360 or a.cores!=4 or not a.interactive_archive or a.benchmark_case is not None:raise ValueError('Exact bounded real GPU preaccept role required')
 if a.kind=='GPU':
  from execution_boundaries import admit_GPU
  admit_GPU(ROOT,a.control_preaccept)
 if a.qualification:
  if a.worker!='checkpoint_watchdog.py':raise ValueError('Qualification requires the owned reliable watchdog')
  a.arguments.append('--qualification')
 if a.kind=='GPU':
  from shared_gpu_policy import require_authorization
  require_authorization(ROOT)
  from control_binding import verify
  verify(ROOT)
 maximum=9960 if a.kind=='GPU' and a.benchmark_case is not None else 5400 if a.kind=='GPU' else 1800
 if not 0<a.seconds<=maximum or a.cores not in (1,2,4):raise ValueError('Original project, qualification or hardware limits')
 if psutil.virtual_memory().available<(11 if a.kind=='GPU' else 8)*2**30 or psutil.disk_usage(str(PROJECT)).free<20*2**30:raise RuntimeError('Local admission memory/free reserve; runtime8GiB unchanged')
 state=json.loads((PROJECT/'research/autonomy/state.json').read_text('utf-8-sig'));full_policy=json.loads((PROJECT/'research/autonomy/policy.json').read_text('utf-8-sig'));policy=full_policy['budget']
 ticket_bounds=None
 if a.benchmark_case is not None:
  from ticket_scope import bounds
  ticket_bounds=bounds(int(full_policy['execution']['job_wall_hours_max']*3600),ROOT)
  if a.seconds>ticket_bounds['runtime_seconds'] or a.seconds+240>ticket_bounds['whole_seconds']:raise ValueError('Entire new benchmark exceeds original or exactly authorized forward bound')
 if state.get('active_run_id') or state.get('active_job'):raise RuntimeError('Scientific controller has active heavy work')
 if a.kind=='GPU' and not a.control_preaccept and (a.benchmark_case is None or a.qualification):raise ValueError('Only four explicitly frozen new B measurements may use GPU')
 if a.kind=='GPU' and not a.control_preaccept and (type(a.benchmark_case) is not int or not 0<=a.benchmark_case<4 or a.worker!='checkpoint_watchdog.py' or a.arguments!=['B',('baseline','candidate','candidate','baseline')[a.benchmark_case]] or a.cores!=4 or not a.interactive_archive):raise ValueError('Exact new B4 role/order required before registration')
 from accounting import parent_hours
 previous=parent_hours(state)
 for q in (ROOT/'reports').glob('preparation-*.json'):previous['CPU']+=json.loads(q.read_text())['charged_seconds']/3600
 for q in (ROOT/'reports').glob('job-*/receipt.json'):
  d=json.loads(q.read_text());previous[d['kind']]+=d['charged_seconds']/3600
 for q in (ROOT/'reports').glob('SUPPLEMENTAL_*_COST*.json'):
  d=json.loads(q.read_text());previous[d['kind']]+=d['charged_seconds']/3600
 if a.kind=='GPU' and previous['GPU']-parent_hours(state)['GPU']+(a.seconds+240)/3600>40800/3600+1e-9:raise RuntimeError('New B4 aggregate40800GPUsecond ceiling')
 if a.kind=='CPU' and (not (a.worker=='archive_case_worker.py' and a.cores==1 and a.interactive_archive and a.archive_case is not None or a.worker=='capacity_scope_worker.py' and a.cores==1 and not a.interactive_archive and a.archive_case is None and a.seconds==300)):raise ValueError('Only bounded new-source CPU archival through this launcher')
 for kind in ('CPU','GPU'):
  from accounting import availability
  available=availability(planning_api_version=4)[kind]
  requested=a.seconds+(240 if a.kind=='GPU' else 0)
  if available<(requested/3600 if kind==a.kind else 0):raise RuntimeError('Ordinary cumulative budget exhausted')
 suffix=uuid.uuid4().hex[:10];case='framework-v12-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+suffix
 out=ROOT/'reports'/('job-'+case);out.mkdir()
 owner={'pid':os.getpid(),'created':psutil.Process().create_time(),'case':case,'at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'kind':'isolated_framework_engineering','science_credit':0}
 lock=PROJECT/'research/autonomy/job.lock'
 with lock.open('x') as f:json.dump(owner,f);f.flush();os.fsync(f.fileno())
 start=time.monotonic();case_started_unix=time.time();terminal=False;launched=False;succeeded=False
 if a.control_preaccept:
  from performance import save_new
  save_new(ROOT/'reports/PREACCEPT_REGISTRATION.json',{'run_case':case,'maximum_whole_seconds':3600,'attempt':1,'science_credit':0})
 try:
  protocol=None
  if a.benchmark_case is not None:
   from performance import admit_case
   if a.qualification or a.worker!='checkpoint_watchdog.py' or len(a.arguments)!=2 or a.kind!='GPU' or a.cores!=4 or not a.interactive_archive:raise ValueError('Frozen full-workload role differs')
   protocol=admit_case(a.benchmark_case,*a.arguments,out)
   if a.seconds!=protocol['cost_forecast'][a.arguments[0]]['bounded_case_seconds']:raise ValueError('Finite frozen ticket duration differs')
  local_logical=0
  census_root=Path('\\\\?\\'+str(PROJECT.resolve())) if os.name=='nt' else PROJECT
  for directory,dirs,names in os.walk(census_root,followlinks=False):
   for name in dirs+names:
    path=Path(directory)/name
    try:
     if path.is_symlink() or path.is_file():local_logical+=path.lstat().st_size
    except FileNotFoundError:pass
  reserve=int(a.reserve_gib*2**30);local_hard=policy['new_workspace_artifacts_gib_max']*2**30
  if local_logical+reserve>local_hard or psutil.disk_usage(str(PROJECT)).free-reserve<20*2**30:raise RuntimeError('Actual local logical capacity or physical reserve')
  (out/'local-capacity-admission.json').write_text(json.dumps({'actual_logical_bytes':local_logical,'reserved_new_bytes':reserve,'hard_bytes':local_hard,'actual_free_bytes':psutil.disk_usage(str(PROJECT)).free,'at':datetime.datetime.now(datetime.timezone.utc).isoformat()},indent=2))
  files=[]
  for q in sorted(ROOT.rglob('*.py')):
   rel=q.relative_to(ROOT)
   if any(x in rel.parts for x in ('reports','__pycache__')):continue
   data=q.read_bytes();ast.parse(data,filename=str(q));files.append({'path':rel.as_posix(),'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest(),'data':base64.b64encode(data).decode()})
  extras=['AUTHORITY.json','FORWARD_BENCHMARK_AUTHORITY.json','USER_EXECUTION_BOUNDARIES.json']+(['NATIVE_INPUTS.json'] if (ROOT/'NATIVE_INPUTS.json').exists() else [])
  extras.extend(name for name in ('GPU_SHARED_PROPOSAL.json','GPU_SHARED_AUTHORITY.json') if (ROOT/name).exists())
  if a.archive_case:
   if a.worker!='archive_case_worker.py' or a.kind!='CPU' or not a.interactive_archive or a.benchmark_case is not None:raise ValueError('Read-only archival job role differs')
   from archive_index import existing_sources,sizes
   from performance import read_job_report
   old=ROOT/'reports'/('job-'+a.archive_case);source=read_job_report(old)
   if source['terminal']['MainPID']!='0':raise ValueError('Original engineering case not terminal')
   request={'case':a.archive_case,'manifest_sha256':source['ticket']['manifest_sha256'],'known_local_hashes':sizes(existing_sources())}
   (out/'ARCHIVE_REQUEST.json').write_text(json.dumps(request,separators=(',',':')),encoding='utf-8')
   extras.append('ARCHIVE_REQUEST.json')
  if protocol is not None:
   extras.append('PERFORMANCE_PROTOCOL.json')
   if ticket_bounds['authority'] and ticket_bounds['authority']['path'] not in extras:extras.append(ticket_bounds['authority']['path'])
  for name in ['INPUT_SOURCES.json','baseline/ptcg_lab/public_cg/metadata.json','candidate/ptcg_lab/public_cg/metadata.json',*extras]:
   data=(out/name if name=='ARCHIVE_REQUEST.json' else ROOT/name).read_bytes();files.append({'path':name,'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest(),'data':base64.b64encode(data).decode()})
  manifest=[{k:v for k,v in x.items() if k!='data'} for x in files]
  (out/'manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
  packet={'case':case,'suffix':suffix,'files':files,'project_id':'00000000-0000-0000-0000-4000ec5b6d9f','client_time':time.time(),
   'kind':a.kind,'maximum_seconds':a.seconds,'reserved_bytes':int(a.reserve_gib*2**30),'CPU_cores':a.cores,'worker':a.worker,'arguments':a.arguments,'interactive_archive':a.interactive_archive,
   'authority':'2026-11-07 direct user: complete full framework optimization for subsequent formal activation; isolated engineering, no science/controller transfer.',
   'manifest_sha256':hashlib.sha256(json.dumps(manifest,sort_keys=True).encode()).hexdigest()}
  if a.control_preaccept:packet.update(control_preaccept=True,case_started_unix=case_started_unix,end_to_end_deadline_unix=case_started_unix+3600)
  if a.kind=='CPU':
   packet.update(CPU_whole_started_unix=case_started_unix,CPU_whole_deadline_unix=case_started_unix+1800)
   packet['maximum_seconds']=min(a.seconds,int(case_started_unix+1800-time.time()-30))
   if packet['maximum_seconds']<60 or a.worker=='capacity_scope_worker.py' and packet['maximum_seconds']!=300:raise TimeoutError('CPU preparation cannot fit original1800s whole-job bound')
  if protocol is not None:packet.update(benchmark_case=a.benchmark_case,protocol_sha256=hashlib.sha256((ROOT/'PERFORMANCE_PROTOCOL.json').read_bytes()).hexdigest(),case_started_unix=case_started_unix,end_to_end_deadline_unix=case_started_unix+a.seconds+240)
  if protocol is not None:packet['scope_exception']=ticket_bounds['authority']
  if a.archive_case:packet['archive_reuse']=True
  if a.worker in ('transport_delta_worker.py','repair_fixture_worker.py','data_shift_wire_worker.py','base_selection_wire_worker.py'):packet['wire_fixture_no_cache']=True
  (out/'REQUEST.json').write_text(json.dumps({k:v for k,v in packet.items() if k!='files'},indent=2),encoding='utf-8')
  code='import base64;exec(base64.b64decode('+repr(base64.b64encode((ROOT/'remote_job.py').read_bytes()).decode())+'))'
  bootstrap="import os,pathlib,json; q=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3'); assert q.resolve()==q and q.stat().st_uid==os.getuid() and not q.stat().st_mode&0o077; assert json.loads((q/'.ptcg-owner.json').read_text())=={'root':str(q),'uid':os.getuid(),'project_id':'00000000-0000-0000-0000-4000ec5b6d9f'}; print('PTCG_V12_READONLY_AUTHENTICATED_READY',flush=True); "
  code=bootstrap+code
  command=['ssh','-T','-i',r'C:/Users/project_user\.ssh\project_key','-p','22022','-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=10','project_user@192.0.2.1','/usr/bin/python3','-B','-c',shlex.quote(code)]
  preinitialize_deadline=packet['end_to_end_deadline_unix']-30 if a.kind=='GPU' else packet['CPU_whole_deadline_unix']-30
  command=[sys.executable,'-B',str(ROOT/'ssh_preinitialize.py'),'--output-dir',str(out),'--deadline',str(preinitialize_deadline),'--',*command]
  launched=True
  if a.interactive_archive:
   sys.path.insert(0,str(PROJECT));from archive_controller import exchange
   timeout=max(1,packet['end_to_end_deadline_unix']-time.time()-30) if a.kind=='GPU' else max(1,packet['CPU_whole_deadline_unix']-time.time()-30)
   d=exchange(command,packet,out,PROJECT,timeout)
  else:
   r=subprocess.run(command,input=json.dumps(packet)+'\n',text=True,capture_output=True,timeout=min(a.seconds+90,max(1,packet['CPU_whole_deadline_unix']-time.time()-30)))
   (out/'stdout.json').write_text(r.stdout,encoding='utf-8');(out/'stderr.txt').write_text(r.stderr,encoding='utf-8')
   if r.returncode:raise RuntimeError(r.stderr[-4000:])
   d=json.loads(r.stdout)
  terminal=d['terminal']['MainPID']=='0'
  summary=d.get('summary',{});brief={k:v for k,v in summary.items() if k not in ('rows','pilot_reports')}
  if 'rows' in summary:brief['rows']=[{k:v for k,v in x.items() if k not in ('mapping','shards','source_engine_paths')} for x in summary['rows']]
  if 'pilot_reports' in summary:brief['pilot_reports']=summary['pilot_reports']
  print(json.dumps({'case':case,'returncode':d['returncode'],'wall_seconds':d['wall_seconds'],'summary':brief,'stderr':d['stderr'][-3000:]}))
  if d['returncode']:raise RuntimeError('Finite engineering case failed; immutable evidence retained')
  if summary.get('status')!='PASS':raise RuntimeError('Terminal wrapper without completed PASS evidence; preserve outcome')
  succeeded=True
 finally:
  if a.kind=='GPU' and not succeeded:
   from execution_boundaries import latch_failure
   latch_failure(ROOT,case,'Unexpected GPU/control execution failure; no further automatic GPU jobs or new round')
  if launched and not terminal:
   try:
    from fenced_terminal_support import finish_failed_exchange
    proof=finish_failed_exchange(packet,out)
    terminal=proof['terminal_proven'] is True
   except BaseException as cleanup_error:
    with (out/'failed-exchange-terminal-error.json').open('x',encoding='utf-8') as cleanup_stream:
     json.dump({'type':type(cleanup_error).__name__,'error':str(cleanup_error),'terminal_proven':False,'retain_original_lock':True,'science_credit':0},cleanup_stream,indent=2)
  (out/'receipt.json').write_text(json.dumps({'aggregation_id':case,'kind':a.kind,'charged_seconds':time.monotonic()-start,'science_credit':0,'terminal_proven':terminal,'no_wait_exemption':True},indent=2),encoding='utf-8')
  if terminal or not launched:
   current=json.loads(lock.read_text())
   if current.get('pid')==owner['pid'] and current.get('created')==owner['created']:lock.unlink()
  else:print('Unproven terminal: retain lock for identity-bound reconciliation; never clear by elapsed time alone.')
if __name__=='__main__':main()
