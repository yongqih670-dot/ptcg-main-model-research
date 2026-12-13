"""Read-only original evidence for the failed TR16 raw008 cadence."""
from pathlib import Path
import base64,json,subprocess,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
RID='20261104T053354Z_tr16-s008_3c5203'
run=ROOT/'runs'/RID;cfg=read_json(run/'config.json');lease=read_json(run/'remote-job.json')
params={'run_id':RID,'identity':lease['identity'],'epoch':lease['lease_epoch'],
 'manifest_sha256':sha256(run/'remote-training-manifest.json')}
code=r'''
from pathlib import Path
import os,json,hashlib,base64,subprocess
p=json.loads(PARAMS);root=Path('/srv/storage2/project_user/ptcg-hybrid-v3');job=root/'jobs'/p['run_id']
assert root.resolve()==root and job.resolve()==job and job.stat().st_uid==os.getuid()==1005
assert json.loads((job/'identity.json').read_text())==p['identity']
assert hashlib.sha256((job/'training-manifest.raw.json').read_bytes()).hexdigest()==p['manifest_sha256']
t=json.loads((job/'ticket.json').read_text());assert t['lease_epoch']==p['epoch']
shown=subprocess.run(['systemctl','--user','show',t['unit'],'--property=ActiveState,SubState,ControlGroup,InvocationID,ExecMainStartTimestampMonotonic,ExecMainExitTimestampMonotonic'],capture_output=True,text=True,check=True,timeout=10).stdout
props=dict(row.split('=',1) for row in shown.splitlines() if '=' in row)
assert props['InvocationID']==p['identity']['invocation_id'] and props['ExecMainStartTimestampMonotonic']==p['identity']['start_monotonic']
assert props['ActiveState']=='failed' and not props['ControlGroup']
assert Path('/proc/sys/kernel/random/boot_id').read_text().strip()==p['identity']['host_boot_id']
names=['framework-v2-cadence.jsonl','framework-v2-cadence-failure.json','recovery-v2.json','latest-exact-GPU-restore.json','complete-inherited-state-restore.json','active-clock-server.json','phase-timing.json','phase-timing-payload.json','phase-timing-native.json','phase-timing-driver.json','framework-v2-cold-recovery.json','payload-config.json','logs/payload.log','failure.json','selfplay-snapshot-audit.json']
files={}
for name in names:
 path=job/name
 if not path.exists():continue
 assert path.resolve()==path and path.is_file() and path.stat().st_uid==1005 and path.stat().st_size<2**21
 raw=path.read_bytes();files[name]={'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest(),'base64':base64.b64encode(raw).decode()}
print(json.dumps({'run_id':p['run_id'],'identity':p['identity'],'terminal_service':props,'top_files':[x.name for x in job.iterdir() if x.is_file()],'files':files}))
'''.replace('PARAMS',repr(json.dumps(params)))
x=subprocess.run(ssh_command(cfg),input=code,text=True,capture_output=True,timeout=45,check=True)
v=json.loads(x.stdout);directory=ROOT/'research/autonomy/activations/TR16-volume-600000-20261102/cadence-recovery-20261104';directory.mkdir(exist_ok=True)
v['observed_at']=utcnow();path=directory/'ORIGINAL_FAILURE_EVIDENCE.json';assert not path.exists();atomic_json(path,v)
brief={k:v[k] for k in ('run_id','terminal_service','top_files')}
for name,row in v['files'].items():
 raw=base64.b64decode(row['base64'],validate=True);assert len(raw)==row['bytes']
 import hashlib
 assert hashlib.sha256(raw).hexdigest()==row['sha256']
 if name in ('framework-v2-cadence.jsonl','framework-v2-cadence-failure.json','logs/payload.log','complete-inherited-state-restore.json','latest-exact-GPU-restore.json','active-clock-server.json'):
  brief[name]=raw.decode()
 if name=='recovery-v2.json':brief[name]=[{k:x[k] for k in ('generation','cursor','committed_at') if k in x} for x in json.loads(raw)['points']]
 if name.startswith('phase-timing'):brief[name]=json.loads(raw)
print(json.dumps({'receipt':{'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path)},'evidence':brief},ensure_ascii=False))
