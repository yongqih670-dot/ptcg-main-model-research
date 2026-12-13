"""Finite read-only per-segment capacity, lease and actual throughput gate."""
from pathlib import Path
import ast,importlib.util,json,os,shutil,stat,subprocess,sys
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import read_json,atomic_json,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
D=R/'research/autonomy/activations/TR16-volume-600000-20261102'
P=R/'research/autonomy/preparations/TR16-volume-600000-20261102'

def check(label,segments):
 s=read_json(R/'research/autonomy/state.json');phase=s['forward_phases']['TR16']
 assert not s.get('active_job') and not s.get('active_run_id')
 cfg=read_json(R/'runs'/phase['latest_full_state_source']/'config.json')
 remote=r'''
import os,json,shutil,signal,subprocess
from pathlib import Path
signal.alarm(55)
r=Path('/srv/storage2/project_user/ptcg-hybrid-v3');old=Path('/srv/storage1/project_user/ptcg-hybrid-v3')
assert r.resolve()==r and r.stat().st_uid==os.getuid()==1005 and not r.is_symlink()
assert json.loads((r/'.ptcg-owner.json').read_text())=={'project_id':'00000000-0000-0000-0000-4000ec5b6d9f','uid':1005,'root':str(r)}
profile=json.loads((r/'.ptcg-storage.json').read_text());assert profile['hard_max_bytes']==192*2**30 and profile['warning_bytes']==160*2**30
lease=json.loads((r/'control/lease.json').read_text())
out=subprocess.run(['systemctl','--user','show',lease['unit'],'-p','ActiveState','-p','SubState','-p','ControlGroup','-p','InvocationID'],capture_output=True,text=True,check=True,timeout=10).stdout
props=dict(row.split('=',1) for row in out.splitlines() if '=' in row)
ident=json.loads((r/'jobs'/lease['run_id']/'identity.json').read_text());assert props['InvocationID']==ident['invocation_id']
assert props['ActiveState'] in ('failed','inactive') or (props['ActiveState']=='active' and props['SubState']=='exited')
if props.get('ControlGroup'):
 g=Path('/sys/fs/cgroup')/props['ControlGroup'].lstrip('/');assert not g.exists() or not (g/'cgroup.procs').read_text().strip()
def size(root):return sum((Path(d)/n).lstat().st_size for d,_,names in os.walk(root,followlinks=False) for n in names)
print(json.dumps({'project_logical_bytes':{str(r):size(r),str(old):size(old)},'physical_free_bytes':shutil.disk_usage(r).free,'lease_terminal_verified':True,'lease':lease}))
'''
 result=subprocess.run(ssh_command(cfg),input=remote,text=True,capture_output=True,timeout=65)
 if result.returncode:raise RuntimeError(result.stderr[-3000:])
 server=json.loads(result.stdout)
 tree=ast.parse((R/'scripts/run_experiment.py').read_text(encoding='utf-8-sig'))
 fn=next(x for x in tree.body if isinstance(x,ast.FunctionDef) and x.name=='artifact_gib')
 env={'ROOT':R,'os':os,'stat':stat,'Path':Path};exec(compile(ast.Module(body=[fn],type_ignores=[]),'artifact_counter','exec'),env)
 capacity={'local_project_GiB':env['artifact_gib'](),'local_physical_free_GiB':shutil.disk_usage(R).free/2**30,'server':server}
 spec=importlib.util.spec_from_file_location('tr16_admission',P/'admission.py');admission=importlib.util.module_from_spec(spec);spec.loader.exec_module(admission)
 forecast=admission.forecast(read_json(P/'STAGE_PLAN.json'),s['budget_used'],capacity,segments,0)
 forecast['available_planned_training_raw']=6-len(phase['training_run_ids'])
 forecast['raw_forecast_fits']=forecast['raw_forecast_fits'] and forecast['predicted_training_raw_needed']<=forecast['available_planned_training_raw']
 gpu_stage=phase['GPU_hours_max']-(s['budget_used']['gpu_job_wall_hours']-phase['baseline_budget_used']['gpu_job_wall_hours'])
 cpu_stage=phase['CPU_hours_max']-(s['budget_used']['cpu_job_wall_hours']-phase['baseline_budget_used']['cpu_job_wall_hours'])
 forecast['stage_GPU_remaining_hours']=gpu_stage;forecast['stage_CPU_remaining_hours']=cpu_stage
 forecast['compute_forecast_fits']=forecast['compute_forecast_fits'] and forecast['predicted_remaining_train_GPU_hours']*1.15<=gpu_stage and cpu_stage>=2
 receipt={'at':utcnow(),'label':label,'capacity':capacity,'forecast':forecast,'segments':segments}
 atomic_json(D/'preflight'/f'{label}.json',receipt)
 if not all(forecast[k] for k in ['compute_forecast_fits','raw_forecast_fits','next_segment_capacity_forecast_fits']):
  raise RuntimeError('Measured TR16 budget/raw/capacity no longer admits the fixed endpoint; latest full state retained')
 return receipt
