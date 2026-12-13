"""Identity-bound freeze/thaw/stop of the already active experiment only."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
parser=argparse.ArgumentParser();parser.add_argument('action',choices=['freeze','thaw','checkpoint-stop','stop']);args=parser.parse_args()
root=Path(__file__).resolve().parents[1];state=read_json(root/'research/autonomy/state.json');rid=state['active_run_id']
run=root/'runs'/rid;config=read_json(run/'config.json');lease=read_json(run/'remote-job.json')
def preserve(path):
    if not path.exists():return
    data=path.read_bytes();digest=hashlib.sha256(data).hexdigest();history=run/'control-history'
    history.mkdir(exist_ok=True);target=history/(path.stem+'.'+digest+'.json')
    if target.exists():
        if sha256(target)!=digest:raise ValueError('Control history conflicts')
        return
    with target.open('xb') as stream:stream.write(data);stream.flush();os.fsync(stream.fileno())
for filename in ['control-'+args.action+'-intent.json','control-'+args.action+'-result.json']:preserve(run/filename)
params={'run_id':rid,'manifest_sha256':sha256(run/'remote-training-manifest.json'),
    'identity':lease['identity'],'action':args.action,'systemd_source_sha256':read_json(run/'remote-source.json')['ptcg_lab/systemd_job.py']}
atomic_json(run/('control-'+args.action+'-intent.json'),{'at':utcnow(),**params})
preserve(run/('control-'+args.action+'-intent.json'))
code='P='+repr(params)+r'''
import pathlib,os,json,hashlib,sys,subprocess
root=pathlib.Path('/srv/storage1/project_user/ptcg-hybrid-v3');job=root/'jobs'/P['run_id']
for path in [root,root/'jobs',job]:
 if path.is_symlink() or path.resolve()!=path or path.stat().st_uid!=os.getuid():raise ValueError('Unowned or linked job')
if hashlib.sha256((job/'training-manifest.raw.json').read_bytes()).hexdigest()!=P['manifest_sha256'] or json.loads((job/'identity.json').read_text())!=P['identity']:raise ValueError('Owned job identity changed')
module=job/'control/ptcg_lab/systemd_job.py'
if module.is_symlink() or module.stat().st_uid!=os.getuid() or hashlib.sha256(module.read_bytes()).hexdigest()!=P['systemd_source_sha256']:raise ValueError('Frozen service controller changed')
sys.path.insert(0,str(job/'control'))
from ptcg_lab.systemd_job import freeze_verified,stop_verified,inspect_service,identity,user_manager_environment,terminal
current=inspect_service(P['identity']['unit']);boot=pathlib.Path('/proc/sys/kernel/random/boot_id').read_text().strip()
if identity(current,boot)!=P['identity'] or terminal(current):raise ValueError('Owned service is terminal or its identity changed; no control action applied')
cooperative=json.loads((job/'training-manifest.raw.json').read_text()).get('cooperative_resource_control') is True
if P['action']=='thaw':
 props=inspect_service(P['identity']['unit']);boot=pathlib.Path('/proc/sys/kernel/random/boot_id').read_text().strip()
 if identity(props,boot)!=P['identity']:raise ValueError('Service changed before GPU resume admission')
 ticket=json.loads((job/'ticket.json').read_text());uuid=ticket['gpu_uuid']
 group=pathlib.Path('/sys/fs/cgroup')/props['ControlGroup'].lstrip('/')
 events=dict(line.split() for line in (group/'cgroup.events').read_text().splitlines())
 if not cooperative and events.get('frozen')!='1':raise ValueError('Resume requires this exact owned job to be frozen')
 own={int(x) for x in (group/'cgroup.procs').read_text().split()};own_memory=0
 raw=subprocess.run(['nvidia-smi','--query-compute-apps=gpu_uuid,pid,used_memory','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True,timeout=8).stdout
 for line in raw.splitlines():
  row=[x.strip() for x in line.split(',')]
  if len(row)!=3:raise ValueError('GPU compute observation malformed')
  if row[0]!=uuid:continue
  if int(row[1]) not in own:raise ValueError('External compute process remains on selected GPU; refuse thaw')
  if not row[2].isdigit():raise ValueError('Own GPU memory observation unavailable')
  own_memory+=int(row[2])
 raw=subprocess.run(['nvidia-smi','-i',uuid,'--query-gpu=memory.used,utilization.gpu','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True,timeout=8).stdout
 used,util=[int(x.strip()) for x in raw.strip().split(',')]
 if used-own_memory>64 or util>1:raise ValueError('Selected GPU is not idle apart from this frozen job context')
if P['action']=='checkpoint-stop' and not cooperative:raise ValueError('Checkpoint stop requires a cooperative training writer')
if cooperative and P['action'] in ('freeze','thaw','checkpoint-stop'):
 props=inspect_service(P['identity']['unit']);boot=pathlib.Path('/proc/sys/kernel/random/boot_id').read_text().strip()
 if identity(props,boot)!=P['identity']:raise ValueError('Cooperative control service identity changed')
 path=job/'manual-training-control.json'
 if path.is_symlink() or path.exists() and (path.stat().st_uid!=os.getuid() or path.stat().st_size>4096):raise ValueError('Manual control ownership/envelope differs')
 old=json.loads(path.read_text()) if path.exists() else None;ticket=json.loads((job/'ticket.json').read_text())
 if old and (old['run_id'],old['lease_epoch'])!=(P['run_id'],ticket['lease_epoch']):raise ValueError('Manual control belongs to another lease')
 command={'freeze':'pause','thaw':'run','checkpoint-stop':'stop'}[P['action']]
 row={'run_id':P['run_id'],'lease_epoch':ticket['lease_epoch'],'sequence':old['sequence']+1 if old else 0,
      'command':command,'reason':'Identity-verified single-Goal manual '+command+' request'}
 temporary=path.with_name(path.name+'.'+str(os.getpid())+'.tmp')
 with temporary.open('x') as out:json.dump(row,out);out.flush();os.fsync(out.fileno())
 temporary.replace(path)
 result={'operation':'cooperative_'+command+'_requested','command_requested':command,'identity':P['identity'],
         'process_group_not_frozen':True,'actual_yield_must_be_confirmed_from_progress':True}
else:result=stop_verified(P['identity']) if P['action']=='stop' else freeze_verified(P['identity'],P['action']=='freeze')
print(json.dumps({'action':P['action'],'identity':P['identity'],'result':result}))
'''
result=subprocess.run(ssh_command(config),input=code,text=True,capture_output=True,timeout=65)
if result.returncode:
    error_path=run/('control-'+args.action+'-error.json');preserve(error_path)
    atomic_json(error_path,{'at':utcnow(),'run_id':rid,'action':args.action,'identity':lease['identity'],
        'control_action_not_claimed_applied':True,'error':result.stderr[-600:]});preserve(error_path)
    raise RuntimeError('Owned service control failed: '+result.stderr[-600:])
record={'at':utcnow(),'run_id':rid,**json.loads(result.stdout)}
atomic_json(run/('control-'+args.action+'-result.json'),record)
preserve(run/('control-'+args.action+'-result.json'))
print({'run_id':rid,'action':args.action,'identity_verified':True,'result':record['result'].get('command_requested',record['result'].get('kernel_frozen',record['result'].get('ActiveState')))})
