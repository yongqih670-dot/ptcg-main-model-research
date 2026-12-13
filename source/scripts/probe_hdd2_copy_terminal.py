import json,subprocess,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
root=Path(__file__).resolve().parents[1];c=read_json(root/'configs/hdd2-cold-migration.json')
code=r'''
import os,json,pathlib,subprocess
u='ptcg-hybrid-migrate-7d098a-48.service';uid=os.getuid()
env=dict(os.environ,XDG_RUNTIME_DIR='/run/user/'+str(uid),DBUS_SESSION_BUS_ADDRESS='unix:path=/run/user/'+str(uid)+'/bus')
commands=[['systemctl','--user','show',u,'--no-pager'],['journalctl','--user','-u',u,'-n','15','--no-pager','-o','json'],['systemctl','--user','list-units','ptcg-hybrid-*','--all','--no-legend','--no-pager']]
out=[]
for cmd in commands:
 r=subprocess.run(cmd,env=env,text=True,capture_output=True,timeout=10);out.append({'command':cmd,'code':r.returncode,'stdout':r.stdout[:40000],'stderr':r.stderr[:2000]})
print(json.dumps({'uid':uid,'boot_id':pathlib.Path('/proc/sys/kernel/random/boot_id').read_text().strip(),'observations':out}))
'''
r=subprocess.run(ssh_command(c),input=code,text=True,capture_output=True,timeout=40)
if r.returncode:raise RuntimeError(r.stderr[-600:])
d={'at':utcnow(),'read_only':True,**json.loads(r.stdout)};p=root/'research/autonomy/engineering/hdd2-copy-service-terminal-inspection-20261027.json'
if p.exists():raise RuntimeError('Existing inspection immutable')
atomic_json(p,d)
for row in d['observations']:
 if row['command'][0]=='systemctl':print({'command':row['command'],'code':row['code'],'stdout':row['stdout'],'stderr':row['stderr']})
 else:print({'journal_lines':len(row['stdout'].splitlines()),'journal_stderr':row['stderr']})
