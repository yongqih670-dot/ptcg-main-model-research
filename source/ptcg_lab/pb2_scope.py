"""Independent PB2 authority, unchanged global ceilings and protected reserves."""
import hashlib
import json
import math
import re
from pathlib import Path
from .io import read_json, sha256

AUTH = {'path': 'research/autonomy/authorizations/PB2-coverage-and-automatic-budget-20261111.json',
        'sha256': 'aaef094ad9c3e3a554bb966c80b197beec8988b319c0f2cdc69756a0d9b27997'}
CONTROLLER = '00000000-0000-0000-0000-30dcab3ff823'
SERVER_BASELINE_BYTES = 248450111184 + 9878435478
SERVER_PHASE_HARD_BYTES = 304*2**30  # HDD4 plus retained HDD1/HDD2 rollback; persistent cap unchanged.
SUPERVISED_ROLES = ('BC', 'OPPONENT_BC')
ROLES = {'engineering', 'BC', 'OPPONENT_BC', 'C', 'D', 'evaluation'}


def scoped(config):
    return config.get('forward_phase') == 'PB2'


def phase_name(config):
    from .pb2_server_agent import AC1_AUTH, DM2_AUTH, DM3_AUTH
    authority=config.get('PB2_authorization')
    if authority==DM3_AUTH:
        return 'DM3'
    return 'AC1' if authority==AC1_AUTH else 'DM2' if authority==DM2_AUTH else 'PB2'


def reference(root, ref):
    path = (Path(root) / ref['path']).resolve()
    if not path.is_relative_to(Path(root).resolve()) or path.is_symlink() or sha256(path) != ref['sha256']:
        raise ValueError('PB2 hash-bound authority/input changed')
    return read_json(path) if path.suffix == '.json' else path


def validate(root, config, state=None):
    if not scoped(config):
        return None
    root = Path(root)
    state = state or read_json(root / 'research/autonomy/state.json')
    stage=phase_name(config)
    from .pb2_server_agent import AC1_AUTH, DM2_AUTH, DM3_AUTH
    authority={'AC1':AC1_AUTH,'DM2':DM2_AUTH,'DM3':DM3_AUTH}.get(stage,AUTH)
    if config.get('PB2_authorization') != authority:
        raise ValueError('PB2 cannot reuse another stage authority')
    reference(root, authority)
    phase = state.get('forward_phases', {}).get(stage)
    if not phase or phase['authority'] != authority or phase['status'] not in ('data_preparing', 'data_auditing', 'engineering', 'science', 'evaluation'):
        raise ValueError('PB2 phase is absent, stopped or closed')
    if stage in ('DM2','DM3'):
        claim=reference(root,phase['activation'])
        if (claim.get('authority')!=authority or claim.get('sole_controller_chat')!=state.get('controller_thread_id')
                or phase['activation']!=state.get('controller_handoff_receipt')):
            raise ValueError(f'{stage} sole controller claim differs')
    else:
        claim=read_json(root/'research/autonomy/handoffs/PB1-controller-transfer-20261109/CLAIM.json')
        if state.get('controller_thread_id')!=CONTROLLER or claim['sole_controller_thread_id']!=CONTROLLER:
            raise ValueError('PB2 sole controller claim differs')
    if phase.get('HDD4_migration',{}).get('status','complete')!='complete':
        raise ValueError('Complete the registered HDD4 copy/root activation before new PB2 work')
    if phase.get('user_stop') or state.get('current_user_pause'):
        raise ValueError('A current user stop/pause applies to PB2')
    stop = root / 'research/autonomy/STOP'
    if stop.exists() and read_json(stop).get('phase') != 'NT1':
        raise ValueError('A newer/global stop applies to PB2')
    if config.get('PB2_protocol') != phase['protocol']:
        raise ValueError('PB2 execution protocol differs')
    reference(root, phase['protocol'])
    role = config.get('PB2_role')
    if role not in ROLES or config.get('maximum_attempts') != 1:
        raise ValueError('PB2 requires a registered role and one immutable raw attempt')
    job = config.get('job_kind')
    allowed_jobs = {'compact_audit', 'remote_train_ppo'} if role == 'engineering' else {'evaluation'} if role == 'evaluation' else {'remote_train_ppo'}
    if job not in allowed_jobs:
        raise ValueError('PB2 role cannot be reclassified as another job kind')
    if role not in ('engineering','evaluation') and (config.get('PB2_learning_role')!=role or config.get('PB2_arm')!=role):
        raise ValueError('PB2 cannot misclassify another learning role for accounting/admission')
    if role=='engineering' and job=='compact_audit' and config.get('audit_variant') not in ('pb2_parent_inputs','pb2_data_runtime'):
        raise ValueError('Only registered PB2 CPU difference cases are admitted')
    if job=='remote_train_ppo' and (config.get('check_variant')!='pb2_native' or config.get('PB2_learning_role') not in ('BC','OPPONENT_BC','C','D')):
        raise ValueError('PB2 learning must use its explicit native protected route')
    if job=='remote_train_ppo' and phase.get('offline_test_semantic_inspection_started'):
        raise ValueError('No model updates or GPU training probes after opening the untouched test')
    workers = config.get('workers')
    if type(workers) is not int or not 1 <= workers <= (8 if role == 'evaluation' else 1):
        raise ValueError('PB2 permits one controlled learning worker')
    registry = read_json(root / f'research/autonomy/{stage}-approved-configurations.json')
    digest = hashlib.sha256(json.dumps(config, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    if registry.get('authority') != authority or digest not in registry['configs']:
        raise ValueError('PB2 configuration has not been frozen and registered')
    if stage in ('AC1','DM2','DM3'):
        from .pb2_server_agent import phase_capacity
        permitted={('D','science')}
        if stage in ('DM2','DM3'):
            permitted.add(('engineering','engineering'))
        if stage=='DM3':
            permitted.add(('OPPONENT_BC','science'))
        valid_role=(role,phase['status']) in permitted
        if (not valid_role or config['budget_hypothesis_id']!=stage
                or config.get('AC1_capacity')!=phase['capacity'] or not phase.get('parent_restore_audit')):
            raise ValueError('Measured continuation role or capacity differs')
        phase_capacity({'authorization':authority,'AC1_capacity':config['AC1_capacity']})
        if sha256(root/phase['capacity_receipt']['path'])!=config['AC1_capacity']['receipt_sha256']:
            raise ValueError('Measured capacity evidence bytes changed')
        if stage=='DM2' and not config['engineering_only']:
            if not (config.get('PB2_opponent_panel') == phase.get('frozen_PPO_opponents')
                    == phase['requested_training_league']):
                raise ValueError('DM2 requires the exact user-authorized training opponent panel')
            reference(root, phase['training_admission'])
        if stage=='DM3':
            if role=='OPPONENT_BC':
                if config.get('PB2_supervised_dataset_local')!=phase.get('compiled_supervised_dataset'):
                    raise ValueError('DM3 compiled cohort must match the frozen whole-BO3 dataset')
            else:
                reference(root,phase['opponent_strength_acceptance'])
                if config.get('PB2_opponent_panel')!=phase.get('frozen_PPO_opponents'):
                    raise ValueError('DM3 PPO requires the exact accepted eleven-member league')
                if role=='D':
                    reference(root,phase['real_difference_acceptance'])
    if config.get('engineering_only') != (role == 'engineering'):
        raise ValueError('PB2 scientific/engineering accounting classification differs')
    if role != 'engineering':
        frozen = phase.get('frozen_science_protocol')
        if not frozen or config.get('PB2_science_protocol') != frozen:
            raise ValueError('Measured endpoints and statistical protocol must be frozen before science')
        protocol = reference(root, frozen)
        if role in SUPERVISED_ROLES:
            if not phase.get('supervised_training_admitted'):
                raise ValueError('Real supervised full-game/GPU/cold recovery acceptance required')
            if phase.get('arms',{}).get(role,{}).get('training_finished'):
                raise ValueError('This supervised endpoint is sealed; no further training is admitted')
        elif role in ('C', 'D'):
            if not phase.get('scientific_training_admitted') or not phase.get('PPO_acceptance_complete'):
                raise ValueError('Real protected multi-deck PPO acceptance required')
            if config.get('target_decisions') != protocol['PPO_effective_unique_decisions_per_arm']:
                raise ValueError('PB2 fixed, equal C/D effective-decision endpoint differs')
            if phase.get('arms', {}).get(role, {}).get('training_finished'):
                raise ValueError('This fixed arm endpoint is already sealed')
        elif config.get('PB2_evaluation_case') not in protocol['evaluation_cases']:
            raise ValueError('Unregistered evaluation purpose or sample size')
    return phase


def counter_field(config):
    return 'engineering_run_ids' if config['PB2_role'] == 'engineering' else 'evaluation_run_ids' if config['PB2_role'] == 'evaluation' else 'training_run_ids'


def validate_stage(root, config, policy, state, research, final, *, new=True, run_id=None):
    phase = validate(root, config, state)
    if phase is None:
        return False
    if final or research != (config['PB2_role'] != 'engineering'):
        raise ValueError('PB2 does not authorize the final pool, promotion or submission')
    field = counter_field(config)
    cap = phase['raw_limits'][field.removesuffix('_run_ids')]
    if new and len(phase.get(field, [])) >= cap:
        raise ValueError('PB2 internal raw allowance exhausted; no NT1 automatic increase')
    if not new and run_id not in phase.get(field, []):
        raise ValueError('Unknown existing PB2 raw')
    if research and new and state['budget_used']['executed_research_experiments'] >= policy['budget']['executed_research_experiments_max'] - 6:
        raise ValueError('Original final six research raws remain protected')
    return True


def register(root, config, policy, state, research, final, run_id):
    if not validate_stage(root, config, policy, state, research, final):
        return False
    phase = state['forward_phases'][phase_name(config)]
    phase.setdefault(counter_field(config), []).append(run_id)
    phase.setdefault('role_run_ids', {}).setdefault(config['PB2_role'], []).append(run_id)
    if research:
        state['research_stage']['regular_raw_runs'] += 1
    return True


def limits(root, config, kind, policy=None, state=None):
    phase = validate(root, config, state)
    if phase is None:
        return None
    state = state or read_json(Path(root) / 'research/autonomy/state.json')
    policy = policy or read_json(Path(root) / 'research/autonomy/policy.json')
    used, base = state['budget_used'], phase['baseline_budget_used']
    gpu = used['gpu_job_wall_hours'] - base['gpu_job_wall_hours']
    cpu = used['cpu_job_wall_hours'] - base['cpu_job_wall_hours']
    if min(gpu, cpu) < -1e-9:
        raise ValueError('PB2 cannot decrease original charges')
    if kind not in ('gpu', 'cpu'):
        raise ValueError('Unknown compute account')
    internal = (phase['GPU_hours_max'] - gpu if kind == 'gpu' else phase['CPU_hours_max'] - cpu)
    global_left = policy['budget'][kind + '_job_wall_hours_max'] - used[kind + '_job_wall_hours'] - (8 if kind == 'gpu' else 12)
    remaining = min(internal, phase['combined_hours_max'] - gpu - cpu, global_left) * 3600
    maximum = phase.get('engineering_job_seconds_max',1800) if config['engineering_only'] else 21600 if config['PB2_role'] == 'evaluation' else 28800
    if config['engineering_only'] and maximum not in (1800,3000):
        raise ValueError('PB2 engineering ticket must use its explicit prospective bound')
    cap = config.get('training_wall_seconds', maximum)
    if type(cap) not in (int, float) or not math.isfinite(cap) or not 0 < cap <= maximum:
        raise ValueError('PB2 requires its own bounded original execution ticket')
    return {'job_seconds_max': cap, 'hypothesis_seconds_max': phase['combined_hours_max']*3600,
            'phase_remaining_seconds': max(0, remaining - (300 if kind == 'cpu' else 0))}


def validate_remote(scope, mode, identity):
    from .pb2_server_agent import MEASURED_STORAGE_AUTHORITIES, validate_PB2_preview_scope
    if scope.get('authorization') in MEASURED_STORAGE_AUTHORITIES:
        return validate_PB2_preview_scope(scope,mode,identity)
    if mode != 'derived_scientific' or identity != 'PB2' or scope.get('authorization') != AUTH:
        raise ValueError('PB2 cannot borrow an old stage runtime authority')
    role, engineering = scope.get('learning_role'), scope.get('engineering_only')
    if role not in ('BC', 'OPPONENT_BC', 'C', 'D') or type(engineering) is not bool:
        raise ValueError('PB2 delivered learning role differs')
    target = scope.get('absolute_unique_target')
    if type(target) is not int or (target != 0 if role in SUPERVISED_ROLES else target <= 0):
        raise ValueError('BC earns zero PPO credit; C/D require a fixed positive endpoint')
    if scope.get('CPU_quota_cores') != 4 or scope.get('memory_max_bytes') != 48*2**30:
        raise ValueError('PB2 original per-GPU resource ceiling differs')
    if scope.get('maximum_reliable_commit_gap_seconds') != 800 or scope.get('commit_reserve_seconds') != 60:
        raise ValueError('PB2 reliable checkpoint protection changed')
    if scope.get('total_new_server_growth_ceiling_bytes') != 32*2**30:
        raise ValueError('PB2 cannot borrow NT1 automatic storage expansion')
    growth = scope.get('reserved_future_growth_bytes')
    if type(growth) is not int or not 0 < growth <= (2 if engineering else 4)*2**30:
        raise ValueError('PB2 job growth needs an explicit bounded forecast')
    if not re.fullmatch('[0-9a-f]{64}', scope.get('frozen_input_manifest_sha256', '')):
        raise ValueError('PB2 fixed inputs must be bound before remote admission')
    limit = scope.get('execution_limit_seconds')
    if type(limit) not in (int, float) or not math.isfinite(limit) or not 0 < limit <= (3000 if engineering else 28800):
        raise ValueError('PB2 finite engineering/scientific ticket ceiling differs')
    return limit


def validate_shared(root, config, state):
    if validate(root, config, state) is None:
        return False
    from .pb2_runtime import validate_shared as validate_runtime
    validate_runtime(root, config, state)
    return True
