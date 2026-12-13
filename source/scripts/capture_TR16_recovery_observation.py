"""Read-only, identity-bound live evidence capture for TR16 raw005."""
import base64
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ptcg_lab.io import atomic_json, read_json, utcnow
from ptcg_lab.server_boundary_audit import ssh_command

RUN_ID = '20261103T060326Z_tr16-s005_36d454'
run = ROOT / 'runs' / RUN_ID
config = read_json(run / 'config.json')
lease = read_json(run / 'remote-job.json')
manifest = run / 'remote-training-manifest.json'
params = {'run_id': RUN_ID, 'identity': lease['identity'], 'epoch': lease['lease_epoch'],
          'manifest_sha256': hashlib.sha256(manifest.read_bytes()).hexdigest()}
code = r'''
import base64,hashlib,json,os,subprocess,time
from pathlib import Path
p=json.loads(PARAMS)
root=Path('/srv/storage2/project_user/ptcg-hybrid-v3')
job=root/'jobs'/p['run_id']
assert root.resolve()==root and job.resolve()==job
assert job.stat().st_uid==os.getuid()==1005
def read(name):
 path=job/name
 if not path.exists():return None
 assert path.resolve()==path and path.is_file() and path.stat().st_uid==1005
 assert path.stat().st_size<=1024*1024
 raw=path.read_bytes()
 assert len(raw)<=1024*1024
 return {'relative_path':name,'sha256':hashlib.sha256(raw).hexdigest(),
         'bytes':len(raw),'base64':base64.b64encode(raw).decode(),'value':json.loads(raw)}
identity=read('identity.json');ticket=read('ticket.json');manifest=read('training-manifest.raw.json')
assert identity['value']==p['identity']
assert ticket['value']['run_id']==p['run_id'] and ticket['value']['lease_epoch']==p['epoch']
assert manifest['sha256']==p['manifest_sha256']
assert Path('/proc/sys/kernel/random/boot_id').read_text().strip()==p['identity']['host_boot_id']
raw_service=subprocess.run(['systemctl','--user','show',ticket['value']['unit'],
 '--property=ActiveState,SubState,InvocationID,ExecMainStartTimestampMonotonic,ControlGroup'],
 capture_output=True,text=True,check=True,timeout=10).stdout
service=dict(line.split('=',1) for line in raw_service.splitlines() if '=' in line)
assert service['InvocationID']==p['identity']['invocation_id']
assert service['ExecMainStartTimestampMonotonic']==p['identity']['start_monotonic']
names=['latest-exact-GPU-restore.json','complete-inherited-state-restore.json',
 'selfplay-snapshot-audit.json','progress.json','inflight.json','active-clock-server.json','failure.json',
 'recovery-v2.json','series/003087.json','series/003088.json']
files={name:read(name) for name in names}
clock=files.get('active-clock-server.json')
print(json.dumps({'run_id':p['run_id'],'lease_epoch':p['epoch'],
 'identity':p['identity'],'manifest_sha256':manifest['sha256'],
 'service':service,'files':files,'clock_age_seconds':time.monotonic()-clock['value']['observed_monotonic'] if clock else None}))
'''.replace('PARAMS', repr(json.dumps(params)))
response = subprocess.run(ssh_command(config), input=code, text=True, capture_output=True,
                          timeout=45, check=True)
value = json.loads(response.stdout)
for record in value['files'].values():
    if record is None:
        continue
    raw = base64.b64decode(record['base64'], validate=True)
    assert len(raw) == record['bytes'] and hashlib.sha256(raw).hexdigest() == record['sha256']
    assert json.loads(raw) == record['value']
value['observed_at'] = utcnow()
directory = ROOT / 'research/autonomy/activations/TR16-volume-600000-20261102/confirmed-revision-20261103/dependency-repair'
name = 'LIVE_EVIDENCE_' + value['observed_at'].replace(':', '').replace('-', '').replace('.', '_') + '.json'
path = directory / name
assert not path.exists()
atomic_json(path, value)
print(json.dumps({'path':str(path.relative_to(ROOT)), 'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
 'run_id':RUN_ID,'service':value['service'],
 'records':{k:v['value'] for k,v in value['files'].items() if v is not None and k!='recovery-v2.json' and not k.startswith('series/')},
 'new_complete_series_files':[k for k,v in value['files'].items() if v is not None and k.startswith('series/')],
 'recovery_point_generations':[x['generation'] for x in value['files']['recovery-v2.json']['value']['points']] if value['files'].get('recovery-v2.json') else [],
 'clock_age_seconds':value['clock_age_seconds']},ensure_ascii=False))
