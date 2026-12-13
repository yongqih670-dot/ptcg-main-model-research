"""Zero-update independent-stage starts from the sealed ORIGINAL TR17-B model."""
import gzip
import hashlib
import io
from pathlib import Path
import random
import numpy as np
import torch
from .io import atomic_json, read_json, sha256, utcnow
from .framework_v2_training import semantic_digest
from .tensor_io import atomic_torch_save
from .tr17_rl_core import load_full_actor, optimizer_for

PARENT_SHA = 'da4c31de80f8d75907ac53fd0f0000d7fc002a655953871b64b6b6be59d9a3fb'
OPTIONS = {'zone_readout': True, 'memory_size': 128, 'heads': 4}


def original_object(root, row):
    ack = row['ack']
    path = (root / row['archive_root'] / ack['archive_relative']).resolve()
    if not path.is_relative_to(root) or path.is_symlink():
        raise ValueError('Parent immutable archive path escaped')
    if path.stat().st_size != ack['storage']['bytes'] or sha256(path) != ack['storage']['sha256']:
        raise ValueError('Parent encoded immutable object differs')
    raw = gzip.decompress(path.read_bytes())
    if len(raw) != ack['bytes'] or hashlib.sha256(raw).hexdigest() != ack['sha256']:
        raise ValueError('Parent original immutable bytes differ')
    return torch.load(io.BytesIO(raw), map_location='cpu', weights_only=False)


def run(config, output):
    if config.get('forward_phase') != 'PB2' or config.get('engineering_only') is not True:
        raise ValueError('Parent initialization is a zero-update engineering case')
    if config.get('optimizer_initialization') != 'fresh_Adam_for_BC_and_fresh_equal_Adam_at_each_PPO_arm_start':
        raise ValueError('Explicit independent-stage optimizer rule must precede any training')
    root, output = Path(config['project_path']).resolve(), Path(output)
    torch.set_num_threads(1)
    from .pb2_scope import reference
    proof = reference(root, config['parent_full_state_audit'])
    catalog = reference(root, config['parent_archive_catalog'])
    binding = reference(root, config['parent_binding'])
    if (not proof['complete'] or proof['actual_unique'] != 939244 or proof['latest_pending_decisions'] != 0
            or not proof['two_recovery_points_retained'] or proof['latest_point'] != binding['latest_point']):
        raise ValueError('Only sealed complete ORIGINAL B v120 may initialize PB2')
    if not catalog['all_full_raw_and_encoded_SHA256_verified']:
        raise ValueError('Complete original parent hash/ACK proof is required')
    objects = {row['sha256']: row for row in catalog['objects']}
    point = proof['latest_point']
    model_object = original_object(root, objects[point['model']['object']['sha256']])
    tail = original_object(root, objects[point['tail']['sha256']])
    if (tail.get('partial_ppo') or tail['version'] != 120 or tail['unique_PPO_trained_decisions'] != 939244
            or tail['model_state_revision'] != 657 or tail['archive_state']['live_expected']):
        raise ValueError('Original parent has a different version/revision/pending state')
    model, _, inheritance = load_full_actor(root / config['bundle_path'], PARENT_SHA,
                                            reset_value=False, model_extensions=OPTIONS)
    if semantic_digest(model.state_dict()) != semantic_digest(model_object['model']):
        raise ValueError('Any inherited actor/GRU/value tensor differs from the full original state')
    outputs = {}
    origins = [('C', config['PPO_seed']), ('BC', config['BC_seed'])]
    if config.get('opponent_BC_seed') is not None:
        origins.append(('OPPONENT_BC', config['opponent_BC_seed']))
    for role, seed in origins:
        random.seed(seed)
        np.random.seed(seed)
        torch.manual_seed(seed)
        settings = config['ppo'] if role == 'C' else config['bc']
        optimizer = optimizer_for(model, settings['actor_learning_rate'], settings['value_head_learning_rate'])
        if optimizer.state_dict()['state']:
            raise ValueError('An independent-stage optimizer must start empty')
        rng = {'python': random.getstate(), 'numpy': np.random.get_state(),
               'torch': torch.get_rng_state().clone(), 'cuda': []}
        value = {'model': model.state_dict(), 'optimizer': optimizer.state_dict(), 'rng': rng,
                 'cpu_sampler_rng': rng['torch'].clone(), 'version': 0, 'model_state_revision': 0,
                 'trained_decisions': 0, 'unique_PPO_trained_decisions': 0, 'next_series_id': 0,
                 'updates': [], 'partial_ppo': None, 'inherited_pending_remaining': 0,
                 'PB2_role': role, 'decision_namespace': 'PB2-' + role + '-engineering-' + output.name,
                 'model_extensions': OPTIONS, 'model_schema': model.metadata(),
                 'parent_lineage_effective_unique': 939244, 'parent_lineage_model_revision': 657,
                 'parent_full_state_audit': config['parent_full_state_audit'],
                 'original_parent_Adam_preserved_in_archive_not_used_by_new_stage': True,
                 'optimizer_initialization': config['optimizer_initialization'],
                 'GPU_rng_initialized_from_frozen_seed_on_first_admitted_GPU_start': True,
                 'new_sampling_seed': seed, 'PPO_effective_unique_credit_from_BC': 0}
        path = output / ('fork-' + role + '.pt')
        atomic_torch_save(path, value, replace=False)
        restored = torch.load(path, map_location='cpu', weights_only=False)
        if semantic_digest(restored) != semantic_digest(value):
            raise ValueError('Independent complete-state CPU fork did not restore exactly')
        outputs[role] = {'path': path.relative_to(root).as_posix(), 'sha256': sha256(path),
                         'bytes': path.stat().st_size, 'complete_state_semantic_sha256': semantic_digest(value),
                         'actor_value_semantic_sha256': semantic_digest(value['model']), 'new_optimizer_states': 0}
    atomic_json(output / 'metrics.json', {'at': utcnow(), 'complete': True, 'original_full_parent_exact': True,
                'inheritance': inheritance, 'outputs': outputs, 'optimizer_steps_executed': 0,
                'scientific_decision_credit': 0, 'no_NT1_state_used': True,
                'D_must_start_from_sealed_real_BC_endpoint_never_engineering_clone': True})


def from_sealed_supervised(root, output, config, complete_state):
    """Construct D's first PPO origin; retain the complete BC state separately."""
    root, output = Path(root).resolve(), Path(output)
    from .pb2_scope import reference
    state = read_json(root / 'research/autonomy/state.json')
    arm = state['forward_phases']['PB2'].get('arms', {}).get('D', {})
    if arm.get('latest_scientific_source') or arm.get('positive_optimizer_state_exists'):
        raise ValueError('D already has scientific state; only latest complete continuation is permitted')
    proof = reference(root, config['sealed_BC_endpoint'])
    if (proof.get('complete') is not True or proof.get('engineering_only') is not False
            or proof.get('learning_role') != 'BC' or proof.get('PPO_effective_unique_credit') != 0
            or not proof.get('all_full_hash_ACKs_verified') or not proof.get('two_recovery_points_verified')):
        raise ValueError('D needs a sealed real scientific BC endpoint and complete recovery proof')
    complete_state = dict(complete_state)
    recorded_digest = complete_state.pop('state_semantic_sha256', None)
    actual_digest = semantic_digest(complete_state)
    if (recorded_digest is not None and recorded_digest != actual_digest) or actual_digest != proof['full_state_semantic_sha256']:
        raise ValueError('Complete original BC state differs from the sealed endpoint')
    if (complete_state.get('PB2_arm') != 'BC' or checkpoint_credit(complete_state) != 0
            or complete_state.get('partial_ppo') or not complete_state['supervised_state']['finished']):
        raise ValueError('Incomplete or cross-role state cannot initialize D')
    if (complete_state.get('supervised_latest_validation') or {}).get('source_model_revision') != complete_state['model_state_revision']:
        raise ValueError('D requires the final same-model validation receipt, not an earlier pilot result')
    if proof['supervised_dataset_manifest'] != config['supervised_dataset_manifest']:
        raise ValueError('Cannot select a different BC checkpoint or demonstration cohort for D')
    bundle = root / config['bundle_path']
    model, _, _ = load_full_actor(bundle, proof['exported_model_sha256'], reset_value=False, model_extensions=OPTIONS)
    if semantic_digest(model.state_dict()) != semantic_digest(complete_state['model']):
        raise ValueError('D must inherit every actual sealed BC actor/GRU/value tensor')
    settings, seed = config['ppo'], config['PPO_seed']
    optimizer = optimizer_for(model, settings['actor_learning_rate'], settings['value_head_learning_rate'])
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    rng = {'python': random.getstate(), 'numpy': np.random.get_state(), 'torch': torch.get_rng_state().clone(), 'cuda': []}
    value = {'model': model.state_dict(), 'optimizer': optimizer.state_dict(), 'rng': rng,
             'cpu_sampler_rng': rng['torch'].clone(), 'version': 0, 'model_state_revision': 0,
             'trained_decisions': 0, 'unique_PPO_trained_decisions': 0, 'next_series_id': 0,
             'updates': [], 'partial_ppo': None, 'inherited_pending_remaining': 0,
             'PB2_role': 'D', 'decision_namespace': 'PB2-D-original-science-origin',
             'model_extensions': OPTIONS, 'model_schema': model.metadata(),
             'parent_lineage_effective_unique': 939244, 'parent_lineage_model_revision': 657,
             'sealed_BC_source': config['sealed_BC_endpoint'],
             'optimizer_initialization': 'fresh_Adam_for_BC_and_fresh_equal_Adam_at_each_PPO_arm_start',
             'GPU_rng_initialized_from_frozen_seed_on_first_admitted_GPU_start': True,
             'new_sampling_seed': seed, 'PPO_effective_unique_credit_from_BC': 0}
    path = output / 'fork-D.pt'
    atomic_torch_save(path, value, replace=False)
    restored = torch.load(path, map_location='cpu', weights_only=False)
    if semantic_digest(restored) != semantic_digest(value):
        raise ValueError('D zero-new-PPO complete origin does not restore exactly')
    return {'path': path.relative_to(root).as_posix(), 'sha256': sha256(path), 'bytes': path.stat().st_size,
            'full_state_semantic_sha256': semantic_digest(value), 'all_real_BC_model_tensors_inherited': True,
            'fresh_PPO_optimizer_same_rule_as_C': True, 'old_BC_optimizer_and_costs_preserved_in_original_archive': True,
            'new_PPO_decision_credit': 0, 'optimizer_steps_executed': 0}


def checkpoint_credit(value):
    from .ppo_accounting import checkpoint_decisions
    return checkpoint_decisions(value)
