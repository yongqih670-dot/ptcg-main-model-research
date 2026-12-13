"""Explicit independent PB2 origins and latest-only same-role continuations."""
import copy
import os
from pathlib import Path
from .io import read_json, atomic_json, sha256, utcnow
from .tensor_io import load_torch, atomic_torch_save
from .pb2_scope import AUTH, reference, validate_remote, SUPERVISED_ROLES
from .ppo_accounting import ACCOUNTING, checkpoint_decisions

BASE = 0
# Same libcg.so/sim.py/game.py bytes; only accepted HDD4 absolute paths differ.
# Actual old/new pair: engine-root-forward-20261113/ACTUAL_ENGINE_PATH_ONLY_DIFFERENCE.json.
ENGINE_SHA = 'f27ebc064cc46aff6cb88e6d1ddf6685a26350e56d334f35c42fe4e207f2600f'
OPTIONS = {'zone_readout': True, 'memory_size': 128, 'heads': 4}


def PB2_completion_reserve_seconds(manifest,training):
    # The registered small native cut retains a six-minute segment closing
    # reserve, plus its unchanged >=240s native checkpoint estimate. The real
    # zero case measured105s for two cold restores and the failed empty cut.
    # Scientific BC/PPO and all other engineering cases retain their600s.
    if (manifest.get('new_diagnostic_identity')=='PB2' and manifest.get('engineering_only') is True
            and manifest.get('PB2_engineering_case') in ('cut','check_cut')
            and training.get('PB2_arm') in ('C','D')):
        return 360
    return 600


def validate_training(config, arm):
    if config.get('hypothesis_id') != 'PB2' or config.get('PB2_arm') != arm or arm not in ('BC', 'OPPONENT_BC', 'C', 'D'):
        raise ValueError('PB2 independent learning identity differs')
    target = config.get('target_decisions')
    if type(target) is not int or (target != 0 if arm in SUPERVISED_ROLES else target <= 0):
        raise ValueError('BC must earn zero PPO credit; C/D require fixed positive endpoints')
    if type(config.get('seed')) is not int or config.get('amp', False) or config.get('fresh_compact_bootstrap'):
        raise ValueError('PB2 requires explicit fresh RNG and inherited FP32 native bootstrap')
    if config.get('engine_manifest_sha256') != ENGINE_SHA or config.get('model_extensions') != OPTIONS:
        raise ValueError('Accepted native engine or complete inherited B model schema differs')
    ppo = config['ppo']
    expected = {'gamma': 1., 'gae_lambda': 1., 'actor_learning_rate': 1e-5, 'value_head_learning_rate': 1e-4,
                'clip': .2, 'epochs': 2, 'entropy_coefficient': .01, 'value_loss_coefficient': .5,
                'max_grad_norm': .5, 'target_kl': .02, 'minibatch_initial': 256,
                'minibatch_memory_fallbacks': [128, 64]}
    if any(ppo.get(key) != value for key, value in expected.items()):
        raise ValueError('PB2 preserves inherited original B PPO equations/settings')
    diagnostic = config.get('PB2_native_acceptance') is True
    rollout = ppo.get('rollout_complete_learner_decisions')
    if type(rollout) is not int or (not 128 <= rollout <= 8192 if diagnostic else rollout != 8192):
        raise ValueError('Only disposable engineering may reduce its real native fixture size')
    from .pb2_league import FIXED_WEIGHTS
    if config['league']['weights'] != FIXED_WEIGHTS:
        raise ValueError('PB2 C/D use one frozen policy-plus-deck distribution')
    if not diagnostic and (config['league'].get('engineering_probe_opponent_id') or config.get('PB2_engineering_case')):
        raise ValueError('Engineering probes cannot enter scientific PPO')
    if arm in SUPERVISED_ROLES and not config.get('supervised_dataset_manifest'):
        raise ValueError('BC needs a complete, actor-only, frozen dataset identity')


def validate_local(root, config, deadline=None, state=None, current_run_id=None):
    root = Path(root)
    state = state or read_json(root / 'research/autonomy/state.json')
    from .pb2_scope import phase_name
    phase, arm = state['forward_phases'][phase_name(config)], config['PB2_arm']
    training = reference(root, {'path': config['training_config_template'], 'sha256': config['training_config_template_sha256']})
    validate_training(training, arm)
    if training['PB2_arm']!=config['PB2_learning_role'] or training['target_decisions']!=config['target_decisions']:
        raise ValueError('Outer ticket and inner training identity/endpoint differ')
    inputs=reference(root, config['PB2_frozen_input_manifest'])
    from .pb1_data_contract import deck_digest
    deck=list(map(int,(root/training['bundle_path']/'deck.csv').read_text(encoding='utf-8-sig').split()))
    if deck_digest(deck)!=inputs['own_deck_bindings'][arm]:
        raise ValueError('The registered concrete own deck changed')
    if not config['engineering_only']:
        protocol=reference(root,phase['frozen_science_protocol'])
        if training['ppo']!=protocol.get('inherited_PPO_settings',protocol.get('ppo')):
            raise ValueError('Science cannot change the common frozen PPO settings')
        if arm in SUPERVISED_ROLES:
            if (training['bc']!=protocol['BC_settings'][arm]
                    or training['seed']!=protocol['BC_seeds'][arm]
                    or training['BC_stop_after_training_BO3'] not in protocol['BC_stop_points'][arm]
                    or training['BC_validation_episode_ids']!=protocol['BC_validation_episode_ids'][arm]
                    or training['supervised_dataset_manifest']['sha256']!=protocol['supervised_dataset_manifests'][arm]['sha256']):
                raise ValueError('Fixed supervised procedure/cohort/endpoint changed')
        else:
            if training['seed']!=protocol.get('inherited_training_seed',protocol.get('PPO_seed')) or training['target_decisions']!=protocol['PPO_effective_unique_decisions_per_arm']:
                raise ValueError('Matched C/D seed/effective-decision endpoint changed')
            panel=phase['frozen_PPO_opponents']
            if config.get('PB2_opponent_panel')!=panel or training['league']['fixed_opponents']!=reference(root,panel)['opponents']:
                raise ValueError('C/D must use the exact same frozen policy-plus-deck panel')
    if config.get('server_project_root') != '/srv/storage4/project_user/ptcg-hybrid-v3':
        raise ValueError('New PB2 server writes require the accepted private HDD4 root')
    source = phase.get('arms', {}).get(arm, {})
    if config.get('PB2_fork_input'):
        ref = config['PB2_fork_input']
        path = root / ref['path']
        if sha256(path) != ref['sha256'] or path.stat().st_size != ref['bytes']:
            raise ValueError('Independent complete CPU origin changed')
        if not config['engineering_only']:
            if source.get('latest_scientific_source') or source.get('positive_optimizer_state_exists'):
                raise ValueError('Positive scientific state requires latest complete continuation')
            if source.get('initial_CPU_origin') != ref:
                raise ValueError('Scientific origin must be its frozen original state, never an engineering positive clone')
    else:
        expected = source.get('latest_scientific_source')
        if not config['engineering_only'] and config['source_run_id'] != expected:
            raise ValueError('Only latest complete same-role scientific state may continue')
        index = root / 'runs' / config['source_run_id'] / 'remote-results/recovery-v2.json'
        spec = config['source_v2']
        if not config.get('PB2_frozen_start') and (sha256(index) != spec['index_sha256'] or read_json(index)['points'][-1] != spec['point']):
            raise ValueError('Latest full checkpoint index/point changed')
    if deadline is not None and not 0 < deadline - __import__('time').time() <= 86400.5:
        raise ValueError('PB2 original finite safety window differs')


def prepare(root, job, ticket, manifest, engine_hash):
    from .server_workspace import admit_pb2
    from .archive_prefix import canonical_hash, validate_prefix
    from .checkpoint_refs import commit_checkpoint
    from .training_checkpoint import pending_references, load_training_checkpoint
    scope = manifest['TR13_runtime_scope']
    validate_remote(scope, manifest['mode'], manifest['new_diagnostic_identity'])
    arm = manifest['PB2_arm']
    training = manifest['training_config']
    validate_training(training, arm)
    from .pb2_server_agent import DM2_AUTH, DM3_AUTH
    if scope['authorization'] in (DM2_AUTH,DM3_AUTH):
        from .pb2_data_contract import deck_digest
        phase='DM3' if scope['authorization']==DM3_AUTH else 'DM2'
        location=job/'control'/training['bundle_path']/'deck.csv'
        deck=list(map(int,location.read_text(encoding='utf-8-sig').split()))
        if (len(deck)!=60 or training['bundle_path']!=scope[phase+'_bundle_path']
                or training['own_deck_bindings']!=scope[phase+'_own_deck_bindings']
                or deck_digest(deck)!=scope[phase+'_own_deck_bindings'][arm]):
            raise ValueError(f'Delivered {phase} learner deck differs from its exact binding')
        if phase=='DM3':
            if (training['parent_model_sha256']!=scope['DM3_parent_model_sha256']
                    or sha256(location.with_name('model.pt'))!=scope['DM3_parent_model_sha256']):
                raise ValueError('DM3 source model bytes differ from the registered parent')
            if arm=='OPPONENT_BC' and ('BC_trainable_parameters' in training
                    or training['bc']['actor_learning_rate']!=3e-5):
                raise ValueError('DM3 BC requires the full actor and the frozen learning rate')
        atomic_json(job/(phase+'-own-deck-binding.json'),{'at':utcnow(),'bundle':training['bundle_path'],
                    'cards':60,'exact_deck_sha256':deck_digest(deck),'deck_file_sha256':sha256(location)})
    if arm != scope['learning_role'] or training['target_decisions'] != scope['absolute_unique_target']:
        raise ValueError('Delivered PB2 learning role/endpoint differs')
    if engine_hash != ENGINE_SHA:
        raise ValueError('Actual native engine differs from reused accepted evidence')
    admit_pb2(root, manifest['reserved_future_bytes'], ticket['TR13_runtime_scope'])
    fork = manifest.get('PB2_fork_input')
    if fork:
        path = job / 'control/inputs/PB2-fork.pt'
        if sha256(path) != fork['sha256'] or path.stat().st_size != fork['bytes']:
            raise ValueError('Transferred independent CPU origin changed')
        value = load_torch(path, map_location='cpu', weights_only=False)
        if (value.get('PB2_role') != arm or checkpoint_decisions(value) != 0 or value['version'] != 0
                or value['next_series_id'] or value.get('partial_ppo') or value['updates']):
            raise ValueError('Independent scientific stage must begin at zero new PPO credit/history')
        if value.get('parent_lineage_effective_unique') != 939244 or value.get('inherited_pending_remaining') != 0:
            raise ValueError('Full original parent lineage or empty inherited pending differs')
        value['PB2_arm'] = arm
        value['decision_namespace'] = 'PB2-' + arm + ('-engineering-' + job.name if manifest['engineering_only'] else '-science')
        prefix_path, source_id = 'archive-prefix.json', 'TR17-B-v120-independent-' + arm
    else:
        value, prefix_path, source_id = _stage_continuation(root, job, ticket, manifest)
    target = training['target_decisions']
    if value['PB2_arm'] != arm or (arm not in SUPERVISED_ROLES and not 0 <= checkpoint_decisions(value) < target):
        raise ValueError('Same-role state regressed or already reached its fixed endpoint')
    atomic_torch_save(job / 'checkpoint.pt', value, replace=False)
    if fork:
        prefix = {'schema_version': 1, 'origin_run_id': job.name, 'archive_inventory_type': 'PB2_independent_empty_stage',
                  'archive_inventory_sha256': canonical_hash([]), 'origin_config_sha256': canonical_hash(training),
                  'origin_source_manifest_sha256': manifest['framework_v3_manifest_sha256'], 'fork_input': fork,
                  'checkpoint': {'sha256': sha256(job / 'checkpoint.pt'), **{key: value[key] for key in ('version', 'trained_decisions', 'next_series_id')}},
                  'consumed': [], 'tail': [], 'consumed_records_root': canonical_hash([]),
                  'consumed_fixed_statistics': {}, 'full_fixed_statistics': {}}
        validate_prefix(prefix)
        atomic_json(job / prefix_path, prefix)
    prefix = read_json(job / prefix_path)
    spec = {'prefix_path': prefix_path, 'prefix_sha256': sha256(job / prefix_path), 'initial_checkpoint_sha256': prefix['checkpoint']['sha256']}
    pending = pending_references(value['archive_state']) if value.get('archive_state') else []
    initial_commit = commit_checkpoint(job, job.name, ticket['lease_epoch'], 0, 'checkpoint.pt', prefix_path, pending,
                      {key: value[key] for key in ('version', 'trained_decisions', 'next_series_id')})
    # Use the already verified immutable prefix object for every native save.
    # The mutable preparation alias is deliberately outside the archive allowlist.
    spec['prefix_path'] = initial_commit['prefix']['path']
    load_training_checkpoint(job, spec, ticket['lease_epoch'])
    config = copy.deepcopy(training)
    from .pb2_finite_BC import admitted as finish_current_BC, SPEC as FINITE_BC
    pending_ceiling=FINITE_BC['maximum_pending_bytes'] if finish_current_BC(manifest) else 128*2**20
    config.update(project_path=str(root), archive_restore=spec, framework_v2_checkpoint_cadence=manifest['framework_v2_checkpoint_cadence'],
        checkpoint_interval_seconds=740, cooperative_resource_control=True, online_archive={'maximum_pending_bytes': pending_ceiling},
        sampling_device='cpu', checkpoint_transaction_hash_reuse=True, actual_decision_accounting=ACCOUNTING,
        segment_start_actual_unique=checkpoint_decisions(value), segment_start_PPO_updates=value['version'], segment_source_run_id=source_id,
        PB2_native_acceptance=manifest['engineering_only'], PB2_engineering_case=manifest.get('PB2_engineering_case'),
        PB2_native_adapter_comparison=manifest.get('PB2_native_adapter_comparison', False),
        require_exact_restored_GPU_state=True, phase_timing=manifest.get('phase_timing'), retire_consumed_with_second_checkpoint=True,
        decision_milestones=[], segment_completion_reserve_seconds=PB2_completion_reserve_seconds(manifest,training), shared_capacity=manifest.get('shared_capacity'), PB2_initial_CPU_fork=bool(fork))
    retained = [Path('/srv/storage1/project_user/ptcg-hybrid-v3'),Path('/srv/storage2/project_user/ptcg-hybrid-v3')]
    config['readonly_retained_bytes'] = sum(p.lstat().st_size for readonly in retained if readonly.exists() for p in readonly.rglob('*') if p.is_file())
    from .pb2_framework import payload_fields
    config.update(payload_fields(manifest))
    atomic_json(job / 'payload-config.json', config)
    atomic_json(job / 'derived-inheritance.json', {'at': utcnow(), 'hypothesis_id': 'PB2', 'learning_role': arm,
        'source_run_id': source_id, 'actual_unique_at_segment_start': checkpoint_decisions(value), 'fixed_PPO_endpoint': target,
        'parent_lineage_effective_unique': 939244, 'independent_initial_origin': bool(fork),
        'partial_PPO_preserved': value.get('partial_ppo') is not None, 'BC_gives_zero_PPO_credit': True,
        'all_original_failures_and_charges_preserved': True})
    return config


def stage_interruption(source,job,descriptor,point,index_sha):
    if not descriptor:return False
    source=Path(source);job=Path(job);path=source/'inflight.json'
    if descriptor['source_run_id']!=source.name or descriptor['source_index_sha256']!=index_sha or descriptor['source_generation']!=point['generation']:
        raise ValueError('Failed-source interruption identity/index differs')
    if path.is_symlink() or path.stat().st_size>16384:raise ValueError('Interrupted BO3 envelope differs')
    raw=path.read_bytes()
    if __import__('hashlib').sha256(raw).hexdigest()!=descriptor['inflight_sha256']:raise ValueError('Interrupted BO3 original bytes changed')
    row=__import__('json').loads(raw);sid=row['series_id'];cursor=point['cursor']
    if sid!=descriptor['series_id'] or int(row['policy_version'])!=cursor['version'] or descriptor['next_series_id_after_exclusion']!=max(cursor['next_series_id'],sid+1):
        raise ValueError('Interrupted BO3 cursor/version exclusion differs')
    if (source/'series'/f'{sid:06d}.json').exists():raise ValueError('Complete postcheckpoint BO3 cannot be excluded')
    with (job/'inflight.json').open('xb') as stream:stream.write(raw);stream.flush();os.fsync(stream.fileno())
    return True


def _stage_continuation(root,job,ticket,manifest):
    from .retained_source import resolve
    from .server_workspace import inside
    from .tr16_source import read_full
    source,previous=resolve(root,ticket['project_id'],manifest['existing_restore_source'])
    if previous.get('new_diagnostic_identity')!='PB2' or previous['PB2_arm']!=manifest['PB2_arm']:
        raise ValueError('Cross-arm or old-stage continuation forbidden')
    spec=manifest['source_v2']
    if manifest.get('PB2_frozen_start'):
        from types import SimpleNamespace
        from .fo_v2.io_budget import ReadEnvelope
        from .fo_v2.durable import HashEvidence
        from .fo_v2.checkpoint import Checkpoints
        from .framework_v2_training import semantic_digest
        path=source/'PB2-frozen-start-index.json'
        if sha256(path)!=spec['index_sha256']:raise ValueError('Immutable zero-update fork index differs')
        objects=SimpleNamespace(root=source,reader=ReadEnvelope(4*2**20))
        objects.evidence=HashEvidence(source,objects.reader)
        checker=Checkpoints(objects,source.name,manifest['existing_restore_source']['lease_epoch'])
        index=read_json(path);checker._validate_index(index,fresh=True);point=index['points'][-1]
        def load(ref):
            with objects.reader.open(inside(root,source/ref['path'])) as stream:
                return __import__('torch').load(stream,map_location='cpu',weights_only=False)
        value={**load(point['model']['object']),**load(point['tail'])}
        mapping=value.pop('v2_reference_map')
        if semantic_digest({k:v for k,v in value.items() if k!='state_semantic_sha256'})!=value['state_semantic_sha256']:
            raise ValueError('Frozen complete state semantic digest differs')
    else:value,point,mapping=read_full(source,source.name,manifest['existing_restore_source']['lease_epoch'],spec['index_sha256'])
    if point!=spec['point']:raise ValueError('Source point differs')
    stage_interruption(source,job,manifest.get('PB2_failed_source_interruption'),point,spec['index_sha256'])
    if previous.get('engineering_only') and not manifest['engineering_only']:
        start=manifest.get('PB2_frozen_start')
        if not start or start['source_run_id']!=source.name or value.get('partial_ppo') or checkpoint_decisions(value)!=BASE:
            raise ValueError('Engineering updates cannot become scientific training input')
    for name,ref in mapping.items():
        src=inside(root,source/ref['path']);dst=inside(root,job/name)
        if sha256(src)!=ref['sha256'] or src.stat().st_size!=ref['bytes']:raise ValueError('Complete immutable source changed')
        dst.parent.mkdir(parents=True,exist_ok=True);os.link(src,dst)
    for ref in {r['path']:r for r in mapping.values()}.values():
        dst=inside(root,job/ref['path']);dst.parent.mkdir(parents=True,exist_ok=True)
        if not dst.exists():os.link(inside(root,source/ref['path']),dst)
    atomic_json(job/'league.json',value['league'])
    value=dict(value);value.pop('state_semantic_sha256',None);value['staged_v2_reference_map']=mapping
    names=[name for name in mapping if mapping[name]['sha256']==value['archive_origin_prefix_sha256']]
    if len(names)!=1:raise ValueError('Ambiguous origin prefix')
    return value,names[0],source.name


