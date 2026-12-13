"""Explicit independent forks and complete, same-arm native continuations."""
import copy, os
from pathlib import Path
from .io import read_json, atomic_json, sha256, utcnow
from .tensor_io import load_torch, atomic_torch_save
from .tr17_scope import AUTH, BASE, TARGET, validate_remote
from .ppo_accounting import ACCOUNTING, checkpoint_decisions
ENGINE_SHA='6c692a86a8802f1b0cabcf066f868a039caf543fdfedf6fbca2d450270db2b83'


def validate_training(config, arm):
    if config.get('hypothesis_id')!='TR17' or config.get('TR17_arm')!=arm or config.get('target_decisions')!=TARGET:
        raise ValueError('TR17 fixed arm/endpoint differs')
    if config.get('seed')!=2026110400 or config.get('amp',False):raise ValueError('Frozen seed/FP32 differs')
    if config.get('engine_manifest_sha256')!=ENGINE_SHA:raise ValueError('Actual accepted TR16 native engine identity differs')
    ppo=config['ppo']
    expected={'gamma':1.,'gae_lambda':1.,'actor_learning_rate':1e-5,'value_head_learning_rate':1e-4,
        'clip':.2,'epochs':2,'entropy_coefficient':.01,'value_loss_coefficient':.5,
        'max_grad_norm':.5,'target_kl':.02,'rollout_complete_learner_decisions':8192,
        'minibatch_initial':256,'minibatch_memory_fallbacks':[128,64]}
    if any(ppo.get(k)!=v for k,v in expected.items()):raise ValueError('Frozen TR17 PPO setting differs')
    league=config['league'];weights={'fixed_diverse':0.,'historical_learner':.2 if arm=='B' else 0.,
        'latest_frozen_learner':.8 if arm=='B' else 1.,'weakness_training_opponents':0.}
    if league['weights']!=weights or league['fixed_opponents'] or league.get('history_startup')!='latest_frozen_learner':
        raise ValueError('Frozen arm opponent distribution differs')
    if arm=='B':
        from .tr17_policy_extensions import validate_options
        opts=validate_options(config.get('model_extensions'))
        if not opts['zone_readout'] or opts['memory_size']!=128 or opts['heads']!=4 or league.get('history_window')!=8:
            raise ValueError('Teacher full B dimensions/history differ')
    elif config.get('model_extensions'):raise ValueError('A must use original stateless policy')


def validate_local(root,config,deadline=None,state=None,current_run_id=None):
    root=Path(root);state=state or read_json(root/'research/autonomy/state.json')
    phase=state['forward_phases']['TR17'];arm=config['TR17_arm']
    training=read_json(root/config['training_config_template'])
    if sha256(root/config['training_config_template'])!=config['training_config_template_sha256']:
        raise ValueError('Frozen arm training input changed')
    validate_training(training,arm)
    if config.get('server_project_root')!='/srv/storage2/project_user/ptcg-hybrid-v3':raise ValueError('Private writable root differs')
    if config.get('TR17_fork_input'):
        ref=config['TR17_fork_input'];path=root/ref['path']
        if sha256(path)!=ref['sha256'] or path.stat().st_size!=ref['bytes']:raise ValueError('CPU fork input changed')
        if {k:ref[k] for k in ('path','sha256')}!=phase['arms'][arm]['CPU_fork_candidate']:raise ValueError('Unregistered independent fork')
        if not config['engineering_only']:raise ValueError('CPU-only fork cannot bypass GPU-frozen scientific start')
    else:
        source=config['source_run_id']
        expected=(phase['arms'][arm].get('latest_scientific_source') or phase['arms'][arm].get('frozen_start',{}).get('source_run_id'))
        if not config['engineering_only'] and source!=expected:raise ValueError('Science must use its latest same-arm complete positive state')
        spec=config['source_v2'];path=root/'runs'/source/'remote-results/recovery-v2.json'
        if not config.get('TR17_frozen_start') and (sha256(path)!=spec['index_sha256'] or read_json(path)['points'][-1]!=spec['point']):
            raise ValueError('Latest complete source index differs')
    if deadline is not None and not 0<deadline-__import__('time').time()<=86400.5:raise ValueError('Finite safety window differs')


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
    if previous.get('new_diagnostic_identity')!='TR17' or previous['TR17_arm']!=manifest['TR17_arm']:
        raise ValueError('Cross-arm or old-stage continuation forbidden')
    spec=manifest['source_v2']
    if manifest.get('TR17_frozen_start'):
        from types import SimpleNamespace
        from .fo_v2.io_budget import ReadEnvelope
        from .fo_v2.durable import HashEvidence
        from .fo_v2.checkpoint import Checkpoints
        from .framework_v2_training import semantic_digest
        path=source/'TR17-frozen-start-index.json'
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
    else:
        from .tr17_candidate_switches import switches as candidate_switches
        options=candidate_switches(manifest['training_config'])
        value,point,mapping=read_full(source,source.name,manifest['existing_restore_source']['lease_epoch'],spec['index_sha256'],reuse_validated=options['source_restore_transaction'])
    if point!=spec['point']:raise ValueError('Source point differs')
    stage_interruption(source,job,manifest.get('TR17_failed_source_interruption'),point,spec['index_sha256'])
    if previous.get('engineering_only') and not manifest['engineering_only']:
        start=manifest.get('TR17_frozen_start')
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


def prepare(root,job,ticket,manifest,engine_hash):
    from .server_workspace import admit
    from .archive_prefix import canonical_hash,validate_prefix
    from .checkpoint_refs import commit_checkpoint
    from .training_checkpoint import pending_references,load_training_checkpoint
    validate_remote(manifest['TR13_runtime_scope'],manifest['mode'],manifest['new_diagnostic_identity'])
    arm=manifest['TR17_arm'];validate_training(manifest['training_config'],arm)
    if engine_hash!=manifest['training_config']['engine_manifest_sha256']:raise ValueError('Frozen native engine identity differs')
    admit(root,manifest['reserved_future_bytes'])
    fork=manifest.get('TR17_fork_input')
    if fork:
        path=job/'control/inputs/TR17-fork.pt'
        if sha256(path)!=fork['sha256'] or path.stat().st_size!=fork['bytes']:raise ValueError('Transferred full CPU fork differs')
        value=load_torch(path,map_location='cpu',weights_only=False)
        if value['TR17_arm']!=arm or checkpoint_decisions(value)!=BASE or value['version']!=107 or value['next_series_id'] or value.get('partial_ppo'):
            raise ValueError('Independent zero-update fork state differs')
        if value['fork_pending_excluded']!=4174 or value['inherited_pending_remaining']!=0:raise ValueError('Old pending exclusion differs')
        value['decision_namespace']='TR17-'+arm+'-engineering-'+job.name
        prefix_path='archive-prefix.json';source_id='TR16-v107-independent-'+arm
    else:value,prefix_path,source_id=_stage_continuation(root,job,ticket,manifest)
    if value['TR17_arm']!=arm or not BASE<=checkpoint_decisions(value)<TARGET:raise ValueError('Arm state regressed or reached endpoint')
    if not manifest['engineering_only'] and manifest.get('TR17_frozen_start'):
        if value['next_series_id'] or value.get('archive_state',{}).get('live_expected'):raise ValueError('Scientific origin must exclude all engineering samples')
        value['decision_namespace']='TR17-'+arm+'-science'
    atomic_torch_save(job/'checkpoint.pt',value,replace=False)
    if fork:
        prefix={'schema_version':1,'origin_run_id':job.name,'archive_inventory_type':'TR17_independent_fork_no_old_pending',
            'archive_inventory_sha256':canonical_hash([]),'origin_config_sha256':canonical_hash(manifest['training_config']),
            'origin_source_manifest_sha256':manifest['framework_v3_manifest_sha256'],
            'fork_parent_proof':value['fork_parent_proof'],'fork_input':fork,
            'checkpoint':{'sha256':sha256(job/'checkpoint.pt'),**{k:value[k] for k in ('version','trained_decisions','next_series_id')}},
            'consumed':[],'tail':[],'consumed_records_root':canonical_hash([]),'consumed_fixed_statistics':{},'full_fixed_statistics':{}}
        validate_prefix(prefix);atomic_json(job/prefix_path,prefix)
    prefix=read_json(job/prefix_path)
    spec={'prefix_path':prefix_path,'prefix_sha256':sha256(job/prefix_path),'initial_checkpoint_sha256':prefix['checkpoint']['sha256']}
    pending=pending_references(value['archive_state']) if value.get('archive_state') else []
    commit_checkpoint(job,job.name,ticket['lease_epoch'],0,'checkpoint.pt',prefix_path,pending,{k:value[k] for k in ('version','trained_decisions','next_series_id')})
    load_training_checkpoint(job,spec,ticket['lease_epoch'])
    config=copy.deepcopy(manifest['training_config'])
    config.update(project_path=str(root),engine_manifest_sha256=engine_hash,archive_restore=spec,
        framework_v2_checkpoint_cadence=manifest['framework_v2_checkpoint_cadence'],checkpoint_interval_seconds=740,
        cooperative_resource_control=True,online_archive={'maximum_pending_bytes':128*2**20},sampling_device='cpu',
        checkpoint_transaction_hash_reuse=True,actual_decision_accounting=ACCOUNTING,
        continuous_parent_actual_decisions=BASE,continuous_parent_PPO_updates=107,
        segment_start_actual_unique=checkpoint_decisions(value),segment_start_PPO_updates=value['version'],segment_source_run_id=source_id,
        TR17_native_acceptance=manifest['engineering_only'],TR17_engineering_case=manifest.get('TR17_engineering_case'),
        require_exact_restored_GPU_state=True,phase_timing=manifest.get('phase_timing'),
        retire_consumed_with_second_checkpoint=True,decision_milestones=[],segment_completion_reserve_seconds=600,
        shared_capacity=manifest.get('shared_capacity'),TR17_initial_CPU_fork=bool(fork))
    readonly=Path('/srv/storage1/project_user/ptcg-hybrid-v3')
    config['readonly_retained_bytes']=sum(p.lstat().st_size for p in readonly.rglob('*') if p.is_file()) if readonly.exists() else 0
    from .tr17_framework import payload_fields
    config.update(payload_fields(manifest))
    atomic_json(job/'payload-config.json',config)
    atomic_json(job/'derived-inheritance.json',{'at':utcnow(),'hypothesis_id':'TR17','arm':arm,'source_run_id':source_id,
        'actual_unique_at_segment_start':checkpoint_decisions(value),'frozen_absolute_endpoint':TARGET,
        'independent_fork':bool(fork),'parent_pending_excluded_and_preserved':4174,
        'partial_PPO_preserved':value.get('partial_ppo') is not None,'all_prior_charges_preserved':True})
    return config
