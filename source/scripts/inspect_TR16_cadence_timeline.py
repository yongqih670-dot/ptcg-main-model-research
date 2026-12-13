"""Read-only file timestamps and phase evidence after raw008 terminal."""
from pathlib import Path
import base64,json,subprocess,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
rid='20261104T053354Z_tr16-s008_3c5203';r=ROOT/'runs'/rid;cfg=read_json(r/'config.json');lease=read_json(r/'remote-job.json')
code=r'''
import json,os,hashlib,base64
from pathlib import Path
p=json.loads(PARAMS);j=Path('/srv/storage2/project_user/ptcg-hybrid-v3/jobs')/p['run_id']
assert j.resolve()==j and j.stat().st_uid==os.getuid()==1005
assert json.loads((j/'identity.json').read_text())==p['identity']
out={'run_id':p['run_id'],'files':{},'outbox':[]}
for name in ['phase-timing-train.json','engine.log','engine-manifest.json','shared-capacity-CPU-changes.jsonl','resource-training-control.json']:
 path=j/name
 if not path.exists():continue
 assert path.resolve()==path and path.stat().st_uid==1005 and path.stat().st_size<2**21
 raw=path.read_bytes();s=path.stat();out['files'][name]={'sha256':hashlib.sha256(raw).hexdigest(),'base64':base64.b64encode(raw).decode(),'mtime_ns':s.st_mtime_ns,'ctime_ns':s.st_ctime_ns}
paths=sorted((j/'archive-outbox').glob('[0-9]'*8+'.json'));assert len(paths)<4096
for path in paths:
 assert path.resolve()==path and path.stat().st_uid==1005 and path.stat().st_size<16384
 v=json.loads(path.read_text());out['outbox'].append({'sequence':v['sequence'],'object':v['object'],'bytes':v['bytes'],'mtime_ns':path.stat().st_mtime_ns})
print(json.dumps(out))
'''.replace('PARAMS',repr(json.dumps(lease)))
x=subprocess.run(ssh_command(cfg),input=code,text=True,capture_output=True,timeout=45)
if x.returncode:raise RuntimeError('Read-only SSH failed: '+x.stderr[-1200:])
v=json.loads(x.stdout);v['at']=utcnow()
d=ROOT/'research/autonomy/activations/TR16-volume-600000-20261102/cadence-recovery-20261104';p=d/'ORIGINAL_TIMELINE_EVIDENCE.json';assert not p.exists();atomic_json(p,v)
files={name:(json.loads(base64.b64decode(row['base64'])) if name.endswith('.json') else base64.b64decode(row['base64']).decode()) for name,row in v['files'].items()}
if 'engine-manifest.json' in files:
 f=files['engine-manifest.json'];files['engine-manifest.json']={'files':f['files']}
print(json.dumps({'receipt_sha256':sha256(p),'files':files,'queue_rows':len(v['outbox']),'queue_bytes':sum(x['bytes'] for x in v['outbox']),'first_queue':v['outbox'][:2],'last_queue':v['outbox'][-3:],'engine_log_timestamp':{k:v['files']['engine.log'][k] for k in ('mtime_ns','ctime_ns')}},ensure_ascii=False))
