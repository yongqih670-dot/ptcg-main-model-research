"""Observe only the controller-registered invocation; never signal or launch."""
from pathlib import Path
import json,subprocess,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
state=read_json(ROOT/'research/autonomy/state.json')
run_id=sys.argv[1] if len(sys.argv)>1 else state['engineering_scopes']['framework_efficiency_v2']['run_ids'][-1]
assert run_id in state['engineering_scopes']['framework_efficiency_v2']['run_ids']
run=ROOT/'runs'/run_id;c=read_json(run/'config.json');lease=read_json(run/'remote-job.json')
assert lease['identity'] is not None
sources=read_json(run/'remote-source.json')
params={'lease':lease,'module_sha256':sources['ptcg_lab/systemd_job.py'],'manifest_sha256':sha256(run/'remote-training-manifest.json')}
code='P='+repr(params)+r'''
import pathlib,os,json,sys,hashlib,time
root=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3');l=P['lease'];job=root/'jobs'/l['run_id']
for p in [root,job,job/'control/ptcg_lab/systemd_job.py']:
 if p.is_symlink() or p.resolve()!=p or p.stat().st_uid!=os.getuid():raise ValueError('Own job identity differs')
if json.loads((job/'identity.json').read_text())!=l['identity']:raise ValueError('Invocation differs')
if hashlib.sha256((job/'control/ptcg_lab/systemd_job.py').read_bytes()).hexdigest()!=P['module_sha256']:raise ValueError('Control module differs')
if hashlib.sha256((job/'training-manifest.raw.json').read_bytes()).hexdigest()!=P['manifest_sha256']:raise ValueError('Manifest differs')
sys.path.insert(0,str(job/'control'));from ptcg_lab import systemd_job
boot=pathlib.Path('/proc/sys/kernel/random/boot_id').read_text().strip();props=systemd_job.inspect_service(l['unit'])
if systemd_job.identity(props,boot)!=l['identity']:raise ValueError('Same service invocation not proven')
files={}
for name in ['framework-v2-progress.json','framework-v2-result.json','framework-v2-fresh-result.json','trial-metrics.json','failure.json','resources.json']:
 p=job/name
 if p.exists():
  if p.is_symlink() or p.stat().st_uid!=os.getuid() or p.stat().st_size>256*1024:raise ValueError('Own bounded metadata differs')
  files[name]=json.loads(p.read_text())
tail='';p=job/'logs/payload.log'
if p.exists():
 with p.open('rb') as f:f.seek(max(0,p.stat().st_size-5000));tail=f.read(5000).decode(errors='replace')
print(json.dumps({'at_unix':time.time(),'read_only':True,'run_id':l['run_id'],'terminal':systemd_job.terminal(props),
 'identity':l['identity'],'service_properties':props,'files':files,'payload_tail':tail}))
'''
started=time.monotonic();r=subprocess.run(ssh_command(c),input=code,capture_output=True,text=True,encoding='utf-8',timeout=35)
if r.returncode:raise RuntimeError(r.stderr[-1200:])
value=json.loads(r.stdout);folder=run/'controller-observations';folder.mkdir(exist_ok=True)
dest=folder/(utcnow().replace(':','').replace('.','')+'.json');atomic_json(dest,value)
print(json.dumps({'run_id':run_id,'terminal':value['terminal'],'service':{k:v for k,v in value['service_properties'].items() if k in ['ActiveState','SubState','Result','ExecMainStatus','MemoryPeak','CPUUsageNSec','ControlGroup']},
    'progress':value['files'].get('framework-v2-progress.json'),'failure':value['files'].get('failure.json'),
    'warm_complete':value['files'].get('framework-v2-result.json',{}).get('complete'),
    'cold_complete':value['files'].get('framework-v2-fresh-result.json',{}).get('complete'),
    'payload_error_tail':value['payload_tail'][-1400:] if value['terminal'] else None,'observation_seconds':time.monotonic()-started}))
