"""Read only the positively identified TR12 job's progress, bounded logs and PIDs."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
p=argparse.ArgumentParser();p.add_argument('--run',required=True);a=p.parse_args()
r=ROOT/'runs'/a.run;assert r.resolve().parent==ROOT/'runs'
c=read_json(r/'config.json');assert c['forward_phase']=='TR12'
lease=read_json(r/'remote-job.json');params={'root':c['server_project_root'],'run':r.name,'identity':lease['identity'],
    'manifest_sha':sha256(r/'remote-training-manifest.json')}
code='P='+repr(params)+r'''
import os,pathlib,json,hashlib,sys
root=pathlib.Path(P['root']);job=root/'jobs'/P['run'];uid=os.getuid()
assert str(root)=='/srv/storage2/project_user/ptcg-hybrid-v3'
for path in [root,root/'jobs',job]:assert not path.is_symlink() and path.resolve()==path and path.stat().st_uid==uid
assert json.loads((job/'identity.json').read_text())==P['identity']
assert hashlib.sha256((job/'training-manifest.raw.json').read_bytes()).hexdigest()==P['manifest_sha']
sys.path.insert(0,str(job/'control'))
from ptcg_lab.systemd_job import inspect_service,identity
props=inspect_service(P['identity']['unit']);boot=pathlib.Path('/proc/sys/kernel/random/boot_id').read_text().strip()
assert identity(props,boot)==P['identity']
result={'service':props,'files':{}}
for name in ['progress.json','resource-control.json','derived-gpu-bootstrap.json','derived-gpu-restore.json','logs/payload.log']:
 path=job/name
 if path.exists():
  assert not path.is_symlink() and path.stat().st_uid==uid and job in path.resolve().parents
  with path.open('rb') as f:f.seek(max(0,path.stat().st_size-2400));result['files'][name]=f.read().decode('utf-8',errors='replace')
group=props.get('ControlGroup')
if group:
 result['own_processes']=[]
 for pid in (pathlib.Path('/sys/fs/cgroup')/group.lstrip('/')/'cgroup.procs').read_text().split():
  proc=pathlib.Path('/proc')/pid
  if not proc.exists():continue
  assert proc.stat().st_uid==uid
  owned_files=[]
  for descriptor in list((proc/'fd').iterdir())[:40]:
   try:
    target=os.readlink(descriptor)
    if target.startswith(str(job)+'/'):
     position=next((line.split(':',1)[1].strip() for line in (proc/'fdinfo'/descriptor.name).read_text().splitlines() if line.startswith('pos:')),None)
     owned_files.append({'path':target,'position':position})
   except (FileNotFoundError,PermissionError,ProcessLookupError):pass
  result['own_processes'].append({'pid':pid,'wchan':(proc/'wchan').read_text(),'command':(proc/'cmdline').read_bytes().replace(b'\0',b' ').decode(errors='replace'),'owned_open_files':owned_files})
print(json.dumps(result))
'''
actual=subprocess.run(ssh_command(c),input=code,capture_output=True,text=True,encoding='utf-8',timeout=45)
if actual.returncode:raise RuntimeError(actual.stderr[-1000:])
report={'at':utcnow(),'read_only':True,'run_id':r.name,**json.loads(actual.stdout)}
stamp=report['at'].replace(':','').replace('.','').replace('+','')
out=ROOT/'research/autonomy/engineering'/f'TR12-live-{stamp}.json';atomic_json(out,report)
print(json.dumps(report,ensure_ascii=False))
