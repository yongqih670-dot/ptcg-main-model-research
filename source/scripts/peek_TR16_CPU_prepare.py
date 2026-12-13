"""Read only a few filenames in the one owned CPU staging namespace."""
from pathlib import Path
import subprocess,sys
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import read_json
from ptcg_lab.server_boundary_audit import ssh_command
code='''import os,json,time
from pathlib import Path
r=Path('/srv/storage2/project_user/ptcg-hybrid-v3/tmp');out=[]
for j in r.glob('tr16-full-CPU-prepare-*'):
 assert j.resolve()==j and j.stat().st_uid==os.getuid()==1005
 files={}
 for name in ['ticket.json','engine-manifest.json','league.json','checkpoint.pt','payload-config.json','derived-inheritance.json','checkpoint-commits/index.json']:
  p=j/name
  if p.exists():files[name]={'bytes':p.stat().st_size,'mtime_unix':p.stat().st_mtime}
 out.append({'folder':j.name,'files':files,'age_seconds':time.time()-j.stat().st_ctime})
print(json.dumps(out))
'''
x=subprocess.run(ssh_command(read_json(R/'runs/20261103T051601Z_tr16-s004_6c279c/config.json')),input=code,text=True,capture_output=True,timeout=25)
if x.returncode:raise RuntimeError(x.stderr[-1200:])
print(x.stdout)
