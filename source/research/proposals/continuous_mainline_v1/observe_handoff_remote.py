"""One bounded, read-only observation of the already authorized project."""
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from ptcg_lab.server_boundary_audit import ssh_command

CODE = r'''
import os,json,pathlib,shutil,subprocess,time
uid=os.getuid();root=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3');old=pathlib.Path('/srv/storage1/project_user/ptcg-hybrid-v3');out=[]
for p in [root,old]:
 st=p.lstat();assert not p.is_symlink() and p.resolve()==p and st.st_uid==uid
 marker=p/'.ptcg-owner.json';assert not marker.is_symlink() and marker.stat().st_uid==uid
 value=json.loads(marker.read_text());assert value['project_id']=='00000000-0000-0000-0000-4000ec5b6d9f'
 total=sum((pathlib.Path(d)/n).lstat().st_size for d,dirs,files in os.walk(p,followlinks=False) for n in files)
 out.append({'root':str(p),'uid':uid,'logical_bytes':total,'free_bytes':shutil.disk_usage(p).free,'marker':value})
env=dict(os.environ,XDG_RUNTIME_DIR='/run/user/'+str(uid),DBUS_SESSION_BUS_ADDRESS='unix:path=/run/user/'+str(uid)+'/bus')
unit='ptcg-hybrid-trial-2063d8-57.service'
r=subprocess.run(['systemctl','--user','show',unit,'--property=InvocationID,ExecMainStatus,ExecMainPID,SubState,ActiveState,ControlGroup'],env=env,capture_output=True,text=True,check=True,timeout=10)
procs=[]
for p in pathlib.Path('/proc').iterdir():
 if not p.name.isdigit():continue
 try:
  if p.stat().st_uid!=uid:continue
  cmd=(p/'cmdline').read_bytes().replace(b'\0',b' ').decode(errors='replace')
  if str(root) in cmd and any(x in cmd for x in ['training_worker.py','server_trial_worker','ptcg_lab.train_ppo']):procs.append({'pid':int(p.name),'project_training_process':True})
 except (OSError,PermissionError):pass
gpu=subprocess.run(['nvidia-smi','--query-gpu=index,uuid,memory.used,utilization.gpu','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True,timeout=10).stdout
print(json.dumps({'at_unix':time.time(),'read_only':True,'roots':out,'combined_logical_bytes':sum(x['logical_bytes'] for x in out),'last_unit':unit,'service_properties':r.stdout,'project_training_processes':procs,'authorized_GPU_rows':[line for line in gpu.splitlines() if line.split(',')[0].strip() in ['4','5','6','7']]}))
'''

config = json.loads((ROOT/'configs/hdd2-cold-migration.json').read_bytes())
result = subprocess.run(ssh_command(config), input=CODE, text=True,
                        capture_output=True, timeout=55)
if result.returncode:
    raise RuntimeError(result.stderr[-600:])
record = json.loads(result.stdout)
destination = Path(__file__).with_name('HANDOFF_REMOTE_READONLY_20261027.json')
with destination.open('x', encoding='utf-8') as stream:
    json.dump(record, stream, ensure_ascii=False, indent=2)
    stream.write('\n')
print(json.dumps(record, ensure_ascii=False, indent=2))
