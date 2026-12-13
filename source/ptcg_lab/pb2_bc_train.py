"""Bounded supervised full-game updates with native two-point recovery."""
import argparse
import os
from pathlib import Path
import random
import time
import numpy as np
import torch
from .io import atomic_json, read_json, sha256, utcnow
from .tr17_rl_core import load_full_actor, optimizer_for, restore_rng, rng_state
from .tensor_io import atomic_torch_save
from .framework_v2_training import NativeCheckpoints, semantic_digest, ensure_two_points
from .training_checkpoint import load_training_checkpoint
from .rl_resume import resume_journal
from .training_control import TrainingControl, ControlledTrainingStop
from .pb2_framework import admitted_switches, storage_ceiling
from .pb2_outbox import PB2Outbox
from .pb2_prepare import validate_training
from .pb2_dataset import load_index
from .pb2_bc_data import load_teacher_game
from .pb2_bc_objective import supervised_step, teacher_metrics
from .pb2_bc_checks import audit_batch
from . import pb2_bc_cursor as cursor


def run(config, output):
    from .cooperative_shutdown import CooperativeShutdown
    shutdown = CooperativeShutdown()
    output = Path(output).resolve()
    if os.name != 'posix' or os.environ.get('PTCG_JOB_RUN_ID') != output.name:
        raise ValueError('Supervised updates require the controlled private Linux server worker')
    role = config['PB2_arm']
    if role not in ('BC', 'OPPONENT_BC'):
        raise ValueError('This entrypoint admits only registered supervised roles')
    validate_training(config, role)
    if torch.cuda.device_count() != 1:
        raise ValueError('PB2 BC must expose exactly the selected authorized GPU')
    switches = admitted_switches(config, output)
    epoch = int(os.environ['PTCG_JOB_LEASE_EPOCH'])
    deadline = float(os.environ['PTCG_JOB_DEADLINE_UNIX'])
    ticket = read_json(output / 'ticket.json')
    from .pb2_server_agent import DM3_AUTH
    game_forward = None
    numerical_audit = audit_batch
    if ticket['TR13_runtime_scope']['authorization'] == DM3_AUTH:
        from .dm3_teacher_batch import audit_batch as numerical_audit, run_game as game_forward
    def remaining_seconds():
        remaining = deadline-time.time()
        if ticket.get('active_clock_scope'):
            from .active_clock import remaining_from_record
            remaining = min(remaining, remaining_from_record(output, output.name, epoch))
        return remaining
    root = Path(config['project_path'])
    started = time.monotonic()
    progress_state = {}
    checkpoint_callback = None

    def progress(stage, **extra):
        if checkpoint_callback and stage in ('paused_for_resource', 'yielding_for_shared_capacity'):
            checkpoint_callback()
        progress_state.update(at=utcnow(), stage=stage, learning_role=role,
                              unique_PPO_trained_decisions=0, pending_decisions=0, **extra)
        atomic_json(output / 'progress.json', progress_state)

    control = TrainingControl(output, output.name, epoch, deadline, progress, optimizations=switches)
    control.wait(90)
    torch.set_num_threads(2)
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.manual_seed(config['seed'])
    np.random.seed(config['seed'])
    random.seed(config['seed'])
    model, features, inheritance = load_full_actor(output / 'control' / config['bundle_path'],
        config['parent_model_sha256'], 'cuda', reset_value=False, model_extensions=config['model_extensions'],
        device_guard=lambda: control.wait(90))
    from .pb2_adapter import configure as configure_adapter
    configure_adapter(model,config)
    settings = config['bc']
    if settings.get('epochs') != 1 or settings.get('max_grad_norm') != .5:
        raise ValueError('This BC cursor admits one fixed pass and the inherited gradient clip')
    optimizer = optimizer_for(model, settings['actor_learning_rate'], settings['value_head_learning_rate'])
    backend = NativeCheckpoints(output, epoch, config['framework_v2_checkpoint_cadence'], capacity_root=root,
        hard_bytes=storage_ceiling(read_json(output / 'ticket.json')), retained_bytes=config.get('readonly_retained_bytes', 0),
        optimizations=switches)
    archive_spec = config['archive_restore']
    if (output / 'recovery-v2.json').exists():
        saved, point = backend.restore()
        loaded = {'saved': saved, 'archive_spec': archive_spec, 'digest': None}
    else:
        loaded = load_training_checkpoint(output, archive_spec, epoch)
        saved = loaded['saved']
    if (saved is None or saved.get('PB2_arm') != role or saved['version'] or saved['updates']
            or saved['trained_decisions'] or saved.get('unique_PPO_trained_decisions', 0) or saved.get('partial_ppo')):
        raise ValueError('BC must retain a separate optimizer/cursor with zero PPO update history')
    model.load_state_dict(saved['model'], strict=True)
    optimizer.load_state_dict(saved['optimizer'])
    restore_rng(saved['rng'])
    if saved.get('GPU_rng_initialized_from_frozen_seed_on_first_admitted_GPU_start'):
        if not config['PB2_initial_CPU_fork'] or saved.get('model_state_revision', 0):
            raise ValueError('Only the original zero-update BC origin initializes its new CUDA stream')
        torch.cuda.manual_seed_all(config['seed'])
        saved['rng'] = rng_state()
    for actual, expected in [(model.state_dict(), saved['model']), (optimizer.state_dict(), saved['optimizer']), (rng_state(), saved['rng'])]:
        if semantic_digest(actual) != semantic_digest(expected):
            raise ValueError('BC latest complete model/Adam/all RNG restore differs')
    atomic_json(output / 'latest-exact-GPU-restore.json', {'at': utcnow(), 'complete': True,
        'learning_role': role, 'model_optimizer_all_RNG_exact': True, 'PPO_effective_unique_credit': 0,
        'source_run_id': config['segment_source_run_id'], 'model_revision': saved.get('model_state_revision', 0),
        'optimizer_steps_executed': 0})
    if saved.get('staged_v2_reference_map'):
        for ref in saved['staged_v2_reference_map'].values():
            backend.objects.evidence.verify(ref, fresh=True)
        backend.bridge.reference_map = dict(saved['staged_v2_reference_map'])
    resume = resume_journal(output, saved, archive_spec, loaded['digest'])
    if resume['decisions'] or resume['shards']:
        raise ValueError('PPO rollouts/pending cannot enter a supervised data cursor')
    archive_state = resume['archive_state']
    index = load_index(output / 'control', config['supervised_dataset_manifest'])
    groups = index['train_groups']
    validation_ids = config['BC_validation_episode_ids']
    validation_by_id = {g['episode_id']: g for g in index['validation_groups']}
    if not validation_ids or len(set(validation_ids)) != len(validation_ids) or not set(validation_ids).issubset(validation_by_id):
        raise ValueError('Validation must use an explicit frozen set of isolated whole BO3s')
    state = saved.get('supervised_state') or cursor.begin(
        groups, config['seed'], settings['target_nonforced_per_batch'], dm3_source=game_forward is not None)
    cursor.validate(state, groups)
    revision = saved.get('model_state_revision', 0)
    starting_revision = revision
    if revision != state['positive_optimizer_steps']:
        raise ValueError('Supervised positive optimizer revision differs from its exact input cursor')
    stop_at = config['BC_stop_after_training_BO3']
    if type(stop_at) is not int or not state['group_offset'] <= stop_at <= len(groups):
        raise ValueError('A fixed BC pilot/final endpoint cannot discard or extend its source input')
    league = saved.get('league') or {'role': 'supervised_only', 'weights': config['league']['weights'],
                                   'snapshots': [], 'fixed_training_results': {}}
    atomic_json(output / 'league.json', league)
    atomic_json(output / 'training-updates.json', [])
    outbox = PB2Outbox(output, output.name, epoch, optimizations=switches, hash_evidence=backend.objects.evidence)
    operation_bound = config['BC_profiled_maximum_batch_seconds']
    if type(operation_bound) not in (int, float) or not 0 < operation_bound <= 600:
        raise ValueError('A full BC batch needs a measured bound within the reliable checkpoint window')
    from .pb2_bc_cadence import SPEC as CADENCE, operation_reserve, observe_rate
    batch_cadence=config.get('BC_batch_aware_checkpoint_reserve')
    if batch_cadence is not None and batch_cadence!=CADENCE:
        raise ValueError('Unknown BC batch-aware scheduling settings')
    measured_seconds_per_decision=CADENCE['initial_seconds_per_nonforced_decision']
    reserve, recovery, checkpoint_seconds = 60., None, 0.
    baseline_validation = saved.get('supervised_initial_validation')
    latest_validation = saved.get('supervised_latest_validation')
    if baseline_validation is None and revision:
        raise ValueError('A positive BC continuation cannot invent a new before-training baseline')
    if baseline_validation is not None and (baseline_validation['complete_BO3_ids'] != validation_ids
            or baseline_validation['dataset_manifest'] != config['supervised_dataset_manifest']):
        raise ValueError('BC continuation cannot replace its frozen before/after validation cohort')

    def save(publish=True):
        nonlocal recovery, checkpoint_seconds, reserve
        began = time.monotonic()
        value = {key: saved[key] for key in ('PB2_role', 'PB2_arm', 'parent_lineage_effective_unique',
            'parent_lineage_model_revision', 'parent_full_state_audit', 'optimizer_initialization',
            'model_extensions', 'model_schema', 'decision_namespace', 'new_sampling_seed',
            'original_parent_Adam_preserved_in_archive_not_used_by_new_stage') if key in saved}
        value.update(model=model.state_dict(), optimizer=optimizer.state_dict(), rng=rng_state(),
            cpu_sampler_rng=saved.get('cpu_sampler_rng'), version=0, trained_decisions=0, next_series_id=0,
            updates=[], unique_PPO_trained_decisions=0, partial_ppo=None, inherited_pending_remaining=0,
            archive_state=archive_state, archive_origin_prefix_sha256=archive_spec['prefix_sha256'],
            supervised_state=state, supervised_dataset_manifest=config['supervised_dataset_manifest'],
            supervised_initial_validation=baseline_validation, supervised_latest_validation=latest_validation,
            GPU_rng_initialized_from_frozen_seed_on_first_admitted_GPU_start=False, PPO_effective_unique_credit_from_BC=0)
        recovery = backend.save(value, archive_spec, league, model_revision=revision)
        checkpoint_seconds = time.monotonic() - began
        reserve = max(60., min(300., checkpoint_seconds*2 + 30))
        if publish:
            outbox.queue_recovery(recovery, keepalive=keepalive)
        return recovery

    def keepalive(next_seconds):
        if backend.cadence.decision(next_seconds, reserve) == 'operation_exceeds_safe_window':
            raise ValueError('One BC archive object cannot fit the unchanged checkpoint window')
        if backend.cadence.must_checkpoint(next_seconds, reserve):
            return save(publish=False)
        return None

    def validation_safe_point():
        shutdown.check()
        if remaining_seconds() < 600:
            raise ControlledTrainingStop('BC validation closing reserve')
        if backend.cadence.must_checkpoint(90, reserve):
            save()
        control.wait(90)

    def validate_current_model():
        def whole_games():
            for eid in validation_ids:
                for game in validation_by_id[eid]['games']:
                    arrays = game['arrays']
                    yield load_teacher_game(output / 'control' / arrays['path'], game['metadata'], learner_revision=revision,
                        expected_sha256=arrays['sha256'], expected_logical_sha256=arrays['logical_array_sha256'])
        before = semantic_digest(rng_state())
        result = teacher_metrics(model, whole_games(), features.b.STOP, safe_point=validation_safe_point,
                                 game_forward=game_forward)
        if semantic_digest(rng_state()) != before:
            raise ValueError('Teacher validation consumed training RNG')
        result.update(complete_BO3_ids=validation_ids, source_model_revision=revision,
                      dataset_manifest=config['supervised_dataset_manifest'], test_rows_opened=False)
        return result

    def finish(stage, complete, validate=True):
        nonlocal latest_validation
        if validate and state['group_offset'] == stop_at and state['game_offset'] == 0:
            latest_validation = validate_current_model()
            atomic_json(output / 'BC-validation-after.json', latest_validation)
        save()
        ensure_two_points(backend, save)
        progress(stage, BC_complete_training_BO3=state['complete_training_BO3'],
                 BC_complete_actor_games=state['complete_actor_games'], model_state_revision=revision)
        result = {'at': utcnow(), 'complete': complete, 'training_only': True, 'learning_role': role,
            'engineering_only': config['PB2_native_acceptance'], 'BC_checkpoint_complete': True,
            'BC_stage_endpoint_reached': state['group_offset'] == stop_at and not state['game_offset'],
            'BC_finished_full_frozen_pass': state['finished'], 'complete_training_BO3': state['complete_training_BO3'],
            'complete_actor_games': state['complete_actor_games'], 'nonforced_exposures': state['nonforced_exposures'],
            'positive_supervised_optimizer_steps': revision, 'PPO_effective_unique_credit': 0,
            'unique_PPO_trained_decisions': 0, 'new_unique_PPO_trained_decisions': 0,
            'inheritance': inheritance, 'wall_seconds_this_attempt': time.monotonic()-started,
            'last_checkpoint_seconds': checkpoint_seconds, 'promotion_eligible': False}
        result['validation_before'] = baseline_validation
        result['validation_after'] = latest_validation
        if complete or result['BC_stage_endpoint_reached']:
            if (output / 'model.pt').exists():
                from .tensor_io import load_torch
                if semantic_digest(load_torch(output / 'model.pt', map_location='cpu', weights_only=True)) != semantic_digest(model.state_dict()):
                    raise ValueError('An immutable endpoint model export changed')
            else:
                atomic_torch_save(output / 'model.pt', {key: value.detach().cpu() for key, value in model.state_dict().items()}, replace=False)
            outbox.queue('model.pt', sha256(output / 'model.pt'))
            result['model_sha256'] = sha256(output / 'model.pt')
            result['model_export_role'] = ('full_fixed_BC_endpoint' if complete else 'fixed_endpoint_validation_pending') if state['finished'] else 'sealed_pilot_for_registered_development_evaluation'
        atomic_json(output / 'metrics.json', result)
        return result

    try:
        save()
        ensure_two_points(backend, save)
        if config.get('PB2_initial_CPU_fork'):
            atomic_json(output / 'PB2-frozen-start-index.json', read_json(output / 'recovery-v2.json'))
        checkpoint_callback = lambda: save() if backend.cadence.must_checkpoint(0, reserve) else None
        if baseline_validation is None:
            baseline_validation = validate_current_model()
            atomic_json(output / 'BC-validation-before.json', baseline_validation)
            save()
        while True:
            shutdown.check()
            if state['group_offset'] == stop_at and state['game_offset'] == 0:
                return finish('BC_final_endpoint_sealed' if state['finished'] else 'BC_pilot_endpoint_sealed', state['finished'])
            if remaining_seconds() < max(600, reserve + operation_bound):
                return finish('BC_checkpointed_at_soft_deadline', False)
            chosen = cursor.next_batch(state, groups, stop_at)
            if chosen is None:
                return finish('BC_final_endpoint_sealed' if state['finished'] else 'BC_pilot_endpoint_sealed', state['finished'])
            next_operation_bound=(operation_reserve(chosen['nonforced'],measured_seconds_per_decision,operation_bound)
                                  if batch_cadence else operation_bound)
            control.wait(max(90, next_operation_bound + reserve))
            if backend.cadence.must_checkpoint(next_operation_bound, reserve):
                save()
            paused, pending = outbox.backpressured(config['online_archive']['maximum_pending_bytes'])
            if paused:
                return finish('BC_checkpointed_archive_backpressure', False)
            games = []
            for position in chosen['games']:
                game = groups[position['group_index']]['games'][position['game_index']]
                arrays = game['arrays']
                games.append(load_teacher_game(output / 'control' / arrays['path'], game['metadata'], learner_revision=revision,
                    expected_sha256=arrays['sha256'], expected_logical_sha256=arrays['logical_array_sha256']))
            began = time.monotonic()
            parity_folder = output / 'BC-parity' / f'{revision:06d}'
            parity = numerical_audit(model, games, features.b.STOP, parity_folder, revision)
            parity_reports = []
            for path in sorted(parity_folder.glob('*.json')):
                raw = path.read_bytes()
                ref = backend.objects.put(lambda stream, data=raw: stream.write(data), 128*2**20, 'data')
                outbox.queue(ref['path'], ref['sha256'])
                parity_reports.append({'source_run_id': output.name, 'source_epoch': epoch,
                    'original_relative_path': path.relative_to(output).as_posix(), 'object': ref})
            metrics = supervised_step(model, optimizer, games, features.b.STOP, max_grad_norm=.5,
                                      game_forward=game_forward)
            metrics.update(input_parity=parity, input_parity_reports=parity_reports,
                full_game_input_SHA256=[groups[pos['group_index']]['games'][pos['game_index']]['arrays']['sha256']
                                        for pos in chosen['games']])
            cursor.acknowledge(state, groups, chosen, metrics)
            revision += 1
            operation_seconds = time.monotonic() - began
            if batch_cadence:
                measured_seconds_per_decision=observe_rate(measured_seconds_per_decision,operation_seconds,chosen['nonforced'])
            progress('BC_optimizer_committed_in_memory', BC_complete_training_BO3=state['complete_training_BO3'],
                     model_state_revision=revision, last_batch_seconds=operation_seconds, **metrics)
            if (revision == starting_revision + 1
                    or operation_seconds>next_operation_bound
                    or backend.cadence.must_checkpoint(next_operation_bound, reserve)):
                save()
            if operation_seconds > operation_bound:
                save()
                raise RuntimeError('Measured complete BC batch exceeded its frozen profiled bound')
            if config['PB2_native_acceptance']:
                control.wait(max(90, 2*operation_bound+reserve+120))
                from .pb2_gpu_checks import audit_bptt
                from .pb2_bc_repeatability import capture
                audit_bptt(model, [d for game in games for d in game], features, output)
                save()
                capture(model, optimizer, state, groups, features, config, output, backend, outbox)
                return finish('BC_disposable_positive_cut_sealed', True)
    except ControlledTrainingStop:
        return finish('BC_checkpointed_for_control', False, validate=False)
    finally:
        backend.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--config', required=True)
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    run(read_json(args.config), args.output)


if __name__ == '__main__':
    main()
