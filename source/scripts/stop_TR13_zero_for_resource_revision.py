"""Cooperatively close only the exact old-rule zero-update service."""
import json
from pathlib import Path
import re
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,utcnow
from ptcg_lab.server_boundary_audit import ssh_command

rid=sys.argv[1]
if not re.fullmatch(r'[A-Za-z0-9_-]{12,110}',rid):raise ValueError('Run scope differs')
run=ROOT/'runs'/rid;config=read_json(run/'config.json');lease=read_json(run/'remote-job.json')
if not config.get('engineering_only') or not config.get('parent_acceptance_only') or not config.get('no_training_updates'):
    raise ValueError('This helper cannot stop scientific training')
code="""import json,os,re,subprocess,uuid
from pathlib import Path
os.umask(0o077)
root=Path('/srv/storage2/project_user/ptcg-hybrid-v3');p=root/'jobs'/RUN
assert root.resolve()==root and p.resolve()==p and p.stat().st_uid==os.getuid()==1005
assert json.loads((p/'identity.json').read_text())==IDENTITY
assert Path('/proc/sys/kernel/random/boot_id').read_text().strip()==IDENTITY['host_boot_id']
t=json.loads((p/'ticket.json').read_text());m=json.loads((p/'training-manifest.raw.json').read_text());c=json.loads((p/'payload-config.json').read_text())
assert t['run_id']==RUN and t['lease_epoch']==EPOCH and m['engineering_only'] is True and m['parent_acceptance_only'] is True
assert c['volume_parent_acceptance_only'] is True and not (p/'engine.log').exists() and not (p/'model.pt').exists()
assert re.fullmatch(r'ptcg-hybrid-trial-[a-f0-9]{6}-[0-9]+\\.service',t['unit'])
raw=subprocess.run(['systemctl','--user','show',t['unit'],'--property=InvocationID,ExecMainStartTimestampMonotonic,ActiveState,SubState,ControlGroup'],capture_output=True,text=True,check=True,timeout=15).stdout
props=dict(line.split('=',1) for line in raw.splitlines() if '=' in line)
assert props['InvocationID']==IDENTITY['invocation_id'] and props['ExecMainStartTimestampMonotonic']==IDENTITY['start_monotonic']
assert props['ActiveState']=='active' and props['ControlGroup']
path=p/'manual-training-control.json';old=json.loads(path.read_text()) if path.exists() else None
if old:assert old['run_id']==RUN and old['lease_epoch']==EPOCH
row={'run_id':RUN,'lease_epoch':EPOCH,'sequence':old['sequence']+1 if old else 0,'command':'stop',
 'reason':'Close zero-update old-rule acceptance after new direct user capacity-sharing authorization; preserve full state and costs.'}
tmp=path.with_name(path.name+'.'+uuid.uuid4().hex+'.partial')
with tmp.open('x') as f:json.dump(row,f);f.flush();os.fsync(f.fileno())
os.replace(tmp,path)
print(json.dumps({'control':row,'verified_original_service_properties':props,'zero_update_scope_verified':True}))
""".replace('RUN',repr(rid)).replace('IDENTITY',repr(lease['identity'])).replace('EPOCH',repr(lease['lease_epoch']))
result=subprocess.run(ssh_command(config),input=code,text=True,capture_output=True,check=True,timeout=45)
proof=json.loads(result.stdout);proof['at']=utcnow();proof['new_resource_authority']='research/autonomy/authorizations/TR13-shared-capacity-continue-20261030.json'
atomic_json(run/'resource-revision-cooperative-close.json',proof)
print(json.dumps({'run_id':rid,'owned_zero_update_cooperative_stop_requested':True,'no_foreign_process_touched':True}))
