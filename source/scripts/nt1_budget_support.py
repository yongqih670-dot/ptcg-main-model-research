"""Prospective fixed-science budget amendments authorized in the primary chat."""
import copy,math
from pathlib import Path
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.nt1_scope import AUTH

def extend(root,*,remaining_GPU_hours,remaining_CPU_hours,reason,evidence,
           raw_additions=None,remaining_science=None):
 root=Path(root);state_path=root/'research/autonomy/state.json';policy_path=root/'research/autonomy/policy.json'
 state=read_json(state_path);policy=read_json(policy_path);phase=state['forward_phases']['NT1']
 if state.get('active_job') or state.get('active_run_id'):raise ValueError('Amend only between fully reconciled controlled jobs')
 if phase['authority']!=AUTH or not phase['automatic_budget_amendments_authorized'] or sha256(root/AUTH['path'])!=AUTH['sha256']:
  raise ValueError('Direct autonomous extension authority differs')
 if phase['status'] not in ('preparing','active') or state.get('current_user_pause'):raise ValueError('Closed or paused phase cannot extend')
 if phase.get('user_stop') or (root/'research/autonomy/STOP').exists():raise ValueError('User stop applies')
 if any(v is not None and (not math.isfinite(v) or v<0) for v in (remaining_GPU_hours,remaining_CPU_hours)):raise ValueError('Finite measured forecast required')
 if not reason or not evidence:raise ValueError('Measured basis required; no arbitrary unbounded extension')
 for ref in evidence:
  if sha256(root/ref['path'])!=ref['sha256']:raise ValueError('Cost estimate evidence changed')
 before={'phase':copy.deepcopy(phase),'project_budget':copy.deepcopy(policy['budget'])}
 used=state['budget_used'];base=phase['baseline_budget_used'];changes={}
 for kind,remaining,chunk in [('GPU',remaining_GPU_hours,24),('CPU',remaining_CPU_hours,12)]:
  if remaining is None:continue
  key=kind+'_hours_max';spent=used[kind.lower()+'_job_wall_hours']-base[kind.lower()+'_job_wall_hours']
  required=spent+1.3*remaining
  delta=max(0,math.ceil((required-phase[key])/chunk))*chunk
  if delta:phase[key]+=delta;changes[key]=delta
 raw_additions=raw_additions or {}
 for field,delta in raw_additions.items():
  if field not in phase['raw_limits'] or type(delta) is not int or delta<=0:raise ValueError('Finite known raw role required')
  if field in ('D0_training_run_ids','D1_training_run_ids') and delta%4:raise ValueError('Training raw increments are4')
  phase['raw_limits'][field]+=delta;changes[field]=delta
 if not changes:return None
 phase['combined_hours_max']=phase['GPU_hours_max']+phase['CPU_hours_max']
 # Stage allocation plus the original protected final balances, never spend reserves.
 for kind,reserve in [('gpu',8),('cpu',12)]:
  key=kind+'_job_wall_hours_max'
  policy['budget'][key]=max(policy['budget'][key],math.ceil(base[kind+'_job_wall_hours']+phase[kind.upper()+'_hours_max']+reserve))
 project_raw_add=sum(raw_additions.values())
 policy['budget']['executed_research_experiments_max']+=project_raw_add
 assert policy['budget']['gpu_job_wall_hours_reserved_final']==8 and policy['budget']['cpu_job_wall_hours_reserved_final']==12
 sequence=len(phase['budget_amendments'])+1
 folder=root/f'research/autonomy/activations/NT1-TR17B-tactical-20261109/budget-amendments/{sequence:03d}'
 folder.mkdir(parents=True,exist_ok=False)
 (folder/'before-policy.json').write_bytes(policy_path.read_bytes());(folder/'before-state.json').write_bytes(state_path.read_bytes())
 receipt={'at':utcnow(),'authority':AUTH,'sequence':sequence,'reason':reason,'evidence':evidence,
  'forecast_remaining_GPU_hours':remaining_GPU_hours,'forecast_remaining_CPU_hours':remaining_CPU_hours,'margin':1.3,
  'remaining_fixed_science':remaining_science,'changes':changes,'old_GPU_CPU_caps':{k:before['phase'][k] for k in ('GPU_hours_max','CPU_hours_max','combined_hours_max')},
  'new_GPU_CPU_caps':{k:phase[k] for k in ('GPU_hours_max','CPU_hours_max','combined_hours_max')},
  'old_raw_limits':before['phase']['raw_limits'],'new_raw_limits':phase['raw_limits'],
  'old_project_budget':before['project_budget'],'new_project_budget':policy['budget'],
  'old_tickets_attempts_failed_raw_and_charges_unchanged':True,'final_reserves_unchanged':True,
  'science_target_hardware_sharing_checkpoint_limits_unchanged':True,'new_tickets_only':True}
 path=folder/'AMENDMENT.json';atomic_json(path,receipt)
 ref={'path':path.relative_to(root).as_posix(),'sha256':sha256(path)}
 phase['budget_amendments'].append(ref);policy['updated_at']=utcnow();state['updated_at']=utcnow()
 atomic_json(policy_path,policy);atomic_json(state_path,state)
 return ref
