"""Bounded metadata and input-difference probe through the original SSH path."""
from pathlib import Path
import hashlib,json,subprocess,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
OUT=ROOT/'research/autonomy/engineering/framework-v2-server-20261029'
c=read_json(ROOT/'research/framework_optimization/v2/reports/server-job-config.draft.json')
state=read_json(ROOT/'research/autonomy/state.json')
latest=state['remote_job'];parent=read_json(ROOT/'runs'/c['existing_restore_source']['run_id']/'remote-job.json')
sources=read_json(ROOT/'runs'/latest['run_id']/'remote-source.json')
names=['ptcg_lab/server_workspace.py','ptcg_lab/systemd_job.py','ptcg_lab/resource_profile.py']
params={'project_id':c['project_id'],'latest':latest,'parent':parent,'hashes':{n:sources[n] for n in names},
    'spec':c['framework_v2_acceptance'],'profile':c['server_resource_profile']}
code='P='+repr(params)+r'''
import pathlib,os,json,hashlib,time,subprocess,shutil,stat
started=time.monotonic();uid=os.getuid();root=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3')
control=root/'jobs'/P['latest']['run_id']/'control'
for name,digest in P['hashes'].items():
 p=control/name
 if p.is_symlink() or p.resolve()!=p or p.stat().st_uid!=uid or hashlib.sha256(p.read_bytes()).hexdigest()!=digest:raise ValueError('Read-only module identity differs')
import sys
sys.path.insert(0,str(control))
from ptcg_lab.server_workspace import owned_root,inside,logical_bytes
from ptcg_lab import systemd_job
from ptcg_lab.resource_profile import verify_actual_machine
root=owned_root(root,P['project_id']);old=owned_root('/srv/storage1/project_user/ptcg-hybrid-v3',P['project_id'])
boot=pathlib.Path('/proc/sys/kernel/random/boot_id').read_text().strip();leases=[]
for lease in [P['latest'],P['parent']]:
 job=inside(root,'jobs/'+lease['run_id']);identity=inside(root,job/'identity.json')
 if json.loads(identity.read_text())!=lease['identity']:raise ValueError('Stored lease identity changed')
 props=systemd_job.inspect_service(lease['unit'])
 same=systemd_job.terminal(props) and systemd_job.identity(props,boot)==lease['identity']
 if not same or props.get('ControlGroup')!='':raise ValueError('Prior invocation not terminal and empty')
 leases.append({'run_id':lease['run_id'],'unit':lease['unit'],'identity':lease['identity'],'terminal_same_invocation':same,'service_properties':props})
env=systemd_job.user_manager_environment()
units=subprocess.run(['systemctl','--user','list-units','--all','--type=service','--no-pager','--output=json'],capture_output=True,text=True,check=True,timeout=12,env=env)
own=[x for x in json.loads(units.stdout) if x['unit'].startswith('ptcg-hybrid-')]
active=[x for x in own if x.get('active') in ['active','activating','reloading','deactivating'] and x.get('sub')!='exited']
if active:raise ValueError('Active own service exists: '+str(active))
machine=verify_actual_machine(P['profile'])
runtime_env={**os.environ,'CUDA_VISIBLE_DEVICES':'','OMP_NUM_THREADS':'1','MKL_NUM_THREADS':'1','PYTHONNOUSERSITE':'1'}
runtime=subprocess.run([str(root/'.venv/bin/python'),'-B','-c','import sys,json,torch,numpy,psutil;print(json.dumps(dict(python=sys.version,executable=sys.executable,prefix=sys.prefix,torch=torch.__version__,numpy=numpy.__version__,psutil=psutil.__version__,visible_GPU_count=torch.cuda.device_count())))'],capture_output=True,text=True,check=True,timeout=25,env=runtime_env)
runtime=json.loads(runtime.stdout)
if runtime['prefix']!=str(root/'.venv') or runtime['visible_GPU_count']!=0:raise ValueError('Current private CPU runtime differs')
mem={k:int(v.split()[0])*1024 for k,v in (line.split(':',1) for line in pathlib.Path('/proc/meminfo').read_text().splitlines()) if k in ['MemTotal','MemAvailable']}
cpu=pathlib.Path('/proc/stat').read_text().splitlines()[0].split()[1:];a=list(map(int,cpu));time.sleep(.5);b=list(map(int,pathlib.Path('/proc/stat').read_text().splitlines()[0].split()[1:]));dt=sum(b)-sum(a);idle=((b[3]+b[4])-(a[3]+a[4]))/dt if dt else None
gpu=subprocess.run(['nvidia-smi','--query-gpu=index,uuid,memory.total,memory.used,utilization.gpu','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True,timeout=12).stdout.splitlines()
scan=time.monotonic();used=logical_bytes(root);retained=logical_bytes(old);scan_seconds=time.monotonic()-scan;free=shutil.disk_usage(root).free
growth=P['spec']['forecast_growth_bytes'];capacity_ok=used+retained+growth+256*2**20<=80*2**30 and free-growth>=20*2**30
if not capacity_ok:raise ValueError('Actual current project capacity insufficient')
refs=[{'source_path':P['spec']['full_parent_path'],'sha256':P['spec']['full_parent_sha256'],'bytes':P['spec']['full_parent_bytes']}]+P['spec']['required_references']
observed=[]
for ref in refs:
 p=inside(root,ref['source_path']);item={'path':ref['source_path'],'expected_sha256':ref['sha256'],'expected_bytes':ref['bytes'],'exists':p.is_file()}
 if item['exists']:
  s=p.stat();item.update(bytes=s.st_size,identity=[s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns,s.st_uid]);item['size_matches']=s.st_size==ref['bytes']
 observed.append(item)
mounts=subprocess.run(['findmnt','-T',str(root),'-J','-o','TARGET,SOURCE,FSTYPE,OPTIONS'],capture_output=True,text=True,check=True,timeout=10)
print(json.dumps({'at_unix':time.time(),'read_only':True,'server_mutations':0,'uid':uid,'root':str(root),'HDD1_read_only_source':str(old),'root_mode':oct(root.stat().st_mode&0o777),
 'host_boot_id':boot,'leases':leases,'active_own_services':active,'machine':machine,'current_private_CPU_runtime':runtime,'memory':mem,'CPU_idle_fraction':idle,'load_average':list(os.getloadavg()),'GPU_observation':gpu,
 'workspace_bytes':used,'retained_HDD1_bytes':retained,'total_project_bytes':used+retained,'free_bytes':free,'capacity_ok':capacity_ok,'capacity_scan_seconds':scan_seconds,
 'mount':json.loads(mounts.stdout),'parent_reference_presence':observed,'full_parent_content_hashes_reused_not_reread':True,'probe_seconds':time.monotonic()-started}))
'''
started=time.monotonic()
r=subprocess.run(ssh_command(c),input=code,capture_output=True,text=True,encoding='utf-8',timeout=90)
elapsed=time.monotonic()-started
if r.returncode:
    atomic_json(OUT/'read-only-probe-failure.json',{'at':utcnow(),'seconds':elapsed,'exit_code':r.returncode,'stderr':r.stderr[-3000:]})
    raise RuntimeError(r.stderr[-1200:])
actual=json.loads(r.stdout);atomic_json(OUT/'server-read-only-probe.json',{'at':utcnow(),'controller_wall_seconds':elapsed,**actual})
print(json.dumps({'probe_seconds':actual['probe_seconds'],'capacity_scan_seconds':actual['capacity_scan_seconds'],
    'total_project_GiB':actual['total_project_bytes']/2**30,'physical_free_GiB':actual['free_bytes']/2**30,
    'active_own_services':actual['active_own_services'],'CPU_idle_fraction':actual['CPU_idle_fraction'],
    'available_RAM_GiB':actual['memory']['MemAvailable']/2**30,
    'missing_or_size_mismatched_references':[x for x in actual['parent_reference_presence'] if not x['exists'] or not x.get('size_matches')],
    'GPU_observation':actual['GPU_observation'],'prior_invocations_terminal':all(x['terminal_same_invocation'] for x in actual['leases'])}))
