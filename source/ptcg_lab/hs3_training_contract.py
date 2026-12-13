"""Identity-bound admission for the HS3 workload of the PF1 background service."""
from .io import read_json, sha256
from .server_workspace import inside

WORKLOAD = 'HS3_supervised_branch_value_v1'
WORKER = 'scripts/hs3_branch_training_worker.py'


def read_bound(root, reference):
    path = inside(root, root / reference['path'])
    if sha256(path) != reference['sha256']:
        raise ValueError(f"Frozen file changed: {reference['path']}")
    return path


def verify_admission(control, parameters):
    if parameters['workload'] != WORKLOAD or parameters['case'] != 'HS3_branch_training':
        raise ValueError('Unregistered branch-value workload')
    scope = read_json(read_bound(control, parameters['hs3_contract']))
    bound = {k: v for k, v in parameters.items() if k != 'hs3_contract'}
    if scope['parameters'] != bound or scope['schema'] != 'HS3_parallel_training_admission_v1':
        raise ValueError('The background job differs from its enrolled ticket')
    approval = read_json(read_bound(control, scope['authority']))
    caps = approval['forward_bounds']
    if (not approval['direct_human_message_id'] or approval['phase'] != 'HS3'
            or parameters['engineering_only'] is not False or len(parameters['parallel_gpus']) != 2
            or parameters['job_seconds_max'] > caps['max_training_ticket_seconds']
            or parameters['hs1_storage_profile']['hard_max_bytes'] > caps['hard_server_bytes']
            or scope['reserved_GPU_device_seconds'] != 2*parameters['job_seconds_max']):
        raise ValueError('The current HS3 authorization does not cover the ticket')
    if scope['reserved_GPU_device_seconds'] > caps['training_GPU_device_seconds']:
        raise ValueError('Insufficient authorized GPU card seconds')
    if parameters['hs1_storage_profile']['authority'] != scope['authority']:
        raise ValueError('The storage profile is from a different study')
    refs = [parameters['protocol'], parameters['dataset'], parameters['parallel_arena_library'],
            scope['source_qualification'], *parameters['source_hashes']]
    if parameters.get('resume'):
        refs += [parameters['resume']['state'], parameters['resume']['durable_receipt']]
    for reference in refs:
        read_bound(control, reference)
    qualification = read_json(read_bound(control, scope['source_qualification']))
    for key in ('accepted', 'same_input_PPO_and_Adam', 'fixed_VRAM_residency',
                'two_cold_recoveries', 'disconnect_exit_and_local_return'):
        if qualification[key] is not True:
            raise ValueError(f'Incomplete reused framework evidence: {key}')
    if (qualification['parallel_gpus'] != parameters['parallel_gpus']
            or qualification['parallel_arena_library']['sha256'] != parameters['parallel_arena_library']['sha256']
            or qualification.get('CPU_cores', 2) != parameters['CPU_cores']
            or qualification.get('parallel_cpu_profile') != parameters.get('parallel_cpu_profile')):
        raise ValueError('Exact framework GPU, per-card memory or CPU binding differs')
    from .pf1_background import validate_parallel_selection
    validate_parallel_selection(scope, parameters, qualification)
    return scope
