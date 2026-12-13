"""Read-only current authorized GPU/capacity observation; never launches work."""
import json
from pathlib import Path
import subprocess
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import atomic_json,read_json,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
root=Path(__file__).resolve().parents[1];config=read_json(root/'configs/tr04-cuda-existing-restore.json')
state=read_json(root/'research/autonomy/state.json')
active_root=state['execution_target']['server_project_root']
if active_root not in ('/srv/storage1/project_user/ptcg-hybrid-v3','/srv/storage2/project_user/ptcg-hybrid-v3'):
    raise ValueError('Unknown active project root')
code=r'''
import os,pathlib,json,subprocess,shutil
root=pathlib.Path('/srv/storage1/project_user/ptcg-hybrid-v3')
if root.is_symlink() or root.resolve()!=root or root.stat().st_uid!=os.getuid():raise ValueError('Root ownership/realpath differs')
marker=root/'.ptcg-owner.json'
if marker.is_symlink() or marker.stat().st_uid!=os.getuid() or json.loads(marker.read_text())!={'project_id':'00000000-0000-0000-0000-4000ec5b6d9f','uid':os.getuid(),'root':str(root)}:raise ValueError('Project marker differs')
raw=subprocess.run(['nvidia-smi','--query-gpu=index,uuid,memory.used,utilization.gpu','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True,timeout=10).stdout
apps=subprocess.run(['nvidia-smi','--query-compute-apps=gpu_uuid,pid','--format=csv,noheader'],capture_output=True,text=True,check=True,timeout=10).stdout
rows=[]
for line in raw.splitlines():
    p=[x.strip() for x in line.split(',')]
    if int(p[0]) in [4,5,6,7]:rows.append({'index':int(p[0]),'uuid':p[1],'memory_used_mib':int(p[2]),'utilization_percent':int(p[3]),'has_compute_process':p[1] in apps})
selected=next((r for i in [6,7,4,5] for r in rows if r['index']==i and r['memory_used_mib']<=64 and r['utilization_percent']<=1 and not r['has_compute_process']),None)
env=dict(os.environ,XDG_RUNTIME_DIR='/run/user/'+str(os.getuid()),DBUS_SESSION_BUS_ADDRESS='unix:path=/run/user/'+str(os.getuid())+'/bus')
units=subprocess.run(['systemctl','--user','list-units','ptcg-hybrid-*','--all','--no-legend','--no-pager'],env=env,capture_output=True,text=True,check=True,timeout=10).stdout
memory=int(next(x.split()[1] for x in pathlib.Path('/proc/meminfo').read_text().splitlines() if x.startswith('MemTotal:')))*1024
print(json.dumps({'rows':rows,'selected':selected,'free_bytes':shutil.disk_usage(root).free,'owner_uid':os.getuid(),'canonical_root':str(root),'host_boot_id':pathlib.Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
 'logical_CPU':os.cpu_count(),'GPU_count':len(raw.splitlines()),'RAM_total_bytes':memory,'project_units':units,'root_mode':oct(root.stat().st_mode&0o777),'root_dev':root.stat().st_dev}))
'''
code=code.replace('/srv/storage1/project_user/ptcg-hybrid-v3',active_root)
result=subprocess.run(ssh_command(config),input=code,text=True,capture_output=True,timeout=35)
if result.returncode:raise RuntimeError('Read-only SSH probe failed: '+result.stderr[-500:])
data={'at':utcnow(),'read_only':True,'authorized_range':[4,5,6,7],**json.loads(result.stdout)}
stamp=data['at'].replace(':','').replace('-','').replace('.','').replace('+','')
history=root/'research/autonomy/engineering/gpu-probes'/('probe-'+stamp+'.json')
if history.exists():raise RuntimeError('Read-only observation history already exists')
atomic_json(history,data)
atomic_json(root/'research/autonomy/engineering/latest-gpu-probe-reference.json',{'path':history.relative_to(root).as_posix()})
print({'at':data['at'],'GPUs':data['rows'],'selected':data['selected'],'free_gib':data['free_bytes']/2**30,
       'project_units':data['project_units'],'CPU':data['logical_CPU'],'RAM_GiB':data['RAM_total_bytes']/2**30,'root':active_root})
