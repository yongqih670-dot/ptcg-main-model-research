"""One read-only identity-bound snapshot of the current TR15 service."""
from pathlib import Path
import json,subprocess,sys
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import read_json,atomic_json,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
D=R/'research/autonomy/activations/TR15-selfplay-100000-20261101'
state=read_json(R/'research/autonomy/state.json');rid=state.get('active_run_id') or state['last_run_id'];run=R/'runs'/rid
if not (run/'remote-job.json').exists():
    print(json.dumps({'at':utcnow(),'run_id':rid,'remote_lease_not_created':True}));sys.exit(0)
lease=read_json(run/'remote-job.json');config=read_json(run/'config.json')
parameters={'run_id':rid,'identity':lease['identity'],'epoch':lease['lease_epoch']}
code='''import json,os,subprocess
from pathlib import Path
p=json.loads(PARAMS);r=Path('/srv/storage2/project_user/ptcg-hybrid-v3');j=r/'jobs'/p['run_id']
assert j.resolve()==j and j.stat().st_uid==os.getuid()==1005
t=json.loads((j/'ticket.json').read_text());assert t['run_id']==j.name and t['lease_epoch']==p['epoch']
if p['identity'] is not None:assert json.loads((j/'identity.json').read_text())==p['identity']
out={'run_id':j.name,'ticket_GPU':t.get('gpu_index')}
for name in ['progress.json','failure.json','selfplay-snapshot-audit.json','TR15-native-collect.json','TR15-native-cut.json','TR15-native-finish.json','TR15-native-probe.json','TR15-cursor-comparison.json','TR15-native-selfplay-acceptance.json']:
 path=j/name
 if path.exists():
  value=json.loads(path.read_text());out[name]={k:v for k,v in value.items() if k in ('stage','version','unique_PPO_trained_decisions','pending_decisions','next_series_id','complete','error','step','partial_PPO','generation','latest_version','events','positive_optimizer_steps_in_disposable_copy','numerical_comparison')}
path=j/'recovery-v2.json'
if path.exists():out['recovery_points']=[{'generation':v['generation'],'cursor':v['cursor']} for v in json.loads(path.read_text())['points']]
path=j/'logs/payload.log'
if path.exists():
 with path.open('rb') as f:f.seek(max(0,path.stat().st_size-5000));out['payload_tail']=f.read().decode('utf-8',errors='replace')
out['service']=subprocess.run(['systemctl','--user','show',t['unit'],'--property=ActiveState,SubState,Result,ExecMainStatus,ControlGroup'],capture_output=True,text=True,timeout=10).stdout
print(json.dumps(out))
'''.replace('PARAMS',repr(json.dumps(parameters)))
result=subprocess.run(ssh_command(config),input=code,text=True,capture_output=True,timeout=45,check=True)
value=json.loads(result.stdout);atomic_json(D/'remote-peek-latest.json',dict(value,observed_at=utcnow()))
print(json.dumps(value,ensure_ascii=False))
