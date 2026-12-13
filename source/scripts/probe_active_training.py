"""Small read-only observation of the single identity-bound remote job."""
import json
from pathlib import Path
import subprocess
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
root=Path(__file__).resolve().parents[1];state=read_json(root/'research/autonomy/state.json');rid=state.get('active_run_id') or state['last_run_id']
run=root/'runs'/rid;config=read_json(run/'config.json');lease=read_json(run/'remote-job.json')
params={'run_id':rid,'manifest_sha256':sha256(run/'remote-training-manifest.json'),'identity':lease['identity'],
        'project_root':config.get('server_project_root','/srv/storage1/project_user/ptcg-hybrid-v3')}
code='P='+repr(params)+r'''
import pathlib,os,json,hashlib,subprocess,sys,time
root=pathlib.Path(P['project_root']);job=root/'jobs'/P['run_id']
if str(root) not in ('/srv/storage1/project_user/ptcg-hybrid-v3','/srv/storage2/project_user/ptcg-hybrid-v3'):raise ValueError('Unapproved project root')
for path in [root,root/'jobs',job]:
 if path.is_symlink() or path.resolve()!=path or path.stat().st_uid!=os.getuid():raise ValueError('Unowned or linked job path')
if hashlib.sha256((job/'training-manifest.raw.json').read_bytes()).hexdigest()!=P['manifest_sha256'] or json.loads((job/'identity.json').read_text())!=P['identity']:raise ValueError('Active job identity changed')
data={}
for name in ['hard-protection.json','actual-resource-share.json','transport-cache-retirement.json','fixture-cache-retirement.json','terminal-cache-retirement.json',
 'continuation-inheritance.json','fresh-experiment-inheritance.json','cooperative-pause-acceptance.json',
 'fresh-gpu-bootstrap.json','fresh-gpu-restore.json','derived-inheritance.json','derived-gpu-bootstrap.json',
 'derived-gpu-restore.json','CPU-GPU-parity-v0000.json','CPU-GPU-parity-v0001.json',
 'CPU-GPU-parity-v0002.json','CPU-GPU-parity-v0003.json','CPU-GPU-parity-v0004.json',
 'CPU-GPU-parity-v0005.json','CPU-GPU-parity-v0006.json','CPU-GPU-parity-v0007.json',
 'CPU-GPU-parity-v0008.json','CPU-GPU-parity-v0009.json','CPU-GPU-parity-v0010.json',
 'archive-live-audit.json','archive-retirement-barriers.json','training-updates.json','checkpoint-commits/index.json',
 'payload-config.json','league.json','inflight.json','progress.json','failure.json','metrics.json','trial-metrics.json']:
 path=job/name
 if path.exists():
  limit=512*1024 if name in ('checkpoint-commits/index.json','training-updates.json','metrics.json','trial-metrics.json') else 65536
  if path.is_symlink() or path.stat().st_uid!=os.getuid() or path.stat().st_size>limit:raise ValueError('Metadata envelope differs')
  raw=path.read_bytes();data[name]={'sha256':hashlib.sha256(raw).hexdigest(),'data':json.loads(raw)}
ticket=json.loads((job/'ticket.json').read_text());selected_uuid=ticket.get('gpu_uuid');selected_index=ticket.get('gpu_index');CPU_only=ticket['kind']=='training_check'
if not CPU_only and selected_index not in [4,5,6,7]:raise ValueError('Observed job GPU is not authorized')
if CPU_only and (selected_uuid is not None or selected_index is not None):raise ValueError('CPU check unexpectedly names a GPU')
gpu='0, 0' if CPU_only else subprocess.run(['nvidia-smi','-i',selected_uuid,'--query-gpu=memory.used,utilization.gpu','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True,timeout=8).stdout.strip()
env=dict(os.environ,XDG_RUNTIME_DIR='/run/user/'+str(os.getuid()),DBUS_SESSION_BUS_ADDRESS='unix:path=/run/user/'+str(os.getuid())+'/bus')
props=subprocess.run(['systemctl','--user','show',P['identity']['unit'],'--property=ControlGroup','--property=InvocationID','--property=ActiveState','--property=SubState','--property=LoadState','--property=Result','--property=ExecMainStatus','--property=ExecMainStartTimestampMonotonic'],capture_output=True,text=True,check=True,timeout=8,env=env).stdout
props=dict(x.split('=',1) for x in props.splitlines() if '=' in x)
if props.get('InvocationID')!=P['identity']['invocation_id']:raise ValueError('Observed service invocation differs')
if not props.get('ControlGroup'):
 boot=pathlib.Path('/proc/sys/kernel/random/boot_id').read_text().strip()
 if (boot!=P['identity']['host_boot_id'] or props.get('ExecMainStartTimestampMonotonic')!=str(P['identity']['start_monotonic'])
     or props.get('LoadState')!='loaded' or props.get('SubState') not in ('exited','dead','failed')):raise ValueError('Same invocation terminal state is not proven')
 print(json.dumps({'CPU_only':CPU_only,'files':data,'selected_gpu_index':selected_index,'selected_gpu_uuid':selected_uuid,
  'selected_gpu_memory_utilization':gpu,'gpu_processes':[],'service_state':props['ActiveState'],'kernel_frozen':None,
  'same_job_resume_idle_admissible':False,'own_open_project_files':[],'own_memory_current_bytes':0,
  'terminal_observation':True,'service_properties':props,'host_boot_id':boot,'server_unix':time.time(),
  'note':'Read-only terminal observation; does not replace controller archive reconciliation or count as scientific success'}))
 sys.exit(0)
group=pathlib.Path('/sys/fs/cgroup')/props['ControlGroup'].lstrip('/')
own={int(x) for x in (group/'cgroup.procs').read_text().split()} if group.exists() else set()
apps='' if CPU_only else subprocess.run(['nvidia-smi','-i',selected_uuid,'--query-compute-apps=gpu_uuid,pid,used_memory','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True,timeout=8).stdout
gpu_processes=[]
for line in apps.splitlines():
 p=[x.strip() for x in line.split(',')]
 if len(p)==3 and p[0]==selected_uuid and p[1].isdigit():gpu_processes.append({'pid':int(p[1]),'memory_mib':p[2],'belongs_to_owned_job_cgroup':int(p[1]) in own})
events=dict(line.split() for line in (group/'cgroup.events').read_text().splitlines()) if group.exists() else {}
own_memory=sum(int(p['memory_mib']) for p in gpu_processes if p['belongs_to_owned_job_cgroup'] and p['memory_mib'].isdigit())
device=[int(x.strip()) for x in gpu.split(',')]
no_foreign=not any(not p['belongs_to_owned_job_cgroup'] for p in gpu_processes)
resume_admissible=no_foreign and device[0]-own_memory<=64 and device[1]<=1 and events.get('frozen')=='1'
own_open_files=[]
for pid in own:
 directory=pathlib.Path('/proc')/str(pid)/'fd'
 try:
  for fd in directory.iterdir():
   try:target=os.readlink(fd)
   except OSError:continue
   if target.startswith(str(root)+'/') and not target.endswith('/logs/payload.log'):
    own_open_files.append({'pid':pid,'project_relative':target[len(str(root))+1:]})
 except FileNotFoundError:continue
 if len(own_open_files)>32:raise ValueError('Own open-file observation exceeds bound')
own_process_io=[]
for pid in sorted(own):
 directory=pathlib.Path('/proc')/str(pid)
 try:
  if directory.stat().st_uid!=os.getuid():raise ValueError('Own cgroup process UID differs')
  before=(directory/'stat').read_text();start=before[before.rfind(')')+2:].split()[19]
  counters={key:int(value) for key,value in (line.split(':',1) for line in (directory/'io').read_text().splitlines())}
  after=(directory/'stat').read_text();following_start=after[after.rfind(')')+2:].split()[19]
  if following_start!=start:raise ValueError('Process identity changed during read-only I/O observation')
  own_process_io.append({'pid':pid,'start_ticks':start,'counters':counters})
 except (FileNotFoundError,ProcessLookupError):continue
 except PermissionError:own_process_io.append({'pid':pid,'counters_unavailable':'permission_denied'})
io_observed_monotonic=time.monotonic()
print(json.dumps({'CPU_only':CPU_only,'files':data,'selected_gpu_index':selected_index,'selected_gpu_uuid':selected_uuid,'selected_gpu_memory_utilization':gpu,'gpu_processes':gpu_processes,'service_state':props['ActiveState'],
 'kernel_frozen':events.get('frozen'),'own_memory_mib':own_memory,'no_foreign_compute_processes':no_foreign,'same_job_resume_idle_admissible':resume_admissible,
 'own_open_project_files':own_open_files,'own_memory_current_bytes':int((group/'memory.current').read_text()),'own_cpu_stat':(group/'cpu.stat').read_text(),
 'own_process_io':own_process_io,'own_process_io_observed_monotonic':io_observed_monotonic}))
'''
result=subprocess.run(ssh_command(config),input=code,text=True,capture_output=True,timeout=30)
if result.returncode:raise RuntimeError('Read-only active-job observation failed: '+result.stderr[-400:])
record={'at':utcnow(),'read_only':True,'run_id':rid,'identity':lease['identity'],**json.loads(result.stdout)}
atomic_json(run/'remote-progress-observation.json',record)
history=run/'remote-observations';history.mkdir(exist_ok=True)
snapshot=history/(record['at'].replace(':','').replace('+','').replace('.','')+'.json')
if snapshot.exists():raise ValueError('Immutable runtime observation already exists')
atomic_json(snapshot,record)
atomic_json(run/'latest-remote-observation-reference.json',{'path':snapshot.relative_to(root).as_posix(),'sha256':sha256(snapshot)})
files={k:((v['data'].get('status') or v['data'].get('stage') or v['data'].get('cursor'))
          if isinstance(v['data'],dict) else {'entries':len(v['data'])}) for k,v in record['files'].items()}
print({'run_id':rid,'at':record['at'],'files':files,'gpu_index':record['selected_gpu_index'],'gpu':record['selected_gpu_memory_utilization'],
       'gpu_processes':record['gpu_processes'],'service_state':record['service_state'],'kernel_frozen':record['kernel_frozen'],
       'same_job_resume_idle_admissible':record['same_job_resume_idle_admissible'],'own_open_project_files':record['own_open_project_files'],
       'own_memory_current_mib':round(record['own_memory_current_bytes']/2**20)})
