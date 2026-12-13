"""Fresh identity/capacity/throughput gates for confirmed remaining segments."""
from pathlib import Path
import ast,importlib.util,json,math,os,shutil,stat,subprocess,sys,time
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
D=R/'research/autonomy/activations/TR16-volume-600000-20261102/confirmed-revision-20261103'
def check(label,segments):
 s=read_json(R/'research/autonomy/state.json');p=s['forward_phases']['TR16'];validate_no_unreconciled_remote(R,s)
 assert not s.get('active_job') and not s.get('active_run_id') and p['quota_proposal_activated']
 assert read_json(D/'CPU_TRANSPORT_ACCEPTED.json')['complete'] and not p.get('transport_difference_pending')
 cfg=read_json(R/'runs'/p['latest_full_state_source']/'config.json')
 remote=r'''
import os,json,shutil,signal,subprocess
from pathlib import Path
signal.alarm(50)
r=Path('/srv/storage2/project_user/ptcg-hybrid-v3');old=Path('/srv/storage1/project_user/ptcg-hybrid-v3')
for f in [r,old]:assert f.resolve()==f and not f.is_symlink() and f.stat().st_uid==os.getuid()==1005
assert json.loads((r/'.ptcg-owner.json').read_text())=={'project_id':'00000000-0000-0000-0000-4000ec5b6d9f','uid':1005,'root':str(r)}
profile=json.loads((r/'.ptcg-storage.json').read_text());assert profile['hard_max_bytes']==240*2**30 and profile['warning_bytes']==200*2**30
lease=json.loads((r/'control/lease.json').read_text());identity=json.loads((r/'jobs'/lease['run_id']/'identity.json').read_text())
shown=subprocess.run(['systemctl','--user','show',lease['unit'],'-p','LoadState','-p','InvocationID','-p','ExecMainStartTimestampMonotonic','-p','ActiveState','-p','SubState','-p','ControlGroup'],capture_output=True,text=True,check=True,timeout=10).stdout
props=dict(line.split('=',1) for line in shown.splitlines() if '=' in line)
if props['LoadState']=='not-found':
 import sys,time
 job=r/'jobs'/lease['run_id'];sys.path.insert(0,str(job/'control'))
 from ptcg_lab.terminal_journal import read_journal,journal_terminal
 journal_terminal(read_journal(identity),identity,1005,time.time())
else:assert props['InvocationID']==identity['invocation_id'] and props['ExecMainStartTimestampMonotonic']==identity['start_monotonic']
assert props['ActiveState'] in ('failed','inactive') or props['ActiveState']=='active' and props['SubState']=='exited'
assert not props['ControlGroup']
def size(root):return sum((Path(d)/n).lstat().st_size for d,_,names in os.walk(root,followlinks=False) for n in names)
print(json.dumps({'project_logical_bytes':{str(r):size(r),str(old):size(old)},'physical_free_bytes':shutil.disk_usage(r).free,'lease_terminal_verified':True,'lease':lease}))
'''
 connections=[]
 for attempt in range(1,4):
  x=subprocess.run(ssh_command(cfg),input=remote,text=True,capture_output=True,timeout=60)
  connections.append({'at':utcnow(),'attempt':attempt,'exit_code':x.returncode,'read_only':True,'error':x.stderr[-500:]})
  (D/'preflight').mkdir(exist_ok=True);atomic_json(D/'preflight'/f'{label}-connections.json',connections)
  if x.returncode==0:break
  if x.returncode!=255 or attempt==3:raise RuntimeError(x.stderr[-1500:])
  time.sleep(2*attempt)
 server=json.loads(x.stdout)
 tree=ast.parse((R/'scripts/run_experiment.py').read_text(encoding='utf-8-sig'));fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='artifact_gib')
 env={'ROOT':R,'Path':Path,'stat':stat,'os':os};exec(compile(ast.Module(body=[fn],type_ignores=[]),'actual-artifact-count','exec'),env)
 capacity={'local_project_GiB':env['artifact_gib'](),'local_physical_free_GiB':shutil.disk_usage(R).free/2**30,'server':server}
 ref=p['continuation_plan'];assert sha256(R/ref['path'])==ref['sha256'];plan=read_json(R/ref['path'])
 prep=R/'research/autonomy/preparations/TR16-volume-600000-20261102/admission.py'
 spec=importlib.util.spec_from_file_location('tr16_confirmed_admission',prep);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
 f=m.forecast(plan,s['budget_used'],capacity,segments);slots=p['raw_limits']['training_run_ids']-len(p['training_run_ids']);needed=math.ceil(f['predicted_remaining_train_GPU_hours']/8)
 f.update(available_planned_training_raw=slots,predicted_training_raw_needed=needed,
  raw_forecast_fits=needed<=slots and needed+(3-len(p['evaluation_run_ids']))<=f['ordinary_raw_remaining_under_prepared_policy'],
  raw_count_uses_observed_point_estimate_compute_retains15percent=True,
  raw_time_headroom_hours=slots*8-f['predicted_remaining_train_GPU_hours'],global_policy_and_server_storage_profile_activation_pending=False)
 gpu=p['GPU_hours_max']-(s['budget_used']['gpu_job_wall_hours']-p['baseline_budget_used']['gpu_job_wall_hours'])
 cpu=p['CPU_hours_max']-(s['budget_used']['cpu_job_wall_hours']-p['baseline_budget_used']['cpu_job_wall_hours'])
 f.update(stage_GPU_remaining_hours=gpu,stage_CPU_remaining_hours=cpu)
 f['compute_forecast_fits']=f['compute_forecast_fits'] and f['predicted_with_margin_GPU_hours']<=gpu and cpu>=2
 receipt={'at':utcnow(),'label':label,'capacity':capacity,'forecast':f,'segments':segments,'authority':p['quota_revision_authority']}
 atomic_json(D/'preflight'/f'{label}.json',receipt)
 if not all(f[k] for k in ['compute_forecast_fits','raw_forecast_fits','next_segment_capacity_forecast_fits']):
  raise RuntimeError('Measured confirmed TR16 quota/capacity no longer admits fixed endpoint; preserve latest full state, no blind restart or expansion')
 return receipt
