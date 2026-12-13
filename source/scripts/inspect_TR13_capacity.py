"""Read-only current owned TR13 service/resource inspection."""
from pathlib import Path
import json
import subprocess
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
ROOT=Path(__file__).resolve().parents[1]
state=read_json(ROOT/'research/autonomy/state.json')
rid=sys.argv[1] if len(sys.argv)>1 else state['active_run_id']
assert rid.startswith('20261030T') and 'tr13-' in rid
run=ROOT/'runs'/rid;config=read_json(run/'config.json');lease=read_json(run/'remote-job.json')
code="""
from pathlib import Path
import json,os,subprocess
root=Path('/srv/storage2/project_user/ptcg-hybrid-v3');job=root/'jobs'/RUN
assert root.resolve()==root and job.resolve().parent==root/'jobs' and job.stat().st_uid==os.getuid()
result={'run_id':RUN}
for name in ['ticket.json','identity.json','progress.json','resources.json','resource-training-control.json','shared-capacity-CPU-acceptance.json','worker-failure.json']:
 p=job/name
 if p.exists() and p.stat().st_size<128*1024:
  row=json.loads(p.read_text())
  if name=='ticket.json':row={k:row.get(k) for k in ['unit','lease_epoch','gpu_index','gpu_uuid','cpu_quota_cores','shared_capacity']}
  result[name]=row
path=job/'recovery-v2.json'
if path.exists():result['recovery_points']=[{k:r.get(k) for k in ['generation','cursor','model_state_revision']} for r in json.loads(path.read_text())['points']]
unit=json.loads((job/'ticket.json').read_text())['unit']
props=subprocess.run(['systemctl','--user','show',unit,'--property=ActiveState,SubState,ExecMainStatus,InvocationID,CPUQuotaPerSecUSec'],capture_output=True,text=True,timeout=10)
result['service']=props.stdout
result['GPU4_7']=subprocess.run(['nvidia-smi','--query-gpu=index,memory.used,memory.free,utilization.gpu','--format=csv,noheader,nounits'],capture_output=True,text=True,timeout=10).stdout.splitlines()[4:8]
print(json.dumps(result))
""".replace('RUN',repr(rid))
result=subprocess.run(ssh_command(config),input=code,text=True,capture_output=True,check=True,timeout=45)
row=json.loads(result.stdout);row['at']=utcnow()
path=run/('capacity-observation-'+row['at'].replace(':','').replace('-','').replace('.','')+'.json')
atomic_json(path,row)
print(json.dumps(row))
