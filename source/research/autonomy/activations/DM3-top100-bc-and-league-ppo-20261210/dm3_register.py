"""Register and execute the bounded native BC and PPO tickets for DM3."""
import argparse
import base64
import copy
import hashlib
import json
import math
import os
import random
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from dm3_common import (AUTONOMY, BC_MODEL, BC_ORIGIN, D1, DM2, GIB, KEY, PARENT, PARENT_BUNDLE,
                        PARENT_MODEL, ROOT, STAGE, deck, deck_hash, exclusive, idle, load, publish,
                        ref, save, utcnow, verify)
from dm2_register import source_binding
from ptcg_lab.active_clock import AUTH as CLOCK_AUTH
from ptcg_lab.io import atomic_json
from ptcg_lab.pb2_bc_cadence import SPEC as BATCH_CADENCE
from ptcg_lab.pb2_framework import AC1_ORIGINAL_RUNTIME
from ptcg_lab.pb2_input_bundle import build, install
from ptcg_lab.pb2_league import FIXED_WEIGHTS
from ptcg_lab.pb2_scope import validate_shared, validate_stage
from ptcg_lab.pb2_server import input_objects, missing_cached_input_uploads, trial_source_files
from ptcg_lab.pb2_server_agent import DM3_AUTH, DM3_TARGET, pack_initialization, unpack_initialization


BC_ROLE = 'OPPONENT_BC'
SEED = 2026121004
BC_SETTINGS = {'epochs': 1, 'actor_learning_rate': 3e-5, 'value_head_learning_rate': 1e-4,
               'max_grad_norm': .5, 'target_nonforced_per_batch': 256}
RUNTIME_CHANGES = {
    'ptcg_lab/pb2_server.py', 'ptcg_lab/pb2_server_agent.py', 'ptcg_lab/pb2_scope.py',
    'ptcg_lab/pb2_framework.py', 'ptcg_lab/pb2_prepare.py', 'ptcg_lab/pb2_support.py',
    'ptcg_lab/tr17_policy_extensions.py', 'ptcg_lab/pb2_bc_train.py', 'ptcg_lab/pb2_bc_objective.py', 'ptcg_lab/pb2_bc_cursor.py',
    'ptcg_lab/server_workspace.py', 'ptcg_lab/pb2_outbox.py',
}


def bundle_origin(recipe):
    import torch
    from ptcg_lab.framework_v2_training import semantic_digest
    from ptcg_lab.tensor_io import atomic_torch_save
    from ptcg_lab.tr17_rl_core import load_full_actor, optimizer_for

    model, _, _ = load_full_actor(BC_ORIGIN, BC_MODEL, reset_value=False, model_extensions=recipe['model_extensions'])
    random.seed(SEED)
    np.random.seed(SEED)
    torch.manual_seed(SEED)
    optimizer = optimizer_for(model, BC_SETTINGS['actor_learning_rate'], BC_SETTINGS['value_head_learning_rate'])
    rng = dict(python=random.getstate(), numpy=np.random.get_state(), torch=torch.get_rng_state().clone(), cuda=[])
    value = dict(model=model.state_dict(), optimizer=optimizer.state_dict(), rng=rng, cpu_sampler_rng=rng['torch'].clone(),
                 version=0, model_state_revision=0, trained_decisions=0, unique_PPO_trained_decisions=0,
                 next_series_id=0, updates=[], partial_ppo=None, inherited_pending_remaining=0,
                 PB2_role=BC_ROLE, PB2_arm=BC_ROLE, decision_namespace='DM3-BC-original-origin',
                 model_extensions=recipe['model_extensions'], model_schema=model.metadata(),
                 parent_lineage_effective_unique=939244, parent_lineage_model_revision=657,
                 original_parent_Adam_preserved_in_archive_not_used_by_new_stage=True,
                 optimizer_initialization='fresh_Adam_for_DM3_actor_only_BC',
                 GPU_rng_initialized_from_frozen_seed_on_first_admitted_GPU_start=True, new_sampling_seed=SEED,
                 PPO_effective_unique_credit_from_BC=0)
    fork = STAGE / 'ORIGINAL_BC_ZERO.pt'
    if not fork.exists():
        atomic_torch_save(fork, value)
    restored = torch.load(fork, map_location='cpu', weights_only=False)
    semantic = semantic_digest(value)
    if semantic_digest(restored) != semantic or restored['optimizer']['state']:
        raise ValueError('DM3 original model, independent Adam or RNG differs on cold load')
    return {**ref(fork), 'bytes': fork.stat().st_size, 'complete_state_semantic_sha256': semantic,
            'actor_value_semantic_sha256': semantic_digest(value['model']), 'new_optimizer_states': 0}


def bind_parent(phase):
    from ptcg_lab.pb2_parent import original_object
    from ptcg_lab.framework_v2_training import semantic_digest

    arm = phase['arms']['D']
    original = load(verify(arm['latest_state_seal']))
    restored = source_binding(PARENT, verify(arm['latest_state_seal']), verify(arm['latest_archive_catalog']))
    point = restored['source_v2']['point']
    catalog = {row['sha256']: row for row in load(verify(arm['latest_archive_catalog']))['objects']}
    value = {**original_object(ROOT, catalog[point['model']['object']['sha256']]),
             **original_object(ROOT, catalog[point['tail']['sha256']])}
    if (len(value['updates']) != 12 or value['version'] != 12 or value['trained_decisions'] != 98389
            or value.get('partial_ppo') or ref(PARENT_BUNDLE / 'model.pt')['sha256'] != PARENT_MODEL
            or deck_hash(deck(PARENT_BUNDLE / 'deck.csv')) != D1):
        raise ValueError('DM2 v12 is not the exact scientific parent')
    proof = STAGE / 'DM2_ORIGIN_FULL_STATE.json'
    save(proof, {'at': utcnow(), 'source_run_id': PARENT.name, 'parent_seal': arm['latest_state_seal'],
                 'archive_catalog': arm['latest_archive_catalog'], 'parent_point': point,
                 'parent_update_version': 12, 'parent_effective_unique': 98389,
                 'parent_revision': value['model_state_revision'], 'parent_pending': original['latest_pending_decisions'],
                 'parent_actor': ref(PARENT_BUNDLE / 'model.pt'), 'own_deck_sha256': D1,
                 'verified_as_original_complete_scientific_state': True,
                 'semantic_model': semantic_digest(value['model']), 'semantic_Adam': semantic_digest(value['optimizer']),
                 'semantic_RNG': semantic_digest(value['rng']), 'semantic_sampler': semantic_digest(value['cpu_sampler_rng'])})
    return ref(proof)


def initial_prepare(state):
    began = time.monotonic()
    phase = state['forward_phases'][KEY]
    if phase.get('protocol'):
        return
    history = load(PARENT / 'config.json')
    recipe = load(ROOT / history['training_config_template'])
    completion = load(verify(phase['supervised_completion']))
    ds = load(verify(completion['dataset']))
    source_map = STAGE / 'SUPERVISED_INPUT_MAP.json'
    save(source_map, {'files': load(verify(completion['source_map']))})
    proof_cpu = STAGE / 'PACKED_TEACHER_CPU_ACCEPTANCE.json'
    if not load(proof_cpu)['complete']:
        raise ValueError('Actual CPU scalar and packed teacher comparison did not pass')
    own = {BC_ROLE: deck_hash(deck(BC_ORIGIN / 'deck.csv'))}
    dataset_ref = {'path': 'inputs/DM3-OPPONENT-BC.json', 'sha256': completion['dataset']['sha256']}
    recipe.update(PB2_arm=BC_ROLE, PB2_native_acceptance=False, target_decisions=0,
                  bundle_path=BC_ORIGIN.relative_to(ROOT).as_posix(), parent_model_sha256=BC_MODEL,
                  seed=SEED, own_deck_bindings=own, bc=BC_SETTINGS, supervised_dataset_manifest=dataset_ref,
                  BC_stop_after_training_BO3=ds['train_complete_BO3'], BC_profiled_maximum_batch_seconds=600,
                  BC_batch_aware_checkpoint_reserve=BATCH_CADENCE,
                  BC_validation_episode_ids=sorted(row['episode_id'] for row in ds['validation_groups']),
                  league={'weights': FIXED_WEIGHTS, 'fixed_opponents': []})
    origin = bundle_origin(recipe)
    phase['parent_restore_audit'] = bind_parent(phase)
    protocol = STAGE / 'PROTOCOL.json'
    save(protocol, {'at': utcnow(), 'authority': DM3_AUTH, 'original_DM2': phase['parent_restore_audit'],
                    'dataset': completion['dataset'], 'PPO_effective_unique_decisions_per_arm': DM3_TARGET,
                    'inherited_training_seed': load(ROOT / history['training_config_template'])['seed'],
                    'inherited_PPO_settings': recipe['ppo'], 'parent_PPO_effective_unique': 98389,
                    'BC_settings': {BC_ROLE: BC_SETTINGS}, 'BC_seeds': {BC_ROLE: SEED},
                    'BC_stop_points': {BC_ROLE: [ds['train_complete_BO3']]},
                    'BC_validation_episode_ids': {BC_ROLE: recipe['BC_validation_episode_ids']},
                    'supervised_dataset_manifests': {BC_ROLE: dataset_ref}, 'BC_actor_only_full_parameters': True,
                    'BC_data_order': 'Frozen whole-game cursor and seed', 'heldout': phase['holdout'],
                    'separate_BC_and_PPO_RNG_and_Adam': True, 'remote_cadence': history['framework_v2_checkpoint_cadence'],
                    'evaluation_cases': [], 'Kaggle_upload': False})
    inputs = STAGE / 'FROZEN_BC_INPUTS.json'
    save(inputs, {'at': utcnow(), 'own_deck_bindings': own, 'dataset': completion['dataset'],
                  'source_model': ref(BC_ORIGIN / 'model.pt'), 'origin': origin})
    template = STAGE / 'BC_NATIVE_RECIPE.json'
    save(template, recipe)
    accept = STAGE / 'BC_INLINE_DIFFERENCE_ADMISSION.json'
    save(accept, {'at': utcnow(), 'complete': True, 'scientific_decision_credit': 0,
                  'accepted_learning_roles': [BC_ROLE], 'framework_v3_manifest_sha256': AC1_ORIGINAL_RUNTIME,
                  'changed_public_support_CPU_gradient_and_cold_verified': True,
                  'inherited_GPU_BC_full_game_optimizer_and_cold_evidence_reused': True,
                  'changed_input_full_CPU_GPU_parity_enforced_before_first_optimizer': True,
                  'all_positive_states_latest_only_with_two_recovery_points': True,
                  'actual_new_CPU_gradient_and_inference': ref(proof_cpu),
                  'actual_original_CPU_zero_Adam_all_RNG': origin,
                  'original_GPU_BC_evidence': state['forward_phases']['PB1']['supervised_difference_acceptance'],
                  'original_numerical_admission_path': ref(DM2 / 'DM2_REAL_D1_ACCEPTANCE.json'),
                  'new_GPU_parity_and_optimizer_evidence': 'Pending actual inline before training; no GPU claim'})
    phase.update(protocol=ref(protocol), frozen_science_protocol=ref(protocol),
                 supervised_training_admitted=True, supervised_difference_acceptance=ref(accept),
                 compiled_supervised_dataset=completion['dataset'], supervised_source_map=ref(source_map),
                 BC_recipe=ref(template), BC_frozen_inputs=ref(inputs), active_clock_authorization=CLOCK_AUTH,
                 engineering_job_seconds_max=3000, server_preparation_constraints={'prospective_new_server_growth_GiB_max': 32})
    phase['arms'][BC_ROLE] = {'initial_CPU_origin': origin, 'positive_optimizer_state_exists': False,
                             'training_finished': False}
    support_seconds = time.monotonic() - began + load(proof_cpu)['wall_seconds'] + 20
    state['budget_used']['cpu_job_wall_hours'] += support_seconds / 3600
    receipt = STAGE / 'BC_LOCAL_PREPARATION_CHARGE.json'
    save(receipt, {'at': utcnow(), 'CPU_seconds': support_seconds,
                   'includes': [ref(proof_cpu), ref(protocol), ref(accept)],
                   'other_energy_and_ledger_preparation_allowance_seconds': 20, 'GPU_seconds': 0})
    phase.setdefault('support_CPU_receipts', []).append(ref(receipt))
    publish(state, 'Frozen DM3 BC zero origin and whole-game computation verified on CPU.')


def runtime(config):
    historical = load(PARENT / 'config.json')
    old = load(verify(historical['framework_v3_manifest']))
    allowlist = load(verify(historical['AC1_source_allowlist']))
    additions = {'ptcg_lab/dm3_teacher_batch.py', 'ptcg_lab/dm3_staging.py', 'ptcg_lab/pf1_capacity_scan.py'} - set(old['runtime_sources'])
    for name in additions:
        allowlist[name] = ref(ROOT / name)['sha256']
    allowed_file = STAGE / 'NATIVE_SOURCE_ALLOWLIST_EQUIVALENT_CENSUS.json'
    if not allowed_file.exists():
        save(allowed_file, allowlist)
    config['AC1_source_allowlist'] = ref(allowed_file)
    package = trial_source_files(ROOT, ROOT, config)
    hashes = {name: hashlib.sha256(data).hexdigest() for name, data in package.items()}
    deltas = {name for name, prior in old['runtime_sources'].items() if hashes.get(name) != prior}
    if deltas - RUNTIME_CHANGES or set(hashes) - set(old['runtime_sources']) != additions:
        raise ValueError(f'Unexpected change to accepted runtime: {sorted(deltas - RUNTIME_CHANGES)}')
    old.pop('DM2_authority', None)
    old.update(DM3_authority=DM3_AUTH, runtime_sources=hashes,
               DM3_reviewed_changed_sources=sorted(deltas | additions))
    file = STAGE / 'NATIVE_RUNTIME_EQUIVALENT_CENSUS_AND_ARCHIVE.json'
    if file.exists() and load(file) != old:
        raise ValueError('Native DM3 runtime source changed after registration')
    if not file.exists():
        save(file, old)
    config['framework_v3_manifest'] = ref(file)
    return package


def transport_preflight(config, package, objects, mappings, recipe):
    proof = STAGE / 'BC_TRANSPORT_PREFLIGHT.json'
    delivery = STAGE / 'BC_TAR_DELIVERY.json'
    original = dict(objects)
    fork = config['PB2_fork_input']
    original[fork['sha256']] = ROOT / fork['path']
    if not delivery.exists():
        built = build(original, STAGE / 'BC_INPUT_SHARDS')
        local = [{'path': ref(Path(item['local_path']))['path'], 'sha256': item['sha256'], 'bytes': item['bytes']}
                 for item in built['shards']]
        for item in built['shards']:
            item.pop('local_path')
        save(delivery, {'spec': built, 'local_shards': local})
    config['PB2_input_bundle_delivery'] = ref(delivery)
    bound = load(delivery)
    if {row['sha256']: row['bytes'] for row in bound['spec']['original_files']} != {
        h: path.stat().st_size for h, path in original.items()
    }:
        raise ValueError('Prepared transfer shards differ from the frozen original inputs')
    if not proof.exists():
        test = STAGE / 'BC_TRANSPORT_ROUNDTRIP'
        test.mkdir()
        for record in bound['local_shards']:
            shutil.copyfile(ROOT / record['path'], test / (record['sha256'] + '.blob'))
        received = install(test, bound['spec'], test / 'COMPLETE.json')
        for entry in test.iterdir():
            if not entry.is_file() or entry.is_symlink() or entry.resolve().parent != test.resolve():
                raise ValueError('Roundtrip generated an unexpected directory entry')
            entry.unlink()
        test.rmdir()
        wrapper = b'from ptcg_lab.pb2_server_worker import main\nmain()\n'
        sources = {**package, 'training_check.py': wrapper, 'training_worker.py': wrapper}
        transfer = {name: {'base64': base64.b64encode(data).decode(), 'sha256': hashlib.sha256(data).hexdigest()}
                    for name, data in sources.items()}
        payload = json.dumps({'files': bound['spec']['shards'], 'file_map': mappings,
                              'PB2_input_bundles': bound['spec'], 'training_config': recipe},
                             separators=(',', ':')).encode()
        request = {'files': transfer, 'manifest_base64': base64.b64encode(payload).decode(),
                   'manifest_sha256': hashlib.sha256(payload).hexdigest()}
        encoded = pack_initialization(request)
        length = len(json.dumps(encoded, separators=(',', ':')).encode())
        if length >= 1800 * 2**10 or unpack_initialization(encoded) != request:
            raise ValueError('Exact-byte source/manifest codec roundtrip failed or has too little frame headroom')
        save(proof, {'at': utcnow(), 'all_inputs_sha256_roundtrip': received, 'sample_frame_bytes': length,
                     'original_files': len(original), 'original_bytes': bound['spec']['total_original_bytes'],
                     'delivery': ref(delivery), 'new_GPU_seconds': 0})


def capacity(config, phase, label, byte_forecast):
    sys.path.insert(0, str(ROOT / 'scripts'))
    from ac1_register import observe
    observed = observe(config)
    if observed['owned_running_services']:
        raise ValueError('An owned server service remains active')
    gpus = {int(parts[0]): parts for row in observed['authorized_gpu_capacity']
            for parts in ([value.strip() for value in row.split(',')],)}
    idle_indices = [i for i in (6, 7, 4, 5) if int(gpus[i][3]) <= 64 and int(gpus[i][4]) <= 1]
    selected = idle_indices[0] if idle_indices else 6
    used = sum(observed['owned_workspace_bytes_by_root']) + 256 * 2**20
    cap = math.ceil((used + 1.3 * byte_forecast + GIB) / GIB) * GIB
    if cap - used > min(32 * GIB, observed['server_free_bytes'] - 20 * GIB):
        raise OSError('Measured DM3 HDD4 growth would cross the protected 20 GiB')
    receipt = STAGE / f'SERVER_CAPACITY_{label}.json'
    save(receipt, {**observed, 'at': utcnow(), 'used_with_margin_bytes': used, 'hard_max_bytes': cap,
                   'forecast_growth_bytes': byte_forecast, 'protected_free_bytes': 20 * GIB,
                   'preview_GPU_index': selected, 'read_only_idle_GPU_indices': idle_indices,
                   'real_service_GPU_must_be_idle_immediately_before_launch': True})
    config.update(gpu_index=selected, gpu_uuid=gpus[selected][1],
                  AC1_capacity={'observed_bytes': used, 'physical_free_bytes': observed['server_free_bytes'],
                                'hard_max_bytes': cap, 'receipt_sha256': ref(receipt)['sha256']})
    phase.update(capacity=config['AC1_capacity'], capacity_receipt=ref(receipt))


def prepare_BC(state, phase, config):
    arm = phase['arms'][BC_ROLE]
    config.update(PB2_arm=BC_ROLE, PB2_role=BC_ROLE, PB2_learning_role=BC_ROLE,
                  PB2_frozen_input_manifest=phase['BC_frozen_inputs'],
                  PB2_supervised_dataset_local=phase['compiled_supervised_dataset'],
                  PB2_supervised_source_map=phase['supervised_source_map'],
                  PB2_acceptance_bundle=phase['supervised_difference_acceptance'], target_decisions=0,
                  training_config_template=phase['BC_recipe']['path'],
                  training_config_template_sha256=phase['BC_recipe']['sha256'])
    if arm.get('latest_scientific_source'):
        source = ROOT / 'runs' / arm['latest_scientific_source']
        config.update(source_binding(source, verify(arm['latest_state_seal']), verify(arm['latest_archive_catalog'])))
        capsule = ROOT / 'runs' / arm['original_input_capsule'] / 'remote-training-manifest.json'
        config['PB2_input_capsule'] = {'run_id': capsule.parent.name, 'manifest_sha256': ref(capsule)['sha256']}
    else:
        config['PB2_fork_input'] = arm['initial_CPU_origin']
        previous = phase['training_run_ids'][-1] if phase['training_run_ids'] else None
        if phase.get('BC_verified_input_capsule'):
            capsule=load(verify(phase['BC_verified_input_capsule']))
            if previous != capsule['cached_inputs']['run_id']:
                raise ValueError('A later BC ticket must be sealed/reconciled before any zero-origin admission')
            config['PB2_input_capsule']=capsule['cached_inputs']
        elif phase.get('original_pre_service_termination'):
            original=load(verify(phase['original_pre_service_termination']))
            if previous != original['prior_staged_inputs']['run_id']:
                raise ValueError('A later BC ticket requires its own terminal proof')
            config['DM3_original_pre_service_termination'] = phase['original_pre_service_termination']
        elif previous is not None:
            raise ValueError('An already registered BC trajectory may not silently restart from zero')
    # Up to 3 hours for the first bounded segment, aiming for the 1.5h full-pass target.
    # Retain room for the measured DM2-like 12h PPO and the independent engineering gate.
    config['training_wall_seconds'] = 10800
    return config


def prepare_PPO(state, phase, config, engineering, number):
    if not load(verify(phase['opponent_strength_acceptance']))['passes_strength_gate']:
        raise ValueError('DM3 PPO requires the accepted 40-BO3 Excadrill strength gate')
    if not engineering:
        verify(phase['real_difference_acceptance'])
    arm = phase['arms']['D']
    source = ROOT / 'runs' / arm['latest_scientific_source']
    if engineering and source != PARENT:
        raise ValueError('The disposable recovery audit starts from original DM2 v12')
    restored = source_binding(source, verify(arm['latest_state_seal']), verify(arm['latest_archive_catalog']))
    if restored['source_v2']['point']['cursor']['trained_decisions'] >= DM3_TARGET:
        raise ValueError('The full effective endpoint already reached the authorized threshold')
    base_config = load(PARENT / 'config.json')
    recipe = load(ROOT / base_config['training_config_template'])
    league = load(verify(phase['frozen_PPO_opponents']))
    recipe.update(bundle_path=PARENT_BUNDLE.relative_to(ROOT).as_posix(), parent_model_sha256=PARENT_MODEL,
                  own_deck_bindings={'D': D1}, target_decisions=DM3_TARGET, PB2_native_acceptance=engineering)
    recipe['league']['fixed_opponents'] = league['opponents']
    recipe['league']['weights'] = league['mixture']
    stage = 'ppo-engineering' if engineering else 'ppo-science'
    path = STAGE / f'NATIVE_{stage}_{number:02d}.json'
    save(path, recipe)
    inputs = STAGE / 'FROZEN_PPO_INPUTS.json'
    if not inputs.exists():
        save(inputs, {'at': utcnow(), 'own_deck_bindings': {'D': D1}, 'sealed_origin': phase['parent_restore_audit'],
                      'frozen_opponents': phase['frozen_PPO_opponents'], 'bundle': ref(PARENT_BUNDLE / 'spec.json'),
                      'supervised_training_weights_not_used_as_learner': True, 'no_engineering_adoption': True})
    policy = load(AUTONOMY / 'policy.json')['budget']
    used = state['budget_used']['gpu_job_wall_hours']
    left = min(phase['GPU_hours_max'] - (used - phase['baseline_budget_used']['gpu_job_wall_hours']),
               policy['gpu_job_wall_hours_max'] - 8 - used)
    wall = 3000 if engineering else min(28800, math.floor(left*3600 - 90))
    if wall < 1800 or wall > left * 3600:
        raise ValueError('An independent protected PPO ticket no longer fits the DM3 GPU allowance')
    config.update(**restored, PB2_arm='D', PB2_learning_role='D', PB2_role='engineering' if engineering else 'D',
                  PB2_opponent_panel=phase['frozen_PPO_opponents'], PB2_frozen_input_manifest=ref(inputs),
                  training_config_template=ref(path)['path'], training_config_template_sha256=ref(path)['sha256'],
                  target_decisions=DM3_TARGET, training_wall_seconds=wall, reserved_future_bytes=(2 if engineering else 4)*GIB,
                  engineering_only=engineering, primary_change='DM3 from original DM2 v12 on frozen exact eleven-opponent league',
                  success_criteria='Zero-update actual native difference check or fixed scientific +65536 complete first-epoch exposures.')
    if engineering:
        config['PB2_engineering_case'] = 'collect'
        config['inline_archive_postflight'] = False
        config['PB2_input_capsule'] = base_config['PB2_input_capsule']
    else:
        config['PB2_acceptance_bundle'] = phase['real_difference_acceptance']
        previous_inputs = phase['role_run_ids']['engineering'][-1]
        config['PB2_input_capsule'] = {'run_id': previous_inputs,
                                      'manifest_sha256': ref(ROOT / 'runs' / previous_inputs / 'remote-training-manifest.json')['sha256']}
    aged = load(DM2 / 'SERVER_CAPACITY_science-03.json')['prior_scientific_segment_observation']
    rate = aged['growth_bytes'] / aged['measured_counted_seconds']
    if not engineering and source != PARENT:
        attempt = load(source / 'attempts.json')[0]
        recovery = phase.get('original_PPO_transport_reconciliation')
        if recovery and verify(recovery).parent == source:
            reconciled = load(verify(recovery))
            terminal = load(verify(reconciled['remote_terminal']))
            final = load(verify(terminal['original_receiver_terminal']))['status']
            first = load(source / 'server-preparation.json')['capacity']['workspace_bytes']
            last = final['capacity']['workspace_bytes']
            seconds = attempt['counted_execution_seconds'] + reconciled['supplemental_GPU_seconds']
            if abs(seconds - load(verify(reconciled['original_full_clock']))['counted_execution_seconds']) > .05:
                raise ValueError('Measured recovered GPU execution differs from the full terminal clock')
        else:
            first = load(source / 'server-start-observation.json')['capacity']['workspace_bytes']
            last = load(source / 'server-final-observation.json')['capacity']['workspace_bytes']
            seconds = attempt['counted_execution_seconds']
        if seconds > 0:
            rate = max(rate, (last-first) / seconds)
    return stage, math.ceil(rate * wall)


def prepare(state, requested_role):
    began = time.monotonic()
    phase = state['forward_phases'][KEY]
    initial_prepare(state)
    config = copy.deepcopy(load(PARENT / 'config.json'))
    for field in ('source_run_id', 'existing_restore_source', 'source_v2', 'TR17_lineage_parent_run_id',
                  'local_archive_sources', 'PB2_latest_scientific_state_seal', 'PB2_input_capsule',
                  'PB2_input_bundle_delivery', 'PB2_opponent_panel', 'PB2_acceptance_bundle'):
        config.pop(field, None)
    config.update(project_path=str(ROOT), PB2_authorization=DM3_AUTH, PB2_protocol=phase['protocol'],
                  PB2_science_protocol=phase['protocol'], budget_hypothesis_id=KEY, engineering_only=False,
                  reserved_future_bytes=2 * GIB,
                  primary_change='DM3 winner-only whole-BO3 full-actor BC from original v120 weights',
                  success_criteria='One complete fixed supervised pass, restore and export, zero PPO credit.')
    engineering = requested_role == 'ppo-engineering'
    field = 'engineering_run_ids' if engineering else 'training_run_ids'
    count = len(phase[field]) + 1
    growth = 0
    if requested_role == 'bc':
        prepare_BC(state, phase, config)
    else:
        _, growth = prepare_PPO(state, phase, config, engineering, count)
    package = runtime(config)
    census = STAGE / 'EQUIVALENT_CAPACITY_CENSUS_ACCEPTANCE.json'
    if not load(census)['complete']:
        raise ValueError('Require exact same-root census and bounded headroom acceptance')
    phase['equivalent_capacity_census_acceptance'] = ref(census)
    archive_proof=STAGE/'ARCHIVE_METADATA_CACHE_EQUIVALENCE.json'
    if not load(archive_proof)['complete_original_byte_SHA256_ACK_and_recovery_validation_unmodified']:
        raise ValueError('Require unchanged archive ACK and cache invalidation evidence')
    phase['equivalent_archive_metadata_acceptance']=ref(archive_proof)
    objects, mapping, recipe, _ = input_objects(ROOT, ROOT, config)
    if config.get('PB2_fork_input') and not config.get('PB2_input_capsule'):
        transport_preflight(config, package, objects, mapping, recipe)
    label = f'{requested_role}-{count:02d}'
    if config.get('PB2_input_capsule'):
        upload = missing_cached_input_uploads(ROOT, [{'sha256': h, 'bytes': p.stat().st_size}
                                                    for h, p in objects.items()], config['PB2_input_capsule'])
        forecast = sum(row['bytes'] for row in upload)
    else:
        delivery = load(verify(config['PB2_input_bundle_delivery']))
        forecast = sum(row['bytes'] for row in delivery['local_shards']) + delivery['spec']['total_original_bytes']
    capacity(config, phase, label, forecast + max(growth, config['reserved_future_bytes']))
    cfg = ROOT / 'configs' / f'dm3-native-{label}.json'
    if cfg.exists():
        raise FileExistsError(cfg)
    save(cfg, config)
    registry_path = AUTONOMY / 'DM3-approved-configurations.json'
    registry = load(registry_path) if registry_path.exists() else {'authority': DM3_AUTH, 'configs': {}}
    key = hashlib.sha256(json.dumps(config, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    registry['configs'][key] = ref(cfg)
    atomic_json(registry_path, registry)
    policy = load(AUTONOMY / 'policy.json')
    if shutil.disk_usage(ROOT).free < 22 * GIB:
        raise OSError('Fewer than 2 GiB of physical headroom above 20 GiB')
    phase.update(status='engineering' if engineering else 'science', latest_registered_config=ref(cfg))
    validate_stage(ROOT, config, policy, state, not engineering, False)
    validate_shared(ROOT, config, state)
    state['budget_used']['cpu_job_wall_hours'] += (time.monotonic() - began) / 3600
    publish(state, f'Execute registered DM3 native {label} with exact frozen inputs.')
    return cfg, label, config['training_wall_seconds']


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('role', choices=('bc', 'ppo-engineering', 'ppo-science'))
    parser.add_argument('--prepare-local', action='store_true')
    args = parser.parse_args()
    with exclusive(AUTONOMY / 'hs4-controller.lock'):
        state = idle()
        if args.prepare_local:
            initial_prepare(state)
            return
        cfg, label, seconds = prepare(state, args.role)
        print({'config': ref(cfg), 'label': label, 'net_wall_seconds': seconds}, flush=True)
        cmd = [sys.executable, '-X', 'utf8', '-B', 'scripts/run_experiment.py', '--config', str(cfg),
               '--label', f'dm3-{label}', '--wall-seconds', str(seconds),
               '--hypothesis', 'DM3 controlled whole-game BC or exact DM2 parent continuation']
        if args.role != 'ppo-engineering':
            cmd.append('--research')
        subprocess.run(cmd, cwd=ROOT, env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'}, check=True)


if __name__ == '__main__':
    main()
