"""Register only the latest fully audited same-role supervised continuation."""
from pathlib import Path
import argparse
import copy
import hashlib
import json
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow


def ref(path):return {'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path)}


def original_input_capsule(source):
    """Keep fixed input bytes independent of the positive model ancestry."""
    source=Path(source);seen=set()
    for _ in range(64):
        if source.parent!=ROOT/'runs' or source.name in seen:
            raise ValueError('Cyclic or foreign local input capsule ancestry')
        seen.add(source.name)
        path=source/'remote-training-manifest.json';manifest=read_json(path)
        if manifest.get('new_diagnostic_identity')!='PB2':raise ValueError('Cross-phase input capsule')
        parent=manifest.get('input_capsule')
        if not parent:return {'run_id':source.name,'manifest_sha256':sha256(path)},manifest,len(seen)
        source=ROOT/'runs'/parent['run_id'];parent_path=source/'remote-training-manifest.json'
        if sha256(parent_path)!=parent['manifest_sha256']:raise ValueError('Original input capsule manifest changed')
    raise ValueError('Input capsule ancestry exceeds the bounded metadata traversal')


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--role',choices=['BC','OPPONENT_BC'],required=True)
    parser.add_argument('--stop',type=int,required=True)
    parser.add_argument('--batch-aware-checkpoints',action='store_true')
    parser.add_argument('--finish-current-BC-on-disconnect',action='store_true');args=parser.parse_args()
    state_path=ROOT/'research/autonomy/state.json';state=read_json(state_path)
    if state.get('active_run_id') or state.get('active_job'):
        raise ValueError('Original raw and full local archive must be terminal before registration')
    phase=state['forward_phases']['PB2'];arm=phase['arms'][args.role]
    if not arm.get('positive_optimizer_state_exists') or arm.get('training_finished'):
        raise ValueError('Only an unfinished latest positive same-role scientific state may continue')
    protocol=read_json(ROOT/phase['frozen_science_protocol']['path'])
    if args.stop not in protocol['BC_stop_points'][args.role]:
        raise ValueError('The next endpoint must have been frozen before the original scientific pass')
    source=ROOT/'runs'/arm['latest_scientific_source']
    seal=read_json(ROOT/arm['latest_state_seal']['path'])
    proof_path=ROOT/arm['latest_full_archive_audit']['path'];proof=read_json(proof_path)
    if sha256(proof_path)!=arm['latest_full_archive_audit']['sha256'] or not proof['complete']:
        raise ValueError('The complete latest scientific archive audit changed')
    if (proof['source_run_id']!=source.name or proof['learning_role']!=args.role
            or not proof['all_full_original_hashes_verified'] or not proof['within_800_seconds']
            or proof['supervised_state']['complete_training_BO3']>args.stop
            or seal['engineering_only'] or seal['learning_role']!=args.role):
        raise ValueError('Source identity, genuine cursor or full recovery evidence differs')
    previous=read_json(source/'config.json');lease=read_json(source/'remote-job.json')
    index=source/'remote-results/recovery-v2.json'
    if sha256(index)!=proof['source_v2_index_sha256'] or read_json(index)['points'][-1]!=proof['latest_point']:
        raise ValueError('Only the exact latest reliable point may be registered')
    training=read_json(ROOT/previous['training_config_template'])
    training['BC_stop_after_training_BO3']=args.stop
    if args.batch_aware_checkpoints:
        from ptcg_lab.pb2_bc_cadence import SPEC
        training['BC_batch_aware_checkpoint_reserve']=SPEC
    count=len(phase['role_run_ids'][args.role])+1
    label='opponent-bc' if args.role=='OPPONENT_BC' else 'main-bc'
    config_path=ROOT/f'configs/pb2-{label}-science-{count:03d}.json'
    folder=ROOT/f'research/autonomy/activations/PB2-coverage-20261111/{label}-continuation-{count:03d}'
    while config_path.exists() or folder.exists():
        count+=1
        config_path=ROOT/f'configs/pb2-{label}-science-{count:03d}.json'
        folder=ROOT/f'research/autonomy/activations/PB2-coverage-20261111/{label}-continuation-{count:03d}'
    folder.mkdir(exist_ok=False)
    training_path=folder/'training-latest-only.json';atomic_json(training_path,training)
    config=copy.deepcopy(previous)
    for name in ['PB2_fork_input','PB2_frozen_start','PB2_failed_source_interruption']:
        config.pop(name,None)
    manifest_sha=sha256(source/'remote-training-manifest.json')
    config.update(source_run_id=source.name,
        existing_restore_source={'run_id':source.name,'lease_epoch':lease['lease_epoch'],
                                 'identity':lease['identity'],'manifest_sha256':manifest_sha},
        source_v2={'index_sha256':sha256(index),'point':proof['latest_point']},
        PB2_input_capsule={'run_id':source.name,'manifest_sha256':manifest_sha},
        framework_v3_manifest=phase['current_runtime_candidate'],
        PB2_acceptance_bundle=phase['supervised_difference_acceptance'],
        PB2_science_protocol=phase['frozen_science_protocol'],
        training_config_template=training_path.relative_to(ROOT).as_posix(),
        training_config_template_sha256=sha256(training_path),
        TR17_lineage_parent_run_id=source.name,
        primary_change=f'Latest-only ORIGINAL {args.role} continuation from actual revision{proof["supervised_state"]["positive_optimizer_steps"]}/completeBO3{proof["supervised_state"]["complete_training_BO3"]} to the already frozen stop{args.stop}; no parent restart or repeated update',
        PB2_latest_scientific_state_seal=arm['latest_state_seal'])
    if args.finish_current_BC_on_disconnect:
        if args.role!='OPPONENT_BC':raise ValueError('Finite receiver-independent mode is only for this shared opponent BC pass')
        from ptcg_lab.pb2_finite_BC import SPEC
        config['PB2_finish_current_BC_on_disconnect']=SPEC
        config['reserved_future_bytes']=3*1024**3//2
    if proof.get('GPU_restore_required_inline_before_next_optimizer'):
        config['PB2_inline_GPU_restore_obligation']=arm['latest_state_seal']
    catalog_path=proof_path.parent/'verified-archive-catalog.json';catalog=read_json(catalog_path)
    if not catalog['all_full_raw_and_encoded_SHA256_verified']:
        raise ValueError('Every reused original-byte archive input needs a complete hash proof')
    config['local_archive_sources']=catalog['objects']
    # Reuse only immutable uploaded blobs. The actual latest model/Adam/RNG
    # comes from existing_restore_source/source_v2, never this input capsule.
    from ptcg_lab.pb2_server import input_objects
    _,mapping,_,_=input_objects(ROOT,ROOT,config)
    capsule,original_manifest,levels=original_input_capsule(source)
    old_mapping={row['path']:row for row in original_manifest['file_map']}
    if any(old_mapping.get(row['path'])!=row for row in mapping):
        raise ValueError('The old capsule does not contain every exact new input blob')
    config['PB2_input_capsule']=capsule
    if config_path.exists():raise FileExistsError('Immutable continuation configuration')
    atomic_json(config_path,config)
    registry_path=ROOT/'research/autonomy/PB2-approved-configurations.json';registry=read_json(registry_path)
    digest=hashlib.sha256(json.dumps(config,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    registry['configs'][digest]={**ref(config_path),'role':args.role,'latest_scientific_source':source.name,
                                'full_latest_original_hashes_verified':True}
    atomic_json(registry_path,registry)
    from ptcg_lab.pb2_scope import validate_stage
    from ptcg_lab.shared_server_safety import validate_shared_server_job
    validate_stage(ROOT,config,read_json(ROOT/'research/autonomy/policy.json'),state,True,False)
    validate_shared_server_job(ROOT,config,state)
    phase['last_prepared_config']=ref(config_path)
    state.update(updated_at=utcnow(),last_completed_action='Registered exact latest same-role BC continuation, immutable input blobs reused, original updates and all RNG/cursor retained')
    atomic_json(state_path,state)
    print({'config':ref(config_path),'actual_start_BO3':proof['supervised_state']['complete_training_BO3'],
           'actual_start_revision':proof['supervised_state']['positive_optimizer_steps'],'fixed_stop':args.stop,
           'unchanged_input_bytes':True,'flattened_capsule':capsule,
           'previous_capsule_levels':levels,'independent_origin_restart':False})


if __name__=='__main__':main()
