"""Read-only owned-root, terminal lease, capacity and authorized GPU snapshot."""
from pathlib import Path
import json,subprocess,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
cfg=read_json(ROOT/'runs/20261104T053354Z_tr16-s008_3c5203/config.json')
code=r'''
import json,os,subprocess,shutil,signal
from pathlib import Path
signal.alarm(50)
root=Path('/srv/storage2/project_user/ptcg-hybrid-v3');old=Path('/srv/storage1/project_user/ptcg-hybrid-v3')
for path in (root,old):assert path.resolve()==path and path.stat().st_uid==os.getuid()==1005
owner=json.loads((root/'.ptcg-owner.json').read_text());assert owner=={'project_id':'00000000-0000-0000-0000-4000ec5b6d9f','uid':1005,'root':str(root)}
profile=json.loads((root/'.ptcg-storage.json').read_text());assert profile['hard_max_bytes']==240*2**30 and profile['warning_bytes']==200*2**30
lease=json.loads((root/'control/lease.json').read_text());job=root/'jobs'/lease['run_id'];identity=json.loads((job/'identity.json').read_text())
props=dict(line.split('=',1) for line in subprocess.run(['systemctl','--user','show',lease['unit'],
 '--property=LoadState,ActiveState,SubState,ControlGroup,InvocationID,ExecMainStartTimestampMonotonic'],capture_output=True,text=True,check=True,timeout=10).stdout.splitlines() if '=' in line)
if props['LoadState']=='not-found':
 import sys,time;sys.path.insert(0,str(job/'control'))
 from ptcg_lab.terminal_journal import read_journal,journal_terminal
 journal_terminal(read_journal(identity),identity,1005,time.time())
else:assert props['InvocationID']==identity['invocation_id'] and props['ExecMainStartTimestampMonotonic']==identity['start_monotonic']
assert props['ActiveState'] in ('failed','inactive') or props['ActiveState']=='active' and props['SubState']=='exited'
assert not props['ControlGroup']
def size(path):return sum((Path(directory)/name).lstat().st_size for directory,_,names in os.walk(path,followlinks=False) for name in names)
gpu=subprocess.run(['nvidia-smi','-i','4,5,6,7','--query-gpu=index,uuid,name,memory.total,memory.free,utilization.gpu','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True,timeout=10).stdout
processes=subprocess.run(['nvidia-smi','--query-compute-apps=gpu_uuid,pid,used_gpu_memory','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True,timeout=10).stdout
print(json.dumps({'owner':owner,'storage_profile':profile,'lease':lease,'terminal_identity':identity,'terminal_properties':props,
 'project_logical_bytes':{str(root):size(root),str(old):size(old)},'physical_free_bytes':shutil.disk_usage(root).free,
 'authorized_GPU_snapshot':gpu,'background_compute_snapshot':processes,'host_load':os.getloadavg(),
 'logical_CPU':os.cpu_count(),'server_mount':subprocess.run(['findmnt','-T',str(root),'-no','SOURCE,TARGET,FSTYPE'],capture_output=True,text=True,check=True,timeout=10).stdout}))
'''
x=subprocess.run(ssh_command(cfg),input=code,text=True,capture_output=True,timeout=60)
if x.returncode:raise RuntimeError(x.stderr[-1200:])
value=json.loads(x.stdout);value['at']=utcnow()
dest=ROOT/'research/autonomy/activations/TR18-tactical-D0D1-20261106';path=dest/'INITIAL_SERVER_RESOURCE_OBSERVATION.json';assert not path.exists()
atomic_json(path,value)
print(json.dumps({'at':value['at'],'server_logical_GiB':sum(value['project_logical_bytes'].values())/2**30,
 'physical_free_GiB':value['physical_free_bytes']/2**30,'previous_lease_terminal':True,
 'authorized_GPU_snapshot':value['authorized_GPU_snapshot'],'host_load':value['host_load']},ensure_ascii=False))
