import pathlib,json,os,sys,subprocess,signal,shutil,time
signal.alarm(90)
root=pathlib.Path('/srv/storage4/project_user/ptcg-hybrid-v3');assert root.resolve()==root and root.stat().st_uid==os.getuid()==1005
assert json.loads((root/'.ptcg-owner.json').read_text())=={'project_id':'00000000-0000-0000-0000-4000ec5b6d9f','uid':1005,'root':str(root)}
job=root/'jobs/20261114T092759Z_pb2-offline_audit_ebdc7c';sys.path.insert(0,str(job/'control'))
from ptcg_lab.server_workspace import logical_bytes,owned_root
from ptcg_lab.storage_profile import load
profile=load(root);rows=[]
for p in [root,*map(pathlib.Path,profile['retained_roots'])]:
 owned_root(p,profile['project_id']);rows.append({'root':str(p),'logical_bytes':logical_bytes(p),'free_bytes':shutil.disk_usage(p).free})
x=subprocess.run(['systemctl','--user','show','ptcg-hybrid-prepare-cpu-ebdc7c.service','-p','LoadState','-p','InvocationID','-p','ActiveState','-p','SubState','-p','ExecMainStatus','-p','ControlGroup'],capture_output=True,text=True,timeout=10)
y=subprocess.run(['systemctl','--user','list-units','ptcg-hybrid*','--state=running','--no-legend','--no-pager'],capture_output=True,text=True,check=True,timeout=10)
files=[{'name':p.name,'bytes':p.stat().st_size} for p in job.iterdir() if p.is_file()]
z=subprocess.run(['findmnt','-J','-T',str(root),'-o','TARGET,SOURCE,FSTYPE'],capture_output=True,text=True,check=True,timeout=10)
print(json.dumps({'at_server_unix':time.time(),'profile':profile,'roots':rows,'total_project_logical_bytes':sum(p['logical_bytes'] for p in rows),'job_files':files,'unit_status':x.stdout,'unit_query_exit':x.returncode,'running_owned_units':y.stdout,'mount':json.loads(z.stdout),'opened_reserved_sources':(job/'control/research/autonomy/activations/PB2-coverage-20261111/offline500-v1/audit/FIRST_RESERVED_SOURCE_OPENED.json').exists()}))
