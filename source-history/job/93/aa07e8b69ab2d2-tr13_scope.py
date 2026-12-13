"""Direct-human-authorized independent 100k stage, without reopening TR12."""
from pathlib import Path
import hashlib
import json
from .io import read_json, sha256

AUTH={'path':'research/autonomy/authorizations/TR13-volume-100000-20261030.json',
      'sha256':'66f917024fafd9771fce733878620c6a45c8d4b7abb6cb04435ac67ccc8fe601'}
BASE=106935
TARGET=206935


def scoped(config):return config.get('forward_phase')=='TR13'


def validate(root,config,state=None):
    if not scoped(config):return None
    root=Path(root);state=state or read_json(root/'research/autonomy/state.json')
    if sha256(root/AUTH['path'])!=AUTH['sha256'] or config.get('TR13_authorization')!=AUTH:
        raise ValueError('TR13 direct human authorization differs')
    phase=state.get('forward_phases',{}).get('TR13')
    if not phase or phase.get('authority')!=AUTH or phase['status'] not in ('preparing','active'):
        raise ValueError('TR13 phase is absent or closed')
    protocol=phase['protocol']
    if sha256(root/protocol['path'])!=protocol['sha256']:
        raise ValueError('TR13 frozen scientific protocol changed')
    registry=read_json(root/'research/autonomy/TR13-approved-configurations.json')
    digest=hashlib.sha256(json.dumps(config,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    if digest not in registry['configs'] or registry['authority']!=AUTH:
        raise ValueError('TR13 configuration was not registered')
    if not 1<=config.get('maximum_attempts',0)<=3 or config.get('workers')!=1:
        raise ValueError('TR13 attempt/worker boundary differs')
    return phase


def validate_stage(root,config,policy,state,research,final,*,new=True,run_id=None):
    phase=validate(root,config,state)
    if phase is None:return False
    if final:raise ValueError('TR13 does not authorize final pool or submission')
    field='engineering_run_ids' if not research else 'training_run_ids' if config['job_kind']=='remote_train_ppo' else 'evaluation_run_ids'
    if research != (config.get('engineering_only') is False):raise ValueError('TR13 registered role differs')
    if new and len(phase[field])>=phase['raw_limits'][field]:raise ValueError('TR13 role raw allowance exhausted')
    if not new and run_id not in phase[field]:raise ValueError('TR13 resume outside registered raw')
    b=policy['budget'];used=state['budget_used']
    if research and new and used['executed_research_experiments']>=b['executed_research_experiments_max']-6:
        raise ValueError('TR13 preserves the final research raw reserve')
    return True


def register(root,config,policy,state,research,final,run_id):
    if not validate_stage(root,config,policy,state,research,final):return False
    phase=state['forward_phases']['TR13']
    field='engineering_run_ids' if not research else 'training_run_ids' if config['job_kind']=='remote_train_ppo' else 'evaluation_run_ids'
    phase[field].append(run_id)
    if research:
        phase['status']='active';state['research_stage']['regular_raw_runs']+=1
    return True


def limits(root,config,kind,policy=None,state=None):
    phase=validate(root,config,state)
    if phase is None:return None
    state=state or read_json(Path(root)/'research/autonomy/state.json')
    used=state['budget_used'];base=phase['baseline_budget_used']
    gpu=used['gpu_job_wall_hours']-base['gpu_job_wall_hours']
    cpu=used['cpu_job_wall_hours']-base['cpu_job_wall_hours']
    if min(gpu,cpu)<-1e-9:raise ValueError('TR13 historical charges regressed')
    remaining=min((phase['GPU_hours_max']-gpu if kind=='gpu' else phase['CPU_hours_max']-cpu)*3600,
                  (phase['combined_hours_max']-gpu-cpu)*3600)
    cap=config.get('training_wall_seconds',21600)
    if cap>(5400 if config.get('engineering_only') else 28800 if kind=='gpu' else 21600):
        raise ValueError('TR13 raw execution limit exceeds registered role')
    return {'job_seconds_max':cap,'hypothesis_seconds_max':phase['combined_hours_max']*3600,
            'phase_remaining_seconds':max(0,remaining)}


def validate_shared(root,config,state):
    phase=validate(root,config,state)
    if not phase:return False
    if config.get('check_variant')!='tr13_native':raise ValueError('TR13 requires its native v2 route')
    profile=config['server_resource_profile']
    from .resource_profile import limits as resource_limits
    resource_limits(profile)
    if profile['cpu_quota_cores']>4 or profile['memory_max_bytes']>62*2**30:
        raise ValueError('TR13 exceeds original per-GPU resource share')
    if config.get('gpu_index') not in (4,5,6,7) or config.get('sampling_device')!='cpu':
        raise ValueError('TR13 GPU/sampler scope differs')
    from .tr13_prepare import validate_local
    validate_local(root,config,state=state)
    if config.get('engineering_only') is False:
        reference=phase.get('native_GPU_acceptance')
        if not reference or sha256(Path(root)/reference['path'])!=reference['sha256']:
            raise ValueError('TR13 native/GPU difference acceptance is required before science')
        proof=read_json(Path(root)/reference['path'])
        if not proof.get('complete') or not proof.get('parent_acceptance_passed'):
            raise ValueError('TR13 native/GPU acceptance did not pass')
    return True


def validate_remote(scope,mode,identity):
    if mode!='derived_scientific' or identity!='TR13' or scope.get('authorization')!=AUTH:
        raise ValueError('TR13 runtime authority/mode differs')
    if scope.get('absolute_unique_target')!=TARGET or scope.get('CPU_quota_cores')!=4 or scope.get('memory_max_bytes')!=48*2**30:
        raise ValueError('TR13 runtime target/resources differ')
    if scope.get('maximum_reliable_commit_gap_seconds')!=800 or scope.get('commit_reserve_seconds')!=60:
        raise ValueError('TR13 checkpoint completion scope differs')
    return scope['execution_limit_seconds']
