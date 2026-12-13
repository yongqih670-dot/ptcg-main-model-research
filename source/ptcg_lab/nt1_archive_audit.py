"""Controlled local full-byte archive, semantic recovery and endpoint audit."""
import hashlib
import io
import json
import os
from pathlib import Path
import torch
from .io import read_json,atomic_json,sha256,utcnow
from .archive_compressed import verify_archive
from .archive_ack import validate_ack
from .remote_lease import validate_no_unreconciled_remote
from .fo_v2.durable import canonical
from .framework_v2_training import semantic_digest,pending_digests
from .ppo_accounting import checkpoint_decisions,update_decisions


def source_report_directory(output,ordinal):
    output=Path(output)
    return output/f's{ordinal:02d}'/output.name


def run(config,output):
    if config.get('source_run_ids'):
        output=Path(output);reports={}
        import subprocess,sys
        with (output/'durable-queue-regression.log').open('wb') as log:
            checked=subprocess.run([sys.executable,'-X','utf8','-m','unittest','tests.test_nt1_durable_queue_keepalive','-v'],
                cwd=Path(config['project_path']),stdout=log,stderr=subprocess.STDOUT,timeout=300)
        if checked.returncode:raise ValueError('Actual durable queue/save callback regression failed')
        for ordinal,source_id in enumerate(config['source_run_ids']):
            # Source identity is hash-bound in the report. Short ordinal paths
            # keep atomic temporary report files within Windows MAX_PATH.
            child=source_report_directory(output,ordinal);child.mkdir(parents=True,exist_ok=False)
            per_source={**config,'source_run_ids':None,'source_run_id':source_id}
            if source_id in config.get('failed_source_recovery',{}):per_source['failure_recovery']=config['failed_source_recovery'][source_id]
            run(per_source,child)
            reports[source_id]={'path':(child/'metrics.json').relative_to(Path(config['project_path'])).as_posix(),'sha256':sha256(child/'metrics.json'),
                'catalog':{'path':(child/'verified-archive-catalog.json').relative_to(Path(config['project_path'])).as_posix(),'sha256':sha256(child/'verified-archive-catalog.json')}}
        atomic_json(output/'metrics.json',{'at':utcnow(),'complete':True,'engineering_only':True,'scientific_decision_credit':0,
            'source_reports':reports,'all_complete_original_bytes_hashes_semantic_state_and_ACKs_verified':True,
            'outbox_keepalive_actual_file_commit_regression':{'complete':True,'CPU_only':True,'long_elapsed_is_virtual':True,
                'log_sha256':sha256(output/'durable-queue-regression.log')}})
        return
    output=Path(output);root=Path(config['project_path']);source=root/'runs'/config['source_run_id']
    if os.environ.get('PTCG_JOB_RUN_ID')!=output.name:raise ValueError('Controlled local archive audit required')
    for prior in []:
        from .tr13_terminal_archive import complete
        complete(root,{'source_run_id':prior,'prior_archive_catalogs':[]},output)
    if False:
        from .nt1_terminal_archive import complete
        complete(root,config,output)
    if False:
        from .nt1_capacity_difference import run as capacity_difference
        capacity_difference(root,source,output)
    lease=read_json(source/'remote-job.json');validate_no_unreconciled_remote(root,{'remote_job':lease})
    failure_recovery=config.get('failure_recovery')
    if failure_recovery:
        path=root/failure_recovery['path']
        if sha256(path)!=failure_recovery['sha256'] or read_json(path)['failed_run_id']!=source.name:
            raise ValueError('Registered failed-source byte recovery evidence differs')
    metrics=read_json(source/'metrics.json') if (source/'metrics.json').exists() else {}
    if not metrics and not failure_recovery:raise ValueError('Missing terminal scientific metrics')
    index=read_json(source/'remote-results/recovery-v2.json')
    source_config=read_json(source/'config.json')
    if source_config.get('shared_capacity') and source_config.get('parent_acceptance_only'):
        quota=read_json(source/'remote-results/shared-capacity-CPU-acceptance.json')
        if not quota.get('complete') or quota.get('observed_CPU_quotas')!=[2,1,4] or not quota.get('only_exact_owned_service_modified'):
            raise ValueError('Measured owned CPU4/2/1 acceptance is incomplete')
    cold=read_json(source/'remote-results/framework-v2-cold-recovery.json') if (source/'remote-results/framework-v2-cold-recovery.json').exists() else {}
    reuse=None
    arm=source_config['NT1_arm']
    latest_only=config.get('latest_only',False)
    if reuse:
        from .nt1_acceptance_reuse import validate_local as validate_reuse,validate_targeted_difference
        if failure_recovery:
            validate_targeted_difference(root,reuse,failure_recovery)
            registered=read_json(root/failure_recovery['path'])
            if registered['source_run_id']!=source.name or registered['recovery_index_sha256']!=sha256(source/'remote-results/recovery-v2.json'):
                raise ValueError('Failed positive-update source changed')
        else:validate_reuse(root,reuse)
    checked=cold.get('checked_points',cold.get('two_points',[]))
    if (not cold.get('complete') and not failure_recovery) or len(index['points'])!=2:
        raise ValueError('Reliable recovery points and fresh server proof required')
    if not latest_only and not failure_recovery and len(checked)!=2:raise ValueError('Initial two-point recovery acceptance required')
    if latest_only and not failure_recovery and not any(row['generation']==index['points'][-1]['generation'] for row in checked):
        raise ValueError('Latest point cold proof missing')
    cadence=[json.loads(line) for line in (source/'remote-results/framework-v2-cadence.jsonl').read_text(encoding='utf-8').splitlines() if line]
    gaps=[row['reliable_commit_gap_seconds'] for row in cadence if row.get('reliable_commit_gap_seconds') is not None]
    violations=[row for row in cadence if row.get('reliable_commit_gap_seconds',0) is not None and row.get('reliable_commit_gap_seconds',0)>800]
    if not gaps:raise ValueError('Missing actual native reliable commit evidence')
    if violations:
        allowed=read_json(root/failure_recovery['path']).get('historical_cadence_breach') if failure_recovery else None
        if not allowed or allowed.get('cadence_file_sha256')!=sha256(source/'remote-results/framework-v2-cadence.jsonl') or allowed.get('events')!=violations:
            raise ValueError('Native reliable commit gap was not within800 seconds')
        if allowed.get('requires_forward_repair_and_latest_exact_GPU_restore') is not True:
            raise ValueError('Historical breach cannot authorize unrepaired continuation')
    if (index['run_id'],index['epoch'])!=(source.name,lease['lease_epoch']):raise ValueError('Recovery owner differs')
    archive=source/'online-archive';catalog={};by_object={};count=0
    for path in sorted((archive/source.name/'acks').glob('*.json')):
        ack=read_json(path)
        validate_ack(ack,source.name,lease['lease_epoch'],ack['object'],ack['sha256'],ack['bytes'],ack['sequence'])
        if ack['object'] in by_object:raise ValueError('Duplicate archive object')
        by_object[ack['object']]=ack;count+=1
        if ack['sha256'] not in catalog:
            verify_archive(archive,ack)
            catalog[ack['sha256']]={'storage':'gzip_ack','sha256':ack['sha256'],
                'archive_root':archive.relative_to(root).as_posix(),'ack':ack}
        elif catalog[ack['sha256']]['ack']['bytes']!=ack['bytes']:raise ValueError('Conflicting identical raw SHA')
    if not count:raise ValueError('No original-byte archive ACKs')
    cache={}
    def payload(ref):
        ack=by_object.get(ref['path'])
        if not ack or (ack['sha256'],ack['bytes'])!=(ref['sha256'],ref['bytes']):
            raise ValueError('Recovery graph omitted a complete original-byte archive ACK: '+ref['path'])
        if ref['sha256'] not in cache:cache[ref['sha256']]=verify_archive(archive,ack,collect=True)
        return cache[ref['sha256']]
    frozen_start=None
    frozen_path=source/'remote-results/NT1-frozen-start-index.json'
    if frozen_path.exists():
        from .tensor_io import load_torch
        frozen=read_json(frozen_path)
        if (frozen['run_id'],frozen['epoch'])!=(source.name,lease['lease_epoch']) or len(frozen['points'])!=2:
            raise ValueError('Independent zero-update fork owner/two points differ')
        phase=read_json(root/'research/autonomy/state.json')['forward_phases']['NT1']
        original_ref=phase['arms'][arm]['CPU_fork_candidate'];original_path=root/original_ref['path']
        if sha256(original_path)!=original_ref['sha256']:raise ValueError('Original CPU fork changed')
        original=load_torch(original_path,map_location='cpu',weights_only=False)
        for start_point in frozen['points']:
            start_body={k:v for k,v in start_point.items() if k not in ('commit_id','manifest')}
            if hashlib.sha256(canonical(start_body)).hexdigest()!=start_point['commit_id']:raise ValueError('Frozen fork point digest differs')
            desc=json.loads(payload(start_point['manifest']))
            if desc!={'schema':3,'run_id':source.name,'epoch':lease['lease_epoch'],'point':{k:v for k,v in start_point.items() if k!='manifest'}}:
                raise ValueError('Frozen fork descriptor differs')
            initial={**torch.load(io.BytesIO(payload(start_point['model']['object'])),map_location='cpu',weights_only=False),
                **torch.load(io.BytesIO(payload(start_point['tail'])),map_location='cpu',weights_only=False)}
            initial_map=initial.pop('v2_reference_map');expected=initial.pop('state_semantic_sha256')
            if semantic_digest(initial)!=expected or checkpoint_decisions(initial)!=939244 or initial['version']!=120 or initial['next_series_id']!=0 or initial.get('partial_ppo'):
                raise ValueError('Frozen scientific origin contains engineering updates or samples')
            for name in ('model','optimizer'):
                if semantic_digest(initial[name])!=semantic_digest(original[name]):raise ValueError('GPU-zero fork changed CPU actor/value/Adam')
            if semantic_digest({k:initial['rng'][k] for k in ('python','numpy','torch')})!=semantic_digest({k:original['rng'][k] for k in ('python','numpy','torch')}):
                raise ValueError('GPU-zero fork changed frozen CPU sampling RNG')
            if not initial['rng']['cuda'] or initial['archive_state']['live_expected'] or initial['fork_pending_excluded']!=0:
                raise ValueError('GPU origin lacks initialized CUDA streams or admitted pending exclusion')
            for ref in start_point['references']:payload(ref)
        frozen_start={'source_run_id':source.name,'index_sha256':sha256(frozen_path),'point':frozen['points'][-1],
            'two_zero_update_points_verified':True,'inherited_B_actor_value_Adam_and_new_empty_groups_exact':True,
            'new_CPU_sampling_RNG_exact':True,'CUDA_streams_initialized_and_bound':True,'no_engineering_samples_or_updates_in_origin':True}
    recovered=[];last=None;previous=None
    points=index['points'][-1:] if latest_only else index['points']
    if len(index['points'])!=2 or index['points'][1]['generation']!=index['points'][0]['generation']+1:
        raise ValueError('Two consecutive reliable points must remain retained')
    for point in points:
        body={k:v for k,v in point.items() if k not in ('commit_id','manifest')}
        if hashlib.sha256(canonical(body)).hexdigest()!=point['commit_id']:raise ValueError('Recovery point digest differs')
        if previous and point['generation']!=previous['generation']+1:raise ValueError('Recovery generations differ')
        previous=point
        descriptor=json.loads(payload(point['manifest']))
        if descriptor!={'schema':3,'run_id':source.name,'epoch':lease['lease_epoch'],
                        'point':{k:v for k,v in point.items() if k!='manifest'}}:raise ValueError('Immutable descriptor differs')
        model=torch.load(io.BytesIO(payload(point['model']['object'])),map_location='cpu',weights_only=False)
        tail=torch.load(io.BytesIO(payload(point['tail'])),map_location='cpu',weights_only=False)
        value={**model,**tail};mapping=value.pop('v2_reference_map');expected=value.pop('state_semantic_sha256')
        if reuse:
            from .nt1_acceptance_reuse import check_state
            check_state(value,reuse)
        if point['model'].get('state_revision')!=value.get('model_state_revision'):raise ValueError('Partial model/tail revision differs')
        if semantic_digest(value)!=expected:raise ValueError('Local full state semantic digest differs')
        if any(value[k]!=point['cursor'][k] for k in point['cursor']):raise ValueError('Local cursor differs')
        for ref in point['references']:
            ack=by_object.get(ref['path'])
            if not ack or (ack['sha256'],ack['bytes'])!=(ref['sha256'],ref['bytes']):raise ValueError('Missing full archive reference')
        required=pending_digests(value['archive_state'])
        required.update({r['path']:r['sha256'] for r in value['league']['snapshots']})
        if not set(required)<=set(mapping):raise ValueError('Full pending or league reference map omitted')
        for name,digest in required.items():
            if mapping[name]['sha256']!=digest:raise ValueError('Canonical reference binding differs')
        if value['fork_pending_excluded']!=0 or value['inherited_pending_remaining']!=0:
            raise ValueError('NT1 fork exclusion changed')
        from .nt1_policy import validate_options
        options=validate_options(value.get('model_extensions'))
        if options['tactical_mode']!=('zero' if arm=='D0' else 'public'):raise ValueError('NT1 arm mode differs')
        if len(value['optimizer']['param_groups'])!=4:raise ValueError('Inherited two plus new two Adam groups required')
        if not {'base.value_mlp.2.weight','base.value_mlp.2.bias','memory.weight_ih','memory.weight_hh',
                'zone_attention.0.in_proj_weight','policy_residual.2.weight','value_residual.weight',
                'tactical_policy_residual.2.weight','tactical_value_residual.2.weight'}<=set(value['model']):
            raise ValueError('Full B and new tactical parameters missing')
        if not value['rng']['cuda']:raise ValueError('Accepted exact CUDA streams missing')
        pending=0
        for row in value['archive_state']['live_expected']:
            if row['policy_version']!=value['version']:continue
            ref=mapping[f"series/{row['series_id']:06d}.json"]
            summary=json.loads(payload(ref))
            if summary['statuses']!=['DONE','DONE'] or summary['trajectory_sha256']!=row['trajectory_sha256']:
                raise ValueError('Incomplete or changed pending BO3')
            pending+=summary['learner_decisions']
        if value.get('partial_ppo') is not None:
            from .nt1_transaction import validate
            rows=[]
            for record in value['archive_state']['live_expected']:
                if record['policy_version']==value['version']:
                    rows.extend(torch.load(io.BytesIO(payload(mapping[record['trajectory_path']])),map_location='cpu',weights_only=False)['decisions'])
            validate(value['partial_ppo'],len(rows),2,decisions=rows)
            if any(d['decision_namespace']!=value['decision_namespace'] for d in rows):raise ValueError('Mixed arm partial input')
        actual=checkpoint_decisions(value)
        if config.get('baseline_update_digest') and semantic_digest(value['updates'][:120])!=config['baseline_update_digest']:
            raise ValueError('Historical107 PPO updates changed')
        if value.get('NT1_arm')!=arm or set(value['rng'])!={'python','numpy','torch','cuda'} or 'cpu_sampler_rng' not in value:
            raise ValueError('Incomplete inherited model/optimizer/RNG')
        if not failure_recovery and not any(p['generation']==point['generation'] and p['full_CPU_and_GPU_values_RNG_exact'] for p in checked):
            raise ValueError('Cold server proof belongs to a different generation')
        recovered.append({'generation':point['generation'],'cursor':point['cursor'],
            'actual_unique':actual,'pending_decisions':pending,'partial_PPO':value.get('partial_ppo') is not None,
            'semantic_sha256':expected})
        last=value
    if last is None:raise ValueError('No complete recovery state')
    new=last['updates'][120:];ids=[sid for r in new for sid in r['series_ids']]
    if len(ids)!=len(set(ids)):raise ValueError('A complete BO3 was optimized twice across NT1 updates')
    actual=checkpoint_decisions(last)
    if actual!=939244+sum(update_decisions(row) for row in new):raise ValueError('Incremental decision accounting differs')
    inherited=sum(r.get('inherited_pending_first_epoch_coverage',0) for r in new)
    sampled=sum(r.get('new_sampling_first_epoch_coverage',0) for r in new)
    if new and (not 0<=inherited<=0 or inherited+sampled!=actual-939244):raise ValueError('Inherited/new coverage split differs')
    endpoint=None
    if metrics.get('complete') and not metrics.get('engineering_only'):
        if actual<1039244 or last.get('partial_ppo') is not None:raise ValueError('Fixed endpoint has not completed')
        ack=by_object.get('model.pt')
        if not ack or ack['sha256']!=metrics['model_sha256']:raise ValueError('Endpoint model original ACK differs')
        raw=verify_archive(archive,ack,collect=True)
        weights=torch.load(io.BytesIO(raw),map_location='cpu',weights_only=True)
        if semantic_digest(weights)!=semantic_digest(last['model']):raise ValueError('Endpoint weights differ from committed state')
        target=source/'model.pt'
        if target.exists():
            if sha256(target)!=ack['sha256']:raise ValueError('Never overwrite a different endpoint')
        else:
            with target.open('xb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
        endpoint={'path':target.relative_to(root).as_posix(),'sha256':ack['sha256'],'bytes':len(raw)}
    elif not source_config['engineering_only'] and actual>=1039244 and last.get('partial_ppo') is None:
        # A stop between a full target-reaching commit and the inference export
        # must not reopen scientific training. All source original bytes and the
        # latest CUDA model/Adam/RNG were verified above; export those weights.
        endpoint=export_committed_actor(root,source,last,index['points'][-1])
    atomic_json(output/'verified-archive-catalog.json',{'source_run_id':source.name,'objects':list(catalog.values()),
        'all_full_raw_and_encoded_SHA256_verified':True})
    positive_evidence=positive_optimizer_evidence(root,arm,last) if last.get('model_state_revision',657)>657 else None
    atomic_json(output/'metrics.json',{'at':utcnow(),'complete':True,'engineering_only':True,
        'source_run_id':source.name,'NT1_arm':arm,'frozen_start':frozen_start,'checked_points':recovered,'latest_only':bool(latest_only),
        'two_recovery_points_retained':True,'reused_acceptance':reuse['reference'] if reuse else None,
        'archive_ACKs':count,'unique_raw_objects':len(catalog),
        'local_and_server_full_recovery_verified':not bool(failure_recovery),
        'local_full_state_recovery_verified':True,'server_fresh_GPU_recovery_pending':bool(failure_recovery),
        'all_full_original_hashes_verified':True,
        'storage_capacity_difference_passed':False,
        'actual_unique':actual,'new_unique':actual-939244,'new_PPO_updates':len(new),
        'baseline_update_digest':semantic_digest(last['updates'][:120]),
        'inherited_pending_first_epoch_coverage':inherited,'new_sampling_first_epoch_coverage':sampled,
        'latest_pending_decisions':recovered[-1]['pending_decisions'],'source_v2_index_sha256':sha256(source/'remote-results/recovery-v2.json'),
        'latest_point':index['points'][-1],'endpoint_model':endpoint,'optimizer_steps_executed':0,
        'maximum_reliable_commit_gap_seconds':max(gaps),'within_800_seconds':max(gaps)<=800,'within_600_seconds':max(gaps)<=600,
        'historical_cadence_breach_preserved':bool(violations),
        'all_data_retained_no_GitHub_upload':True,'positive_B_and_new_tactical_Adam_evidence':positive_evidence,'promotion_eligible':False})


def positive_optimizer_evidence(root,arm,value):
    """Inspect actual archived tensor deltas; perform no optimizer computation."""
    state=read_json(Path(root)/'research/autonomy/state.json');ref=state['forward_phases']['NT1']['arms'][arm]['CPU_fork_candidate']
    path=Path(root)/ref['path']
    if sha256(path)!=ref['sha256']:raise ValueError('Original NT1 CPU fork changed')
    initial=torch.load(path,map_location='cpu',weights_only=False)
    changed=[name for name,tensor in value['model'].items() if not torch.equal(tensor,initial['model'][name])]
    checks={'inherited_trunk_changed':any(name.startswith('base.') for name in changed),
            'inherited_GRU_changed':any(name.startswith('memory.') for name in changed),
            'inherited_residual_changed':any(name.startswith('policy_residual.') for name in changed),
            'new_tactical_policy_output_changed':'tactical_policy_residual.2.weight' in changed,
            'new_tactical_value_output_changed':'tactical_value_residual.2.weight' in changed}
    if not all(checks.values()):raise ValueError('Actual positive NT1 Adam step did not reach both inherited B and new outputs: '+str(checks))
    old=initial['optimizer']['state'];new=value['optimizer']['state']
    if not set(old)<=set(new):raise ValueError('Inherited Adam state was discarded')
    advances=[float(new[index]['step'])-float(old[index]['step']) for index in old]
    if min(advances)<0 or max(advances)<=0:raise ValueError('Inherited Adam steps regressed or never advanced')
    fresh=[index for group in value['optimizer']['param_groups'][2:] for index in group['params']]
    if not any(index in new and float(new[index]['step'])>0 for index in fresh):raise ValueError('No actual new tactical Adam state')
    return {'complete':True,**checks,'changed_tensor_count':len(changed),'inherited_Adam_step_advance_min_max':[min(advances),max(advances)],
            'new_tactical_Adam_initialized_after_positive_step':True,'initial_CPU_fork':ref,'additional_optimizer_steps_executed':0}


def export_committed_actor(root,source,value,point):
    from .tensor_io import atomic_torch_save
    root=Path(root);source=Path(source);target=source/'endpoint-actor-from-committed-state.pt'
    expected=semantic_digest(value['model'])
    if target.exists():
        if semantic_digest(torch.load(target,map_location='cpu',weights_only=True))!=expected:
            raise ValueError('Never overwrite a different committed endpoint actor')
    else:atomic_torch_save(target,value['model'],replace=False)
    if semantic_digest(torch.load(target,map_location='cpu',weights_only=True))!=expected:
        raise ValueError('Committed endpoint inference export failed roundtrip')
    return {'path':target.relative_to(root).as_posix(),'sha256':sha256(target),'bytes':target.stat().st_size,
        'exported_from_verified_complete_checkpoint':point['commit_id'],'actor_semantic_sha256':expected,
        'scientific_optimizer_steps_executed':0,'source_full_original_bytes_retained_both_local_and_server':True}
