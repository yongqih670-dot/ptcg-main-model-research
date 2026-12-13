"""Admission of PB2's own frozen source package and protected server role."""
from pathlib import Path
from .io import read_json, sha256
from .pb2_framework import validate_manifest_local, validate_report
from .pb2_prepare import validate_local


def validate_shared(root, config, state):
    validate_manifest_local(root, config)
    validate_local(root, config, state=state)
    from .resource_profile import limits
    limits(config['server_resource_profile'])
    resource = config['server_resource_profile']
    if (resource['cpu_quota_cores'] > 4 or resource['memory_max_bytes'] > 48*2**30
            or config.get('gpu_index') not in (4, 5, 6, 7) or config.get('sampling_device') != 'cpu'):
        raise ValueError('PB2 cannot increase original per-GPU hardware or change numerical sampling')
    from .shared_capacity import validate
    validate(config['shared_capacity'])
    from .pb2_scope import phase_name
    phase = state['forward_phases'][phase_name(config)]
    constraints = phase['server_preparation_constraints']
    if config['PB2_total_new_server_growth_ceiling_bytes'] != constraints['prospective_new_server_growth_GiB_max']*2**30:
        raise ValueError('PB2 measured new-data growth envelope differs')
    if not config['engineering_only']:
        role = config['PB2_learning_role']
        ref = phase['supervised_difference_acceptance' if role in ('BC', 'OPPONENT_BC') else 'real_difference_acceptance']
        if config.get('PB2_acceptance_bundle') != ref or sha256(Path(root) / ref['path']) != ref['sha256']:
            raise ValueError('PB2 requires its own real BC/PPO/data/opponent difference acceptance')
        report = validate_report(read_json(Path(root) / ref['path']), role)
        bound=validate_manifest_local(root,config)
        if report['framework_v3_manifest_sha256'] != bound.get('reused_numerical_runtime_sha256',config['framework_v3_manifest']['sha256']):
            raise ValueError('Actual accepted PB2 runtime differs from this job')
