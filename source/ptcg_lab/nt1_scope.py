"""Direct fixed-science A/B authority; one controller, counted bounded jobs."""
from pathlib import Path
import hashlib,json,math
from .io import read_json,sha256

AUTH={'path':'research/autonomy/authorizations/NT1-tactical-TR17B-confirmed-20261109.json',
 'sha256':'9fd5679777c7c339440f15f1fd1fcfc971a24e1664002ca0bbcf269b8368d3d9'}
BASE=939244
TARGET=1039244
ENGINEERING_AUDITS={'nt1_parent_forks','nt1_cadence','nt1_runtime_cpu'}

def scoped(config):return config.get('forward_phase')=='NT1'

def validate(root,config,state=None):
 if not scoped(config):return None
 root=Path(root);state=state or read_json(root/'research/autonomy/state.json')
 if sha256(root/AUTH['path'])!=AUTH['sha256'] or config.get('NT1_authorization')!=AUTH:
  raise ValueError('NT1 direct authority differs')
 receipt=read_json(root/'research/autonomy/activations/NT1-TR17B-tactical-20261109/ACTIVATION_RECEIPT.json')
 claim=read_json(root/'research/autonomy/handoffs/NT1-controller-transfer-20261109/CLAIM.json')
 if not receipt['complete'] or claim['sole_controller_thread_id']!=state['controller_thread_id'] or state['controller_thread_id']!='00000000-0000-0000-0000-fcbc2c63864c':raise ValueError('NT1 sole controller claim differs')
 phase=state.get('forward_phases',{}).get('NT1')
 if not phase or phase.get('authority')!=AUTH or phase['status'] not in ('preparing','active'):
  raise ValueError('NT1 phase is absent or closed')
 if phase.get('user_stop') or state.get('current_user_pause') or (root/'research/autonomy/STOP').exists():
  raise ValueError('User stop/pause applies to NT1')
 if config.get('NT1_protocol')!=phase['protocol'] or sha256(root/phase['protocol']['path'])!=phase['protocol']['sha256']:
  raise ValueError('NT1 fixed-science protocol changed')
 registry=read_json(root/'research/autonomy/NT1-approved-configurations.json')
 digest=hashlib.sha256(json.dumps(config,sort_keys=True,separators=(',',':')).encode()).hexdigest()
 if registry.get('authority')!=AUTH or digest not in registry['configs']:raise ValueError('NT1 config not registered')
 if config.get('maximum_attempts')!=1:raise ValueError('NT1 one immutable attempt per raw required')
 workers=config.get('workers');maximum=8 if config['job_kind']=='evaluation' else 1
 if type(workers) is not int or not 1<=workers<=maximum:raise ValueError('NT1 worker limit differs')
 if config.get('engineering_only') is False:
  if config['job_kind']=='remote_train_ppo':
   arm=config.get('NT1_arm')
   if arm not in ('D0','D1') or config.get('target_decisions')!=TARGET:raise ValueError('NT1 arm/fixed endpoint differs')
   if not phase.get('scientific_training_admitted') or not phase.get('both_arm_acceptance_complete'):
    raise ValueError('Both real arm acceptances must pass before any science')
   if phase['arms'][arm].get('training_finished'):raise ValueError('Fixed arm endpoint reached; training closed')
  elif config['job_kind']=='evaluation':
   if not all(phase['arms'][arm].get('training_finished') for arm in ('D0','D1')):
    raise ValueError('Both endpoints must be sealed before strength evaluation')
  else:raise ValueError('NT1 does not authorize local scientific PPO or another scientific role')
 return phase

def role(config,research):
 if not research:return 'engineering_run_ids'
 return 'evaluation_run_ids' if config['job_kind']=='evaluation' else config['NT1_arm']+'_training_run_ids'

def validate_stage(root,config,policy,state,research,final,*,new=True,run_id=None):
 phase=validate(root,config,state)
 if phase is None:return False
 if final:raise ValueError('NT1 final pool/submission not authorized')
 if research!=(config.get('engineering_only') is False):raise ValueError('NT1 role classification differs')
 if not research:
  if config['job_kind']=='compact_audit':
   if config.get('audit_variant') not in ENGINEERING_AUDITS:raise ValueError('Unknown NT1 CPU engineering case')
  elif config['job_kind']=='remote_train_ppo':
   if config.get('check_variant')!='nt1_native' or not config.get('NT1_engineering_case'):
    raise ValueError('GPU engineering must be a registered disposable native case')
  else:raise ValueError('NT1 engineering role not admitted')
 field=role(config,research)
 if new and len(phase[field])>=phase['raw_limits'][field]:raise ValueError('NT1 raw allowance exhausted; forward amendment required')
 if not new and run_id not in phase[field]:raise ValueError('Unknown NT1 existing raw')
 if research and new and state['budget_used']['executed_research_experiments']>=policy['budget']['executed_research_experiments_max']-6:
  raise ValueError('Original final6raw reserve protected')
 return True

def register(root,config,policy,state,research,final,run_id):
 if not validate_stage(root,config,policy,state,research,final):return False
 phase=state['forward_phases']['NT1'];field=role(config,research);phase[field].append(run_id)
 if research:
  if config['job_kind']=='remote_train_ppo':phase['training_run_ids'].append(run_id)
  state['research_stage']['regular_raw_runs']+=1;phase['status']='active'
 return True

def limits(root,config,kind,policy=None,state=None):
 phase=validate(root,config,state)
 if phase is None:return None
 state=state or read_json(Path(root)/'research/autonomy/state.json');used=state['budget_used'];base=phase['baseline_budget_used']
 gpu=used['gpu_job_wall_hours']-base['gpu_job_wall_hours'];cpu=used['cpu_job_wall_hours']-base['cpu_job_wall_hours']
 if min(gpu,cpu)<-1e-9:raise ValueError('NT1 old charges regressed')
 remaining=min((phase['GPU_hours_max']-gpu if kind=='gpu' else phase['CPU_hours_max']-cpu)*3600,
  (phase['combined_hours_max']-gpu-cpu)*3600)
 maximum=1800 if config.get('engineering_only') else 28800 if kind=='gpu' else 21600
 if config.get('engineering_only') and kind=='gpu':
  maximum=phase.get('GPU_engineering_job_seconds_max',3600)
  if type(maximum) not in (int,float) or not math.isfinite(maximum) or not 3600<=maximum<=5400:
   raise ValueError('Prospective GPU engineering allowance must remain bounded within3600..5400 seconds')
 cap=config.get('training_wall_seconds',maximum)
 if type(cap) not in (int,float) or not math.isfinite(cap) or not 0<cap<=maximum:
  raise ValueError('New ticket execution limit needs a forward bounded policy amendment')
 return {'job_seconds_max':cap,'hypothesis_seconds_max':phase['combined_hours_max']*3600,
  'phase_remaining_seconds':max(0,remaining-300 if kind=='cpu' else remaining)}

def validate_shared(root,config,state):
 phase=validate(root,config,state)
 if phase is None:return False
 from .nt1_runtime import validate_shared as runtime_validate
 runtime_validate(root,config,state)
 return True

def validate_remote(scope,mode,identity):
 if mode!='derived_scientific' or identity!='NT1' or scope.get('authorization')!=AUTH:
  raise ValueError('NT1 runtime authority/mode differs')
 if scope.get('arm') not in ('D0','D1') or scope.get('absolute_unique_target')!=TARGET:
  raise ValueError('NT1 runtime arm or fixed science target differs')
 if scope.get('CPU_quota_cores')!=4 or scope.get('memory_max_bytes')!=48*2**30:
  raise ValueError('NT1 original per-GPU hardware share changed')
 if scope.get('maximum_reliable_commit_gap_seconds')!=800 or scope.get('commit_reserve_seconds')!=60:
  raise ValueError('NT1 reliable checkpoint protection changed')
 limit=scope.get('execution_limit_seconds')
 if type(limit) not in (int,float) or not math.isfinite(limit) or not 0<limit<=28800:
  raise ValueError('NT1 finite original execution window required')
 return limit
