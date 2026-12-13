"""Metadata-only current quota and obsolete engineering tensor candidates."""
from pathlib import Path
import json,subprocess,sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import atomic_json,read_json,utcnow
from ptcg_lab.server_boundary_audit import ssh_command

root=Path(__file__).resolve().parents[1]
code=r'''
import pathlib,os,json,shutil,stat
r=pathlib.Path('/srv/storage1/project_user/ptcg-hybrid-v3');uid=os.getuid()
if r.is_symlink() or r.resolve()!=r or r.stat().st_uid!=uid or r.stat().st_mode&0o077:raise ValueError('Private root identity differs')
marker=r/'.ptcg-owner.json'
if marker.is_symlink() or marker.stat().st_uid!=uid or json.loads(marker.read_text())!={'project_id':'00000000-0000-0000-0000-4000ec5b6d9f','uid':uid,'root':str(r)}:raise ValueError('Owner marker differs')
total=0;jobs={};candidates=[]
names={'20261025T112415Z_server-basic-emptyfix_b4d517','20261025T114247Z_server-basic-profile_afc365','20261025T113530Z_server-basic-deterministic_b6aa1f'}
names.update({'20261025T212721Z_tr07-v01_2f8e6f','20261025T233324Z_tr07-CPU-sampler-startup-repair_bb99ae'})
for directory,dirs,files in os.walk(r):
 for name in files:
  p=pathlib.Path(directory)/name;s=p.lstat()
  if stat.S_ISLNK(s.st_mode):continue
  if s.st_uid!=uid:raise ValueError('Foreign owner under experiment tree')
  if not stat.S_ISREG(s.st_mode):continue
  total+=s.st_size;parts=p.relative_to(r).parts
  if parts[0]=='jobs':jobs[parts[1]]=jobs.get(parts[1],0)+s.st_size
  if len(parts)>2 and parts[0]=='jobs' and parts[1] in names and name.endswith('.pt'):
   candidates.append({'path':p.relative_to(r).as_posix(),'bytes':s.st_size,'identity':[s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_uid],'nlink':s.st_nlink})
print(json.dumps({'read_only_metadata_only':True,'owner_uid':uid,'project_logical_bytes_all_regular_names':total,'free_bytes':shutil.disk_usage(r).free,'jobs':jobs,'old_engineering_tensor_candidates':candidates}))
'''
c=read_json(root/'configs/tr08-fresh-server.json')
v=subprocess.run(ssh_command(c),input=code,text=True,capture_output=True,timeout=45)
if v.returncode:raise RuntimeError('Read-only owned capacity probe failed: '+v.stderr[-500:])
data={'at':utcnow(),'actual':json.loads(v.stdout)}
stamp=data['at'].replace(':','').replace('-','').replace('.','').replace('+','')
path=root/f'research/autonomy/engineering/server-capacity-{stamp}.json';atomic_json(path,data)
print({'evidence':str(path),'logical_GiB':data['actual']['project_logical_bytes_all_regular_names']/2**30,'free_GiB':data['actual']['free_bytes']/2**30,'old_candidates':data['actual']['old_engineering_tensor_candidates']})
