"""User-authorized finite CUDA engineering fixture, serial under shared job lock.

No scientific controller/state/policy/source/environment edits. New case and
ticket only. The existing lock is acquired exclusively when free, never stolen.
Original leases and old results remain untouched; no scientific checkpoints are
loaded or adopted. Actual native-input/full production acceptance is separate.
"""
import base64,datetime,hashlib,json,os,shlex,subprocess,sys,time,uuid,ast,textwrap
from pathlib import Path
import psutil
import server_cpu_checks as base
ROOT=Path(__file__).resolve().parent;PROJECT=ROOT.parents[4]
ORCHESTRATOR=r'''
import json,os,pathlib,subprocess,sys,time
root=pathlib.Path(__file__).resolve().parent;ticket=json.loads((root.parent/'ticket.json').read_text())
sys.path.insert(0,str(root));from case_guard import run_case
if ticket['kind']!='framework_candidate_GPU_difference' or ticket['science_credit']!=0:raise ValueError('New engineering-only ticket required')
os.environ['CUDA_VISIBLE_DEVICES']=str(ticket['GPU_index'])
for k in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[k]='1'
os.sched_setaffinity(0,{ticket['CPU_affinity']})
cg=pathlib.Path('/sys/fs/cgroup')/pathlib.Path(pathlib.Path('/proc/self/cgroup').read_text().strip().split('::')[-1]).relative_to('/')
props=subprocess.run(['systemctl','--user','show',ticket['unit'],'--property=InvocationID,MainPID,RuntimeMaxUSec,MemoryMax,CPUQuotaPerSecUSec'],capture_output=True,text=True,timeout=5)
live=dict(s.split('=',1) for s in props.stdout.splitlines() if '=' in s)
if live.get('MainPID')!=str(os.getpid()) or live.get('InvocationID')!=os.environ.get('INVOCATION_ID'):raise RuntimeError('Actual GPU service identity differs')
summary={'status':'RUNNING','cases':[],'live_service':live,'GPU_index':ticket['GPU_index'],'science_credit':0,'native_or_original_checkpoint':False}
for arm in ('A','B'):
 for variant in ('baseline','candidate'):
  command=[sys.executable,'-I','-B',str(root/'gpu_worker.py'),'--variant',variant,'--arm',arm]
  result=run_case(command,deadline_unix=ticket['deadline_unix'],maximum_seconds=60)
  out=root/'gpu-results';out.mkdir(exist_ok=True)
  (out/(variant+'-'+arm+'.stdout')).write_text(result.stdout);(out/(variant+'-'+arm+'.stderr')).write_text(result.stderr)
  if result.returncode:
   summary.update(status='FAIL',failed_case=variant+'-'+arm,error=result.stderr[-12000:]);break
  summary['cases'].append(json.loads((out/(variant+'-'+arm)/'summary.json').read_text()))
 if summary.get('status')=='FAIL':break
if len(summary['cases'])==4:
 sys.path.insert(0,str(root));import gpu_worker as worker
 comparisons=[]
 for arm in ('A','B'):
  a=worker.torch.load(root/'gpu-results'/('baseline-'+arm)/'final.pt',map_location='cpu',weights_only=False)
  b=worker.torch.load(root/'gpu-results'/('candidate-'+arm)/'final.pt',map_location='cpu',weights_only=False)
  delta=worker.error(a,b)
  if delta>5e-6:raise RuntimeError('Candidate/baseline full-state difference exceeds5e-6')
  comparisons.append({'arm':arm,'full_state_max_error':delta})
 summary.update(status='PASS',baseline_candidate=comparisons)
summary.update(cgroup_memory_peak_bytes=int((cg/'memory.peak').read_text()),cgroup_memory_max=(cg/'memory.max').read_text().strip(),
 cgroup_cpu_max=(cg/'cpu.max').read_text().strip(),scope='Real CUDA; original small Transformer code; synthetic tables/rows; NativeCheckpoints+full hash ACK+2 fresh-process cold points per variant/arm. No native sampling or original model checkpoint claim.')
(root/'gpu-summary.json').write_text(json.dumps(summary,indent=2));raise SystemExit(0 if summary['status']=='PASS' else 1)
'''

def main(mode='full'):
 suffix=uuid.uuid4().hex[:10];case='tr17-candidate-v3-gpu-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+suffix
 output=ROOT/'reports'/case;output.mkdir(parents=True)
 state=json.loads((PROJECT/'research/autonomy/state.json').read_text('utf-8-sig'))
 if state.get('active_job') or state.get('active_run_id'):raise RuntimeError('Heavy registered job is active; never take over')
 policy=json.loads((PROJECT/'research/autonomy/policy.json').read_text('utf-8-sig'))['budget']
 if (policy['gpu_job_wall_hours_max']-policy['gpu_job_wall_hours_reserved_final']-state['budget_used']['gpu_job_wall_hours'])*3600<600:raise RuntimeError('Ordinary GPU budget insufficient')
 lock=PROJECT/'research/autonomy/job.lock';owner={'pid':os.getpid(),'created':psutil.Process().create_time(),'at':datetime.datetime.now(datetime.timezone.utc).isoformat(),
 'kind':'isolated_framework_engineering','science_credit':0,'case':case,'authority':'Direct current user2026-11-06 actual environment acceptance; sole research controller remains unchanged.'}
 # Exclusive creation only, even a stale lock is never removed by this role.
 with lock.open('x',encoding='utf-8') as f:json.dump(owner,f);f.flush();os.fsync(f.fileno())
 terminal_proven=False;started=time.monotonic();process=None
 try:
  files=[]
  for folder in ('baseline','candidate','tests','interfaces','benchmarks'):
   for p in sorted((ROOT/folder).rglob('*.py')):
    data=p.read_bytes();files.append({'path':p.relative_to(ROOT).as_posix(),'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data),'base64':base64.b64encode(data).decode()})
  orchestrator=ORCHESTRATOR if mode=='full' else (ROOT/'distribution_orchestrator.py').read_text('utf-8')
  extra={'gpu_worker.py':(ROOT/'gpu_worker.py').read_bytes(),'worker_linux.py':orchestrator.encode(),'case_guard.py':(ROOT/'case_guard.py').read_bytes(),'capacity_guard.py':(ROOT/'capacity_guard.py').read_bytes()}
  if mode=='distribution':extra['distribution_worker.py']=(ROOT/'distribution_worker.py').read_bytes()
  actor=PROJECT/'agents/learned/tr17-b-fork-v107/ptcg/rl'
  for name in ('model.py','buffers.py','cards.py'):extra['fixture_actor/'+name]=(actor/name).read_bytes()
  extra['fixture_actor/__init__.py']=b''
  for name,data in extra.items():files.append({'path':name,'sha256':hashlib.sha256(data).hexdigest(),'bytes':len(data),'base64':base64.b64encode(data).decode()})
  manifest=[{k:v for k,v in f.items() if k!='base64'} for f in files]
  packet={'case':case,'suffix':suffix,'files':files,'project_id':'00000000-0000-0000-0000-4000ec5b6d9f',
   'manifest_sha256':hashlib.sha256(json.dumps(manifest,sort_keys=True).encode()).hexdigest(),
   'authority':owner['authority'],'client_unix':time.time(),'source_case':'tr17-candidate-v3-gpu-20261106T153339Z-2a45595c7e','mode':mode}
  (output/'source-manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
  remote=base.REMOTE.replace("unit='ptcg-candidate-cpu-'","unit='ptcg-candidate-gpu-'")
  remote=remote.replace("'framework_candidate_CPU_difference'","'framework_candidate_GPU_difference'")
  remote=remote.replace("'memory_max_bytes':2*2**30","'memory_max_bytes':8*2**30").replace("'maximum_wall_seconds':300","'maximum_wall_seconds':600")
  remote=remote.replace(";root=pathlib.Path(",";received_unix=time.time();root=pathlib.Path(")
  remote=remote.replace('used+4*2**20','used+256*2**20').replace('20*2**30+4*2**20','20*2**30+256*2**20')
  remote=remote.replace("retained_bytes,4*2**20,240*2**30","retained_bytes,256*2**20,240*2**30")
  remote=remote.replace("'deadline_unix':time.time()+300","'deadline_unix':time.time()+600")
  remote=remote.replace("--property=MemoryMax=2147483648","--property=MemoryMax=8589934592").replace("--property=RuntimeMaxSec=300","--property=RuntimeMaxSec=600").replace('timeout=320','timeout=620')
  select="""
if abs(received_unix-P['client_unix'])>5:raise RuntimeError('Bound server clock differs')
rows=subprocess.run(['nvidia-smi','--query-gpu=index,uuid,memory.total,memory.used,utilization.gpu','--format=csv,noheader,nounits'],capture_output=True,text=True,timeout=5,check=True).stdout.splitlines()
gpus={int(x[0]):x for row in rows if (x:=[p.strip() for p in row.split(',')])}
selected=next((gpus[i] for i in (6,7,4,5) if i in gpus and int(gpus[i][3])<128 and int(gpus[i][4])==0 and int(gpus[i][2])-int(gpus[i][3])>12288),None)
if selected is None:raise RuntimeError('No initially idle approved GPU; no reservation or takeover')
ticket.update(GPU_index=int(selected[0]),GPU_uuid=selected[1],GPU_jobs=1,GPU_memory_max_MiB=10240,source_case=P.get('source_case'),mode=P.get('mode'))
"""
  remote=remote.replace("with (case/'ticket.json').open('x')",select+"\nwith (case/'ticket.json').open('x')")
  remote=remote.replace("summary=packet/'reports/actual-linux/summary.json'","summary=packet/'gpu-summary.json'")
  remote=remote.replace('started=time.monotonic()','unit_started=True\nstarted=time.monotonic()')
  remote='import json,sys\nunit_started=False\ntry:\n'+textwrap.indent(remote,' ')+"\nexcept Exception as exc:\n print(json.dumps({'bootstrap_failure':True,'unit_started':unit_started,'error':type(exc).__name__+': '+str(exc)}))\n raise\n"
  ast.parse(remote);ast.parse(orchestrator);ast.parse((ROOT/'gpu_worker.py').read_text('utf-8'))
  bootstrap='import base64;exec(base64.b64decode('+repr(base64.b64encode(remote.encode()).decode())+'))'
  command=['ssh','-T','-i',r'C:/Users/project_user\.ssh\project_key','-p','22022','-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=10',
           'project_user@192.0.2.1','/usr/bin/python3','-B','-c',shlex.quote(bootstrap)]
  process=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
  owner['child']={'pid':process.pid,'created':psutil.Process(process.pid).create_time()}
  lock.write_text(json.dumps(owner),encoding='utf-8')
  stdout,stderr=process.communicate(json.dumps(packet),timeout=650)
  (output/'stdout.json').write_text(stdout,encoding='utf-8');(output/'stderr.log').write_text(stderr,encoding='utf-8')
  if process.returncode:
   try:failed=json.loads(stdout);terminal_proven=failed.get('bootstrap_failure') is True and failed.get('unit_started') is False
   except (ValueError,TypeError):pass
   raise RuntimeError('SSH/bootstrap failed; source/evidence retained: '+stderr[-1200:])
  report=json.loads(stdout);terminal_proven=report['properties'].get('MainPID')=='0'
  if not terminal_proven:raise RuntimeError('Owned service not terminal')
  summary=report.get('summary') or {}
  print(json.dumps({'case':case,'status':summary.get('status'),'remote_returncode':report['returncode'],'remote_wall_seconds':report['wall_seconds'],
    'completed_cases':len(summary.get('cases',[])),'error':summary.get('error'),'output':str(output)}))
  if summary.get('status')!='PASS':raise RuntimeError('Actual CUDA fixture failed; preserve original case and diagnose')
 finally:
  # In a channel failure the service still has its independent600s hard stop.
  # Keep this live lock owner until that complete safety window has elapsed.
  if not terminal_proven and process is not None:
   deadline=started+660
   while time.monotonic()<deadline:time.sleep(min(5,deadline-time.monotonic()))
  receipt={'aggregation_id':case,'local_wrapper_wall_seconds':time.monotonic()-started,'science_credit':0,'terminal_identity_proven':terminal_proven,
   'source_manifest_sha256':packet['manifest_sha256'] if 'packet' in locals() else None,'GPU_job_seconds':'Use actual remote wall, including failures; no wait exemption.',
   'no_global_state_or_science_ledger_changes':True,'job_lock_acquired_only_when_free':True}
  (output/'receipt.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
  if lock.exists():
   current=json.loads(lock.read_text())
   if current.get('pid')==owner['pid'] and current.get('created')==owner['created']:lock.unlink()
if __name__=='__main__':
 import argparse
 parser=argparse.ArgumentParser();parser.add_argument('--mode',choices=['full','distribution'],default='full');args=parser.parse_args();main(args.mode)
