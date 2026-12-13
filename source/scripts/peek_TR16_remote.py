"""One read-only identity-bound snapshot of the current TR15 service."""
from pathlib import Path
import json,subprocess,sys
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import read_json,atomic_json,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
D=R/'research/autonomy/activations/TR16-volume-600000-20261102'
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
for name in ['latest-exact-GPU-restore.json','complete-inherited-state-restore.json','framework-v2-cold-recovery.json','progress.json','failure.json','active-clock-server.json','TR15-native-cache-control.json','selfplay-snapshot-audit.json','TR15-native-collect.json','TR15-native-cut.json','TR15-native-finish.json','TR15-native-probe.json','TR15-cursor-comparison.json','TR15-native-selfplay-acceptance.json']:
 path=j/name
 if path.exists():
  value=json.loads(path.read_text());out[name]={k:v for k,v in value.items() if k in ('actual_unique','source_run_id','model_optimizer_all_RNG_exact','all_rng_and_CPU_sampler_exact','health_publication','previous_publication_seconds','maximum_publication_seconds','observed_monotonic','remaining_execution_seconds','optimizer_steps_executed','stage','version','unique_PPO_trained_decisions','pending_decisions','next_series_id','complete','error','step','partial_PPO','generation','latest_version','events','positive_optimizer_steps_in_disposable_copy','numerical_comparison','failure','gross_seconds','verified_wait_seconds','counted_execution_seconds','wait_records')}
  if name=='active-clock-server.json':
   import time
   out['clock_health_age_seconds']=time.monotonic()-value['observed_monotonic']
  if 'numerical_comparison' in out[name]:
   numbers=out[name]['numerical_comparison']
   out[name]['numerical_comparison']={k:numbers[k] for k in ('passed','maximum_resume_abs','maximum_repeat_abs','changed_tensors') if k in numbers}
path=j/'recovery-v2.json'
if path.exists():out['recovery_points']=[{'generation':v['generation'],'cursor':v['cursor']} for v in json.loads(path.read_text())['points']]
path=j/'logs/payload.log'
if path.exists():
 with path.open('rb') as f:f.seek(max(0,path.stat().st_size-5000));out['payload_tail']=f.read().decode('utf-8',errors='replace')
out['service']=subprocess.run(['systemctl','--user','show',t['unit'],'--property=ActiveState,SubState,Result,ExecMainStatus,ControlGroup,InvocationID,ExecMainStartTimestampMonotonic'],capture_output=True,text=True,timeout=10).stdout
properties=dict(line.split('=',1) for line in out['service'].splitlines() if '=' in line)
if p['identity'] is not None:
 assert properties['InvocationID']==p['identity']['invocation_id'] and properties['ExecMainStartTimestampMonotonic']==p['identity']['start_monotonic']
 out['service_live_identity_verified']=True
group=properties.get('ControlGroup','')
if group and group.endswith('/'+t['unit']) and group.startswith('/user.slice/user-1005.slice/'):
 processes=[]
 for raw_pid in (Path('/sys/fs/cgroup')/group.lstrip('/')/'cgroup.procs').read_text().split():
  proc=Path('/proc')/raw_pid
  try:
   if proc.stat().st_uid!=1005:continue
   opened=[]
   for fd in (proc/'fd').iterdir():
    try:
     target=fd.resolve()
     if target.is_relative_to(r) and target.is_file():
      fields=dict(line.split(':',1) for line in (proc/'fdinfo'/fd.name).read_text().splitlines() if ':' in line)
      opened.append({'file':str(target.relative_to(r)),'position':fields.get('pos','').strip(),'bytes':target.stat().st_size})
    except (FileNotFoundError,PermissionError):pass
   processes.append({'pid':int(raw_pid),'command':(proc/'cmdline').read_bytes().decode('utf-8',errors='replace').replace(chr(0),' ').strip(),
     'start_ticks':(proc/'stat').read_text().rsplit(')',1)[1].split()[19],
     'io':(proc/'io').read_text(),'project_files_open':opened[:8]})
  except (FileNotFoundError,PermissionError):pass
 out['owned_service_processes']=processes
print(json.dumps(out))
'''.replace('PARAMS',repr(json.dumps(parameters)))
result=subprocess.run(ssh_command(config),input=code,text=True,capture_output=True,timeout=45,check=True)
value=json.loads(result.stdout);atomic_json(D/'remote-peek-latest.json',dict(value,observed_at=utcnow()))
brief={k:v for k,v in value.items() if k not in ('owned_service_processes','payload_tail')}
brief['owned_processes']=[{'pid':row['pid'],'entry':row['command'].split(' -m ')[-1].split(' --')[0] if ' -m ' in row['command'] else 'supervisor','io':row['io'].splitlines()[0], 'reading':[x for x in row['project_files_open'] if x['position'] not in ('0','1')]} for row in value.get('owned_service_processes',[])]
if value.get('payload_tail'):brief['payload_tail']=value['payload_tail'][-2000:]
print(json.dumps(brief,ensure_ascii=False))
