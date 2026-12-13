"""One bounded final read-only target/GPU/storage observation."""
import argparse,json,subprocess,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
root=Path(__file__).resolve().parents[1];cfg=read_json(root/'configs/hdd2-cold-migration.json')
parser=argparse.ArgumentParser();parser.add_argument('--final',action='store_true');args=parser.parse_args()
code=r'''
import pathlib,os,json,shutil,subprocess,time
roots=['/srv/storage1/project_user/ptcg-hybrid-v3','/srv/storage2/project_user/ptcg-hybrid-v3'];uid=os.getuid();out=[]
for value in roots:
 p=pathlib.Path(value);s=p.lstat()
 if p.is_symlink() or p.resolve()!=p or s.st_uid!=uid:raise ValueError('Project root identity differs')
 marker=p/'.ptcg-owner.json'
 if marker.is_symlink() or marker.stat().st_uid!=uid:raise ValueError('Project marker identity differs')
 total=0;count=0
 for d,dirs,files in os.walk(p,followlinks=False):
  for name in dirs+files:
   f=pathlib.Path(d)/name
   if f.is_symlink() or f.is_file():total+=f.lstat().st_size;count+=1
 out.append({'root':value,'uid':s.st_uid,'mode':oct(s.st_mode&0o777),'realpath':str(p.resolve()),'dev':s.st_dev,
  'free_bytes':shutil.disk_usage(p).free,'logical_bytes':total,'file_or_symlink_count':count,'marker':json.loads(marker.read_text())})
cmds={'GPUs':['nvidia-smi','--query-gpu=index,uuid,memory.used,utilization.gpu','--format=csv,noheader,nounits'],
 'GPU_compute_apps':['nvidia-smi','--query-compute-apps=gpu_uuid,pid,used_memory','--format=csv,noheader,nounits']}
v={name:subprocess.run(cmd,capture_output=True,text=True,check=True,timeout=10).stdout for name,cmd in cmds.items()}
env=dict(os.environ,XDG_RUNTIME_DIR='/run/user/'+str(uid),DBUS_SESSION_BUS_ADDRESS='unix:path=/run/user/'+str(uid)+'/bus')
v['project_units']=subprocess.run(['systemctl','--user','list-units','ptcg-hybrid-*','--all','--no-legend','--no-pager'],env=env,capture_output=True,text=True,check=True,timeout=10).stdout
print(json.dumps({'server_unix':time.time(),'uid':uid,'roots':out,'observations':v,
 'total_retained_project_logical_bytes':sum(r['logical_bytes'] for r in out),'read_only':True}))
'''
r=subprocess.run(ssh_command(cfg),input=code,text=True,capture_output=True,timeout=45)
if r.returncode:raise RuntimeError(r.stderr[-800:])
record={'at':utcnow(),**json.loads(r.stdout)};path=root/('research/environment/hdd2-migration-final-readonly-20261027.json' if args.final else 'research/environment/hdd2-post-CPU-acceptance-readonly-20261027.json')
if path.exists():raise RuntimeError('Final observation already exists; preserve it')
atomic_json(path,record);print({'at':record['at'],'roots':record['roots'],
    'total_project_GiB':record['total_retained_project_logical_bytes']/2**30,'GPUs':record['observations']['GPUs'],
    'project_units':record['observations']['project_units'],'server_writes':False})
