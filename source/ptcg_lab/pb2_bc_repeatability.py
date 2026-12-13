"""Disposable warm/cold next-step proof for the supervised complete-game path."""
import argparse
import copy
import os
import time
from pathlib import Path
import torch
from .io import atomic_json, read_json, utcnow
from .framework_v2_training import NativeCheckpoints, semantic_digest
from .tr17_rl_core import load_full_actor, optimizer_for, rng_state, restore_rng
from .pb2_gpu_checks import cpu, error
from .pb2_bc_objective import supervised_step
from .pb2_bc_data import load_teacher_game
from .pb2_dataset import load_index
from . import pb2_bc_cursor as cursor


def complete_before(model, optimizer, state):
    return {'model': cpu(model.state_dict()), 'optimizer': cpu(optimizer.state_dict()),
            'rng': cpu(rng_state()), 'supervised_cursor': copy.deepcopy(state)}


def next_step(model, optimizer, state, groups, features, config, output):
    current = copy.deepcopy(state)
    chosen = cursor.next_batch(current, groups, config['BC_stop_after_training_BO3'])
    if chosen is None:
        raise ValueError('Disposable BC acceptance needs an unexecuted next full-game batch')
    games = []
    for position in chosen['games']:
        game = groups[position['group_index']]['games'][position['game_index']]
        ref = game['arrays']
        games.append(load_teacher_game(Path(output) / 'control' / ref['path'], game['metadata'],
            learner_revision=current['positive_optimizer_steps'], expected_sha256=ref['sha256'],
            expected_logical_sha256=ref['logical_array_sha256']))
    metrics = supervised_step(model, optimizer, games, features.b.STOP, max_grad_norm=.5)
    cursor.acknowledge(current, groups, chosen, metrics)
    return {**complete_before(model, optimizer, current), 'chosen': chosen, 'metrics': metrics}


def capture(model, optimizer, state, groups, features, config, output, backend, outbox):
    if config.get('PB2_native_acceptance') is not True or config.get('PB2_arm') not in ('BC', 'OPPONENT_BC'):
        raise ValueError('Supervised next-step probes are disposable engineering only')
    if 2*config['BC_profiled_maximum_batch_seconds'] + 60 > 740:
        raise ValueError('Two disposable full-game warm steps need a bounded reliable-window forecast')
    output = Path(output)
    before = complete_before(model, optimizer, state)
    before_digest = semantic_digest(before)
    try:
        began = time.monotonic()
        first = next_step(model, optimizer, state, groups, features, config, output)
        first_seconds = time.monotonic()-began
        model.load_state_dict(before['model'])
        optimizer.load_state_dict(copy.deepcopy(before['optimizer']))
        restore_rng(before['rng'])
        began = time.monotonic()
        second = next_step(model, optimizer, state, groups, features, config, output)
        second_seconds = time.monotonic()-began
        difference = error(first, second)
        if difference > 5e-6:
            raise ValueError('Supervised warm next-step repeatability exceeds frozen5e-6')
        ref = backend.objects.put(lambda stream: torch.save(first, stream), 128*2**20, 'data')
        outbox.queue(ref['path'], ref['sha256'])
        atomic_json(output / 'PB2-BC-next-step-reference.json', {'at': utcnow(),
            'before_full_state_semantic_sha256': before_digest, 'object': ref,
            'reference_semantic_sha256': semantic_digest(first), 'warm_repeatability_max_abs': difference,
            'actual_warm_step_seconds': [first_seconds, second_seconds],
            'tolerance': 5e-6, 'unexecuted_next_complete_game_batch': True,
            'engineering_only': True, 'PPO_effective_unique_credit': 0})
    finally:
        model.load_state_dict(before['model'])
        optimizer.load_state_dict(copy.deepcopy(before['optimizer']))
        restore_rng(before['rng'])
        optimizer.zero_grad(set_to_none=True)
        if semantic_digest(before) != before_digest:
            raise ValueError('Warm BC probe mutated its immutable pre-step snapshot')
        if semantic_digest(complete_before(model, optimizer, state)) != before_digest:
            raise ValueError('Warm BC probe did not restore its exact complete pre-step state')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--ticket', required=True)
    args = parser.parse_args()
    from .server_workspace import owned_root, inside
    from .pb2_scope import validate_remote
    from .pb2_framework import admitted_switches, storage_ceiling
    from .training_control import TrainingControl
    ticket = read_json(args.ticket)
    root = owned_root(ticket['project_root'], ticket['project_id'])
    job = inside(root, ticket['job_directory'])
    validate_remote(ticket['TR13_runtime_scope'], ticket['mode'], ticket['new_diagnostic_identity'])
    config = read_json(job / 'payload-config.json')
    if not config['PB2_native_acceptance'] or config['PB2_arm'] not in ('BC', 'OPPONENT_BC'):
        raise ValueError('Cold BC next-step proof cannot update a scientific model')
    switches = admitted_switches(config, job)
    torch.set_num_threads(2)
    torch.backends.cuda.matmul.allow_tf32 = False
    control = TrainingControl(job, job.name, ticket['lease_epoch'], float(os.environ['PTCG_JOB_DEADLINE_UNIX']),
                              lambda *a, **kw: None, optimizations=switches)
    control.wait(150)
    backend = NativeCheckpoints(job, ticket['lease_epoch'], config['framework_v2_checkpoint_cadence'],
        capacity_root=root, hard_bytes=storage_ceiling(ticket), retained_bytes=config.get('readonly_retained_bytes', 0),
        optimizations=switches)
    try:
        value, point = backend.restore()
        if value['model_state_revision'] < 1 or not value['supervised_state']['positive_optimizer_steps']:
            raise ValueError('A genuine positive supervised cut is required')
        model, features, _ = load_full_actor(job / 'control' / config['bundle_path'], config['parent_model_sha256'],
            'cuda', reset_value=False, model_extensions=config['model_extensions'])
        settings = config['bc']
        optimizer = optimizer_for(model, settings['actor_learning_rate'], settings['value_head_learning_rate'])
        model.load_state_dict(value['model'])
        optimizer.load_state_dict(value['optimizer'])
        dataset = load_index(job / 'control', config['supervised_dataset_manifest'])
        restore_rng(value['rng'])
        reference = read_json(job / 'PB2-BC-next-step-reference.json')
        before = complete_before(model, optimizer, value['supervised_state'])
        if semantic_digest(before) != reference['before_full_state_semantic_sha256']:
            raise ValueError('Cold BC model/Adam/all RNG/input cursor differ before the next step')
        ref = reference['object']
        backend.objects.evidence.verify(ref, fresh=True)
        with backend.objects.reader.open(job / ref['path']) as stream:
            expected = torch.load(stream, map_location='cpu', weights_only=False)
        if semantic_digest(expected) != reference['reference_semantic_sha256']:
            raise ValueError('Uninterrupted supervised next-step reference changed')
        began = time.monotonic()
        observed = next_step(model, optimizer, value['supervised_state'], dataset['train_groups'], features, config, job)
        next_step_seconds = time.monotonic()-began
        difference = error(expected, observed)
        if difference > 5e-6:
            raise ValueError('Actual cold supervised next-step difference exceeds frozen5e-6')
        atomic_json(job / 'PB2-BC-cold-next-step-comparison.json', {'at': utcnow(), 'complete': True,
            'fresh_process': True, 'engineering_only': True, 'source_generation': point['generation'],
            'before_model_Adam_all_RNG_and_input_cursor_exact': True,
            'warm_repeatability_max_abs': reference['warm_repeatability_max_abs'], 'cold_next_step_max_abs': difference,
            'tolerance': 5e-6, 'PPO_effective_unique_credit': 0, 'no_scientific_model_adoption': True})
        atomic_json(job / 'PB2-BC-next-step-timing.json', {'at': utcnow(),
            'warm_step_seconds': reference['actual_warm_step_seconds'], 'cold_step_seconds': next_step_seconds,
            'timing_fields_excluded_from_numerical_state_comparison': True, 'no_scientific_credit': True})
    finally:
        backend.close()


if __name__ == '__main__':
    main()
