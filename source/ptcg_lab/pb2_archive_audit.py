"""Verify actual PB2 original ACK bytes, complete state and separate BC/PPO credit."""
import hashlib
import io
import json
import os
from pathlib import Path
import torch
from .io import atomic_json, read_json, sha256, utcnow
from .archive_ack import validate_ack
from .archive_compressed import verify_archive
from .fo_v2.durable import canonical
from .framework_v2_training import semantic_digest, pending_digests
from .ppo_accounting import checkpoint_decisions, update_decisions
from .remote_lease import validate_no_unreconciled_remote


def run(config, output):
    root, output = Path(config['project_path']).resolve(), Path(output).resolve()
    source = root/'runs'/config['source_run_id']
    source_config = read_json(source/'config.json')
    if source_config.get('forward_phase') != 'PB2':
        raise ValueError('PB2 archive proof cannot relabel another phase')
    role = source_config['PB2_learning_role']
    supervised = role in ('BC', 'OPPONENT_BC')
    lease = read_json(source/'remote-job.json')
    validate_no_unreconciled_remote(root, {'remote_job': lease})
    index_path = source/'remote-results/recovery-v2.json'
    index = read_json(index_path)
    if ((index['run_id'], index['epoch']) != (source.name, lease['lease_epoch'])
            or len(index['points']) != 2
            or index['points'][1]['generation'] != index['points'][0]['generation']+1):
        raise ValueError('Exactly two consecutive owned reliable points must be retained')
    interrupted = config.get('interrupted_CPU_only') is True
    dm2_storage_boundary = False
    dm3_user_stop = False
    metrics = read_json(source/'metrics.json') if not config.get('DM2_storage_boundary_reconciliation') else None
    interruption_scope = None
    if interrupted:
        from .pb2_scope import reference
        interruption_scope = config['interrupted_scope']
        scope = reference(root, interruption_scope)
        terminal = read_json(root/lease['terminal_receipt_path'])
        deferred_PPO = (role in ('C', 'D') and scope.get('latest_original_partial_PPO_only') is True
                        and scope.get('original_runtime_unchanged') == source_config['framework_v3_manifest']
                        and terminal['service_properties'].get('Result') == 'timeout'
                        and terminal['service_properties'].get('ExecMainStatus') == '9')
        if config.get('DM2_storage_boundary_reconciliation'):
            from .pb2_scope import phase_name
            dm2_storage_boundary = (
                phase_name(source_config)=='DM2' and role=='D'
                and scope['actual_worker_cold_restore_stopped_by_inherited_control'] is True
                and scope['latest_original_complete_update_and_pending_only'] is True
                and scope['original_runtime_unchanged']==source_config['framework_v3_manifest']
                and reference(root,scope['original_attempts'])[0]['status']=='failed'
                and terminal['service_properties']['Result']=='exit-code'
                and terminal['service_properties']['ExecMainStatus']=='1'
                and scope['terminal']['sha256']==lease['terminal_receipt_sha256']
            )
            if not dm2_storage_boundary:
                raise ValueError('DM2 storage boundary recovery evidence differs')
            metrics = reference(root,scope['original_files']['metrics.json'])
        if config.get('DM3_user_stop_reconciliation'):
            from .pb2_scope import phase_name
            files = scope['original_files']
            request = reference(root, scope['user_stop_request'])
            request_control = request['same_run_cooperative_request']['cooperative_control']
            actual_control = reference(root, files['manual-training-control.json'])
            final_progress = reference(root, files['progress.json'])
            log_path = root / files['payload.log']['path']
            log = log_path.read_text(encoding='utf-8')
            dm3_user_stop = (
                phase_name(source_config) == 'DM3' and role == 'D'
                and scope['terminal']['sha256'] == lease['terminal_receipt_sha256']
                and scope['original_runtime_unchanged'] == source_config['framework_v3_manifest']
                and sha256(log_path) == files['payload.log']['sha256']
                and 'pb2_cold_recovery.py' in log and 'ControlledTrainingStop: Verified experiment stop request' in log
                and terminal['service_properties']['Result'] == 'exit-code'
                and terminal['service_properties']['ExecMainStatus'] == '1'
                and request_control == actual_control and actual_control['command'] == 'stop'
                and (actual_control['run_id'], actual_control['lease_epoch']) == (source.name, lease['lease_epoch'])
                and actual_control['reason'] == 'User cleared the DM3 goal; stop this owned PPO and preserve its latest valid state'
                and final_progress['stage'] == 'checkpointed_for_control'
                and not final_progress['partial_PPO_in_progress']
            )
            if not dm3_user_stop:
                raise ValueError('Require the exact original DM3 user stop and terminal checkpoint')
        allowed_terminal = ((supervised and terminal['service_properties']['ExecMainStatus'] == '1')
                            or deferred_PPO or dm2_storage_boundary or dm3_user_stop)
        if (not allowed_terminal or source_config['engineering_only'] or metrics['complete']
                or scope['source_run_id'] != source.name or not scope['next_GPU_restore_required_inline_before_any_optimizer']
                or scope['source_v2_index_sha256'] != sha256(index_path)
                or terminal['service_properties']['ControlGroup']):
            raise ValueError('Only the exact terminal original scientific source may defer its next GPU restore')
    else:
        cold = read_json(source/'remote-results/framework-v2-cold-recovery.json')
        checked = cold.get('checked_points', cold.get('two_points', []))
        if (not cold['complete'] or not cold['fresh_process']
                or not any(r['generation'] == index['points'][-1]['generation']
                           and r['full_CPU_and_GPU_values_RNG_exact'] for r in checked)):
            raise ValueError('Actual latest fresh GPU model/Adam/all-RNG recovery is required')
        if source_config['engineering_only'] and {r['generation'] for r in checked} != {r['generation'] for r in index['points']}:
            raise ValueError('Initial real engineering requires both cold points')
    cadence_path = source/'remote-results/framework-v2-cadence.jsonl'
    cadence = [json.loads(line) for line in cadence_path.read_text(encoding='utf-8').splitlines() if line]
    gaps = [r['reliable_commit_gap_seconds'] for r in cadence if r.get('reliable_commit_gap_seconds') is not None]
    if not gaps or max(gaps) > 800:
        raise ValueError('Actual reliable completed checkpoint gap exceeded800seconds')
    archive = source/'online-archive'
    catalog, by_object, cache = {}, {}, {}
    for path in sorted((archive/source.name/'acks').glob('*.json')):
        ack = read_json(path)
        validate_ack(ack, source.name, lease['lease_epoch'], ack['object'], ack['sha256'], ack['bytes'], ack['sequence'])
        if ack['object'] in by_object:
            raise ValueError('Duplicate full-object ACK')
        by_object[ack['object']] = ack
        if ack['sha256'] not in catalog:
            verify_archive(archive, ack)
            catalog[ack['sha256']] = {'storage': 'gzip_ack', 'sha256': ack['sha256'],
                'archive_root': archive.relative_to(root).as_posix(), 'ack': ack}
    if not by_object:
        raise ValueError('No full original-byte ACKs')

    def payload(ref):
        ack = by_object.get(ref['path'])
        if not ack or (ack['sha256'], ack['bytes']) != (ref['sha256'], ref['bytes']):
            raise ValueError('A complete checkpoint graph reference lacks its original full-hash ACK')
        if ref['sha256'] not in cache:
            cache[ref['sha256']] = verify_archive(archive, ack, collect=True)
        return cache[ref['sha256']]

    def restore(point):
        body = {k: v for k, v in point.items() if k not in ('commit_id', 'manifest')}
        if hashlib.sha256(canonical(body)).hexdigest() != point['commit_id']:
            raise ValueError('Immutable point digest differs')
        descriptor = json.loads(payload(point['manifest']))
        if descriptor != {'schema': 3, 'run_id': source.name, 'epoch': lease['lease_epoch'],
                          'point': {k: v for k, v in point.items() if k != 'manifest'}}:
            raise ValueError('Immutable point descriptor differs')
        model = torch.load(io.BytesIO(payload(point['model']['object'])), map_location='cpu', weights_only=False)
        tail = torch.load(io.BytesIO(payload(point['tail'])), map_location='cpu', weights_only=False)
        value = {**model, **tail}
        mapping = value.pop('v2_reference_map')
        expected = value.pop('state_semantic_sha256')
        if semantic_digest(value) != expected or any(value[k] != point['cursor'][k] for k in point['cursor']):
            raise ValueError('Full state semantic hash/cursor differs')
        if point['model'].get('state_revision') != value['model_state_revision']:
            raise ValueError('Model and tail revisions differ')
        for ref in point['references']:
            payload(ref)
        required = pending_digests(value['archive_state'])
        required.update({r['path']: r['sha256'] for r in value['league']['snapshots']})
        if not set(required) <= set(mapping) or any(mapping[n]['sha256'] != d for n, d in required.items()):
            raise ValueError('Pending/league original reference map omitted a full source')
        if (value.get('PB2_arm') != role or value.get('inherited_pending_remaining') != 0
                or set(value['rng']) != {'python', 'numpy', 'torch', 'cuda'}
                or not value['rng']['cuda'] or 'cpu_sampler_rng' not in value):
            raise ValueError('Same-role complete inherited state/RNG or empty parent pending differs')
        from .pb2_parent import OPTIONS
        if value['model_extensions'] != OPTIONS or len(value['optimizer']['param_groups']) != 2:
            raise ValueError('Original full B schema/fresh two-group Adam rule differs')
        if not {'base.value_mlp.2.weight', 'memory.weight_ih', 'memory.weight_hh',
                'zone_attention.0.in_proj_weight', 'policy_residual.2.weight', 'value_residual.weight'} <= set(value['model']):
            raise ValueError('Complete original actor/value/GRU/zone parameters are missing')
        if any(n.startswith('tactical_') for n in value['model']):
            raise ValueError('NT1 tactical parameters cannot enter the PB2 common model')
        return value, mapping, expected

    frozen_start = None
    frozen_path = source/'remote-results/PB2-frozen-start-index.json'
    if source_config.get('PB2_fork_input'):
        original_ref = source_config['PB2_fork_input']
        original_path = root/original_ref['path']
        if sha256(original_path) != original_ref['sha256']:
            raise ValueError('Independent original zero-update CPU origin changed')
        original = torch.load(original_path, map_location='cpu', weights_only=False)
        frozen = read_json(frozen_path)
        if (frozen['run_id'], frozen['epoch']) != (source.name, lease['lease_epoch']) or len(frozen['points']) != 2:
            raise ValueError('Independent GPU-zero origin identity/two-point proof differs')
        for point in frozen['points']:
            value, _, _ = restore(point)
            if checkpoint_decisions(value) or value['version'] or value['next_series_id'] or value.get('partial_ppo'):
                raise ValueError('A scientific origin adopted engineering samples/updates')
            for name in ('model', 'optimizer'):
                if semantic_digest(value[name]) != semantic_digest(original[name]):
                    raise ValueError('Original CPU full model/fresh Adam differs at the GPU-zero origin')
            for name in ('python', 'numpy', 'torch'):
                if semantic_digest(value['rng'][name]) != semantic_digest(original['rng'][name]):
                    raise ValueError('Original new-stage CPU RNG changed at the GPU-zero origin')
        frozen_start = {'index_sha256': sha256(frozen_path), 'point': frozen['points'][-1],
            'two_zero_update_points_verified': True, 'all_full_model_and_fresh_Adam_exact': True,
            'CPU_RNG_exact_and_CUDA_seed_initialized': True, 'no_engineering_state_adopted': True}
    recovered, last = [], None
    prior_report_ACKs = {}
    prior_report_bytes = {}
    for point in index['points']:
        value, mapping, expected = restore(point)
        pending = 0
        for row in value['archive_state']['live_expected']:
            if row['policy_version'] != value['version']:
                continue
            summary = json.loads(payload(mapping[f"series/{row['series_id']:06d}.json"]))
            if summary['statuses'] != ['DONE', 'DONE'] or summary['trajectory_sha256'] != row['trajectory_sha256']:
                raise ValueError('Pending source BO3 is incomplete or changed')
            pending += summary['learner_decisions']
        if supervised:
            from .pb2_bc_cursor import validate
            from .pb2_scope import reference
            dataset = reference(root, source_config['PB2_supervised_dataset_local'])
            validate(value['supervised_state'], dataset['train_groups'])
            if (checkpoint_decisions(value) or value['updates'] or value.get('partial_ppo') or pending
                    or value['model_state_revision'] != value['supervised_state']['positive_optimizer_steps']):
                raise ValueError('Supervised cursor/optimizer history acquired fake PPO credit')
            from .pb2_gpu_checks import validate_parity_metrics
            for log in value['supervised_state']['logs']:
                proof = log['input_parity']
                if not proof['complete'] or proof['optimizer_steps_during_parity'] != 0:
                    raise ValueError('A supervised positive step lacks its frozen pre-optimizer numerical gate')
                validate_parity_metrics(proof)
                if len(log['input_parity_reports']) != 2:
                    raise ValueError('Original numerical reports must be retained in full')
                for report in log['input_parity_reports']:
                    ref = report['object']
                    if report['source_run_id'] == source.name:
                        raw = payload(ref)
                    else:
                        prior = root/'runs'/report['source_run_id']
                        prior_archive = prior/'online-archive'
                        if prior.name not in prior_report_ACKs:
                            grouped = {}
                            for p in (prior_archive/prior.name/'acks').glob('*.json'):
                                ack_row = read_json(p)
                                grouped.setdefault(ack_row['object'], []).append(ack_row)
                            prior_report_ACKs[prior.name] = grouped
                        matches = prior_report_ACKs[prior.name].get(ref['path'], [])
                        if len(matches) != 1:
                            raise ValueError('Inherited original numerical report ACK is missing')
                        ack = matches[0]
                        validate_ack(ack, prior.name, report['source_epoch'], ref['path'], ref['sha256'], ref['bytes'], ack['sequence'])
                        cache_key = (prior.name, ref['path'], ref['sha256'])
                        if cache_key not in prior_report_bytes:
                            prior_report_bytes[cache_key] = verify_archive(prior_archive, ack, collect=True)
                        raw = prior_report_bytes[cache_key]
                    restored = json.loads(raw)
                    if any(restored[key] != proof[key] for key in ('complete', 'selected_logp_max_abs', 'all_action_probability_max_abs', 'value_max_abs')):
                        raise ValueError('Original full-byte numerical report disagrees with the committed step')
        elif value.get('partial_ppo') is not None:
            from .tr17_transaction import validate
            decisions = []
            for row in value['archive_state']['live_expected']:
                if row['policy_version'] == value['version']:
                    decisions += torch.load(io.BytesIO(payload(mapping[row['trajectory_path']])), map_location='cpu', weights_only=False)['decisions']
            validate(value['partial_ppo'], len(decisions), 2, decisions=decisions)
            if any(d['decision_namespace'] != value['decision_namespace'] for d in decisions):
                raise ValueError('Mixed-role partial PPO input')
        recovered.append({'generation': point['generation'], 'cursor': point['cursor'], 'semantic_sha256': expected,
            'model_state_revision': value['model_state_revision'], 'actual_unique': checkpoint_decisions(value),
            'pending_decisions': pending, 'partial_PPO': value.get('partial_ppo') is not None})
        last = value
    actual = checkpoint_decisions(last)
    interrupted_partial = None
    if dm2_storage_boundary:
        excluded=last.get('inflight_BO3_excluded_on_restore')
        if (last.get('partial_ppo') is not None or actual!=metrics['unique_PPO_trained_decisions']
                or not excluded or excluded['series_id']!=scope['unfinished_BO3_excluded']
                or last['next_series_id']!=excluded['series_id']+1
                or recovered[-1]['pending_decisions']!=reference(root,scope['original_files']['progress.json'])['pending_decisions']):
            raise ValueError('DM2 storage boundary changed complete updates, pending samples, or the excluded game')
    elif dm3_user_stop:
        progress = reference(root, scope['original_files']['progress.json'])
        inflight = reference(root, scope['original_files']['inflight.json']) if progress['unfinished_BO3_excluded'] else None
        excluded = last.get('inflight_BO3_excluded_on_restore')
        if (last.get('partial_ppo') is not None or actual != metrics['unique_PPO_trained_decisions']
                or actual != progress['unique_PPO_trained_decisions'] or last['version'] != progress['version']
                or index['points'][-1]['generation'] != progress['recovery_generation']
                or recovered[-1]['pending_decisions'] != progress['pending_decisions']
                or (inflight and (not excluded or excluded['series_id'] != inflight['series_id']
                                  or last['next_series_id'] != inflight['series_id'] + 1))):
            raise ValueError('DM3 user stop checkpoint differs from the last whole series and update')
    elif interrupted and not supervised:
        partial = last.get('partial_ppo')
        if (not partial or partial['positive_optimizer_steps'] != scope['expected_partial_positive_steps']
                or last['model_state_revision'] != scope['expected_latest_model_revision']
                or actual != scope['expected_effective_unique']):
            raise ValueError('Interrupted PPO must preserve its exact latest positive partial state')
        from .tr17_rl_core import gae
        import numpy as np
        settings = read_json(root/source_config['training_config_template'])['ppo']
        advantages, returns = gae(decisions, settings['gamma'], settings['gae_lambda'])
        advantages = (advantages-advantages.mean())/(advantages.std()+1e-8)
        if not np.array_equal(partial['advantages'], advantages) or not np.array_equal(partial['returns'], returns):
            raise ValueError('Original partial GAE/returns differ from its complete immutable inputs')
        from .pb2_gpu_checks import validate_parity_metrics
        parity_path = source/'remote-results/PB2-real-input-parity.json'
        parity = read_json(parity_path)
        validate_parity_metrics(parity)
        if not parity['complete'] or parity['version'] != last['version'] or parity['real_decisions'] != len(decisions):
            raise ValueError('Original pre-update full-input numerical proof differs')
        interrupted_partial = {'positive_optimizer_steps': partial['positive_optimizer_steps'],
            'epoch': partial['epoch'], 'offset': partial['offset'], 'log_rows': len(partial['logs']),
            'complete_decisions': len(decisions), 'original_GAE_returns_and_permutation_exact': True,
            'partial_semantic_sha256': semantic_digest(partial),
            'original_pre_update_parity': {'path': parity_path.relative_to(root).as_posix(), 'sha256': sha256(parity_path)}}
    if actual != sum(update_decisions(row) for row in last['updates']):
        raise ValueError('Only PB2 genuinely successful first-epoch unique coverage earns PPO credit')
    ids = [sid for row in last['updates'] for sid in row['series_ids']]
    if len(ids) != len(set(ids)):
        raise ValueError('A complete source BO3 was credited twice')
    endpoint = None
    if metrics.get('model_sha256'):
        ack = by_object.get('model.pt')
        if not ack or ack['sha256'] != metrics['model_sha256']:
            raise ValueError('Exported endpoint lacks its original model ACK')
        raw = verify_archive(archive, ack, collect=True)
        weights = torch.load(io.BytesIO(raw), map_location='cpu', weights_only=True)
        if semantic_digest(weights) != semantic_digest(last['model']):
            raise ValueError('Exported actor differs from its full reliable state')
        target = source/'model.pt'
        if target.exists():
            if sha256(target) != ack['sha256']:
                raise ValueError('Never overwrite another endpoint')
        else:
            with target.open('xb') as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
        endpoint = {'path': target.relative_to(root).as_posix(), 'sha256': ack['sha256'], 'bytes': len(raw)}
    if not source_config['engineering_only'] and metrics['complete']:
        if supervised:
            if not last['supervised_state']['finished'] or not endpoint:
                raise ValueError('Scientific supervised endpoint is incomplete')
        elif actual < source_config['target_decisions'] or last.get('partial_ppo') or not endpoint:
            raise ValueError('Scientific PPO endpoint is incomplete')
    positive = None
    from .pb2_scope import phase_name, reference
    stage=phase_name(source_config)
    baseline_revision=0
    continuing_parent = stage=='DM2' or (stage=='DM3' and role=='D')
    if continuing_parent:
        from .pb2_parent import original_object
        phase=read_json(root/'research/autonomy/state.json')['forward_phases'][stage]
        origin_ref=phase['parent_restore_audit']
        parent=reference(root,origin_ref)
        raw_catalog=reference(root,parent['archive_catalog'])
        objects={r['sha256']:r for r in raw_catalog['objects']}
        point=parent['parent_point']
        initial={**original_object(root,objects[point['model']['object']['sha256']]),
                 **original_object(root,objects[point['tail']['sha256']])}
        baseline_revision=parent['parent_revision']
        if (last['model_state_revision']<baseline_revision
                or semantic_digest(last['updates'][:len(initial['updates'])])!=semantic_digest(initial['updates'])):
            raise ValueError(f'{stage} must retain the exact original D PPO update history')
        if source_config['engineering_only'] and (
                last['model_state_revision']!=baseline_revision or actual!=parent['parent_effective_unique']
                or semantic_digest(initial['model'])!=semantic_digest(last['model'])
                or semantic_digest(initial['optimizer'])!=semantic_digest(last['optimizer'])):
            raise ValueError(f'{stage} read-only PPO preflight changed model or Adam')
    if last['model_state_revision'] > baseline_revision:
        if not continuing_parent:
            origin_ref = source_config.get('PB2_fork_input')
            if not origin_ref:
                origin_ref = read_json(root/'research/autonomy/state.json')['forward_phases'][stage]['arms'][role]['initial_CPU_origin']
            origin_path = root/origin_ref['path']
            if sha256(origin_path) != origin_ref['sha256']:
                raise ValueError('Original same-role complete CPU origin changed')
            initial = torch.load(origin_path, map_location='cpu', weights_only=False)
        changed = {name for name in last['model'] if not torch.equal(last['model'][name], initial['model'][name])}
        checks = {'original_qkv_changed': 'base.blocks.0.qkv.weight' in changed,
            'original_FFN_changed': 'base.blocks.0.ffn.0.weight' in changed,
            'inherited_GRU_changed': any(n.startswith('memory.') for n in changed),
            'inherited_zone_changed': any(n.startswith('zone_attention.') for n in changed),
            'inherited_policy_residual_changed': any(n.startswith('policy_residual.') for n in changed)}
        adapter=(supervised and role=='OPPONENT_BC' and read_json(root/source_config['training_config_template']).get('BC_trainable_parameters')=='zone_and_GRU_policy_adapter_only')
        required={k:v for k,v in checks.items() if not adapter or k not in ('original_qkv_changed','original_FFN_changed')}
        if adapter and any(name.startswith('base.') for name in changed):
            raise ValueError('Shared opponent adapter changed its frozen inherited Transformer')
        if not all(required.values()) or not last['optimizer']['state']:
            raise ValueError('Positive optimizer proof did not reach the actual inherited trunk/GRU/zone/actor: '+str(checks))
        if max(float(row['step']) for row in last['optimizer']['state'].values()) <= 0:
            raise ValueError('No genuine positive Adam state')
        if supervised:
            from .tr17_policy_extensions import value_parameter
            if any(value_parameter(name) for name in changed):
                raise ValueError('A BC actor-only objective changed a value-only head')
        positive = {'complete': True, **checks, 'changed_tensor_count': len(changed),
            'shared_opponent_adapter_only':adapter,'inherited_trunk_frozen_byte_exact':True if adapter else None,
            'positive_Adam_state_count': len(last['optimizer']['state']), 'same_role_initial_origin': origin_ref,
            'value_only_heads_byte_equal_during_BC': True if supervised else None, 'optimizer_steps_executed_by_audit': 0}
    atomic_json(output/'verified-archive-catalog.json', {'source_run_id': source.name,
        'objects': list(catalog.values()), 'all_full_raw_and_encoded_SHA256_verified': True})
    atomic_json(output/'metrics.json', {'at': utcnow(), 'complete': True, 'engineering_only': True,
        'source_run_id': source.name, 'learning_role': role, 'frozen_start': frozen_start,
        'checked_points': recovered, 'two_recovery_points_retained': True,
        'all_full_original_hashes_verified': True, 'archive_ACKs': len(by_object),
        'unique_raw_objects': len(catalog), 'latest_point': index['points'][-1],
        'source_v2_index_sha256': sha256(index_path), 'actual_unique': actual,
        'new_unique': actual, 'new_PPO_updates': len(last['updates']),
        'latest_pending_decisions': recovered[-1]['pending_decisions'], 'endpoint_model': endpoint,
        'full_state_semantic_sha256': recovered[-1]['semantic_sha256'],
        'supervised_state': last.get('supervised_state'), 'supervised_dataset_manifest': last.get('supervised_dataset_manifest'),
        'positive_optimizer_evidence': positive,
        'maximum_reliable_commit_gap_seconds': max(gaps), 'within_800_seconds': True,
        'local_and_server_full_recovery_verified': not interrupted,
        'latest_GPU_restore_verified': not interrupted,
        'GPU_restore_required_inline_before_next_optimizer': interrupted,
        'interrupted_scientific_source_scope': interruption_scope,
        'interrupted_original_partial_PPO': interrupted_partial,
        'optimizer_steps_executed': 0,
        'all_data_retained_local_and_server': True, 'promotion_eligible': False})
