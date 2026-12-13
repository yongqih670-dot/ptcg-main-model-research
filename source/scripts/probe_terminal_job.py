"""Read-only availability and small metadata for one known terminated job."""
import argparse
import inspect
import json
from pathlib import Path
import subprocess
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_archive import terminal_proven
from ptcg_lab.server_boundary_audit import ssh_command
parser=argparse.ArgumentParser();parser.add_argument('--run',required=True);args=parser.parse_args()
root=Path(__file__).resolve().parents[1];run=(root/'runs'/args.run).resolve()
if run.parent!=root/'runs':raise ValueError('Source escaped project')
cfg=read_json(run/'config.json');prior=read_json(run/'remote-terminal.json')
params={'run_id':run.name,'identity':prior['identity'],'prior_properties':prior['service_properties'],
    'manifest_sha256':sha256(run/'remote-training-manifest.json')}
code='P='+repr(params)+'\n'+inspect.getsource(terminal_proven)+r'''
import pathlib,os,json,subprocess,hashlib,time
root=pathlib.Path('/srv/storage1/project_user/ptcg-hybrid-v3');job=root/'jobs'/P['run_id'];uid=os.getuid()
for path in [root,root/'jobs',job]:
 if path.is_symlink() or path.resolve()!=path or path.stat().st_uid!=uid:raise ValueError('Source ownership/realpath differs')
if hashlib.sha256((job/'training-manifest.raw.json').read_bytes()).hexdigest()!=P['manifest_sha256'] or json.loads((job/'identity.json').read_text())!=P['identity']:raise ValueError('Source identity differs')
if pathlib.Path('/proc/sys/kernel/random/boot_id').read_text().strip()!=P['identity']['host_boot_id']:raise ValueError('Source boot differs')
ticket=json.loads((job/'ticket.json').read_text());unit=ticket['unit']
env=dict(os.environ,XDG_RUNTIME_DIR='/run/user/'+str(uid),DBUS_SESSION_BUS_ADDRESS='unix:path=/run/user/'+str(uid)+'/bus')
r=subprocess.run(['systemctl','--user','show',unit,'--property=LoadState','--property=InvocationID','--property=ExecMainStartTimestampMonotonic','--property=ActiveState','--property=SubState'],env=env,capture_output=True,text=True,timeout=10)
props=dict(x.split('=',1) for x in r.stdout.splitlines() if '=' in x)
allowed=terminal_proven(props,P['identity'],ticket['deadline_unix'],P['prior_properties'],time.time())
files={}
for name in ['failure.json','progress.json','continuation-inheritance.json','fixture-cache-retirement.json','transport-cache-retirement.json','checkpoint-commits/index.json']:
 path=job/name
 if path.exists():
  if path.is_symlink() or path.stat().st_uid!=uid or path.stat().st_size>65536:raise ValueError('Small metadata envelope differs')
  raw=path.read_bytes();files[name]={'sha256':hashlib.sha256(raw).hexdigest(),'data':json.loads(raw)}
print(json.dumps({'archive_terminal_admissible_now':allowed,'service_properties':props,'files':files,'server_unix':time.time(),'source_deadline_unix':ticket['deadline_unix']}))
'''
result=subprocess.run(ssh_command(cfg),input=code,text=True,capture_output=True,timeout=30)
if result.returncode:raise RuntimeError('Terminal read-only probe failed: '+result.stderr[-600:])
record={'at':utcnow(),'run_id':run.name,'read_only':True,'identity':prior['identity'],**json.loads(result.stdout)}
atomic_json(run/'terminal-metadata-observation.json',record)
print({'run_id':run.name,'archive_terminal_admissible_now':record['archive_terminal_admissible_now'],
    'service_properties':record['service_properties'],'failure':record['files'].get('failure.json',{}).get('data'),
    'recovery_generations':[r['generation'] for r in record['files'].get('checkpoint-commits/index.json',{}).get('data',{}).get('commits',[])]})
