"""Read missing own-job metadata after exact terminal identity is established."""
import base64
import hashlib
import json
from pathlib import Path
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
from ptcg_lab.server_boundary_audit import ssh_command

rid=sys.argv[1];run=ROOT/'runs'/rid;config=read_json(run/'config.json');lease=read_json(run/'remote-job.json')
if not 12<=len(rid)<=110 or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-' for c in rid):raise ValueError('Run id escaped scope')
validate_no_unreconciled_remote(ROOT,{'remote_job':lease})
names=['metrics.json','failure.json','recovery-v2.json','payload-config.json','league.json',
       'derived-gpu-bootstrap.json','derived-gpu-restore.json','framework-v2-cadence.jsonl','progress.json','logs/payload.log']
code="""import base64,hashlib,json,os
from pathlib import Path
p=Path('/srv/storage2/project_user/ptcg-hybrid-v3/jobs')/RUN
assert p.resolve()==p and p.stat().st_uid==os.getuid()==1005
assert json.loads((p/'identity.json').read_text())==IDENTITY
out={}
for name in NAMES:
 f=p/name
 if f.exists():
  assert f.stat().st_uid==1005 and not f.is_symlink() and f.stat().st_size<=2**20
  data=f.read_bytes();out[name]={'base64':base64.b64encode(data).decode(),'sha256':hashlib.sha256(data).hexdigest()}
print(json.dumps(out))
""".replace('RUN',repr(rid)).replace('IDENTITY',repr(lease['identity'])).replace('NAMES',repr(names))
result=subprocess.run(ssh_command(config),input=code,text=True,capture_output=True,check=True,timeout=60)
received=json.loads(result.stdout);records={}
for name,item in received.items():
    data=base64.b64decode(item['base64'],validate=True)
    if hashlib.sha256(data).hexdigest()!=item['sha256']:raise ValueError('Metadata transport digest differs')
    path=run/'remote-results'/name;path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists() and path.read_bytes()!=data:raise ValueError('Refuse to overwrite different evidence')
    if not path.exists():path.write_bytes(data)
    records[name]=item['sha256']
atomic_json(run/'terminal-metadata-capture.json',{'at':utcnow(),'identity':lease['identity'],'files':records,'read_only_server':True})
print(json.dumps({'run_id':rid,'files':list(records)}))
