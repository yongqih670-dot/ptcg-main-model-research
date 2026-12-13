"""Seal only real same-role scientific BC checkpoints and byte-exact exports."""
from pathlib import Path
import argparse,copy,json,shutil,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow


def ref(path):return {'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path)}


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--run',required=True);args=parser.parse_args()
    state_path=ROOT/'research/autonomy/state.json';s=read_json(state_path);phase=s['forward_phases']['PB2']
    if s.get('active_job') or s.get('active_run_id'):raise ValueError('Idle sole controller only')
    run=ROOT/'runs'/args.run;c=read_json(run/'config.json');m=read_json(run/'metrics.json')
    role=c['PB2_learning_role'];proof_path=run/'postflight'/run.name/'metrics.json';proof=read_json(proof_path)
    if c['engineering_only'] or role not in ('BC','OPPONENT_BC') or proof['source_run_id']!=run.name or not proof['complete']:
        raise ValueError('Real same-role scientific state and full archive postflight required')
    q=proof['supervised_state'];point=proof['latest_point']
    if (proof['actual_unique'] or proof['new_PPO_updates'] or proof['latest_pending_decisions']
            or not proof['all_full_original_hashes_verified'] or not proof['two_recovery_points_retained']
            or not proof['within_800_seconds'] or not proof['positive_optimizer_evidence']):
        raise ValueError('Complete BC state/ACKs/timing or separate zero PPO credit differs')
    if point['model']['state_revision']!=q['positive_optimizer_steps']:
        raise ValueError('Actual optimizer/model/input cursor revisions differ')
    training=read_json(ROOT/c['training_config_template'])
    if (m['validation_before']['complete_BO3_ids']!=training['BC_validation_episode_ids']
            or m['validation_before']['dataset_manifest']['sha256']!=c['PB2_supervised_dataset_local']['sha256']):
        raise ValueError('Frozen before-training teacher-validation population changed')
    continued_source=None
    if not c.get('PB2_fork_input'):
        continued_source=c['PB2_latest_scientific_state_seal']
        prior_path=ROOT/continued_source['path']
        if sha256(prior_path)!=continued_source['sha256']:
            raise ValueError('Original latest same-role scientific seal changed')
        prior_seal=read_json(prior_path);prior_ref=prior_seal['full_CPU_archive_proof']
        if sha256(ROOT/prior_ref['path'])!=prior_ref['sha256']:
            raise ValueError('Original complete-state archive proof changed')
        prior=read_json(ROOT/prior_ref['path']);before=prior['supervised_state']
        if (prior['source_run_id']!=c['source_run_id'] or prior_seal['learning_role']!=role
                or q['input_identity_sha256']!=before['input_identity_sha256']
                or q['group_order']!=before['group_order']
                or q['logs'][:before['positive_optimizer_steps']]!=before['logs']
                or q['positive_optimizer_steps']<before['positive_optimizer_steps']
                or m['validation_before']!=prior_seal['fixed_validation_before']):
            raise ValueError('Continued original optimizer-log prefix, data order or validation baseline is not exact')
    endpoint=proof['endpoint_model'];export=None
    # A fully trained cursor can still be waiting for its fixed validation.
    # Preserve that latest positive state without exporting an incomplete endpoint.
    gpu_restore=proof.get('latest_GPU_restore_verified',True)
    if not gpu_restore and (not proof.get('GPU_restore_required_inline_before_next_optimizer')
            or not proof.get('interrupted_scientific_source_scope')):
        raise ValueError('A CPU-only interrupted source requires an explicit next inline GPU restore')
    complete=bool(q['finished'] and m['complete'] and gpu_restore)
    stage_reached=bool(m.get('BC_stage_endpoint_reached'))
    protocol=read_json(ROOT/phase['frozen_science_protocol']['path'])
    pilot_stop=protocol['BC_stop_points']['BC'][0] if protocol['BC_stop_points']['BC'] else None
    pilot=bool(role=='BC' and not complete and stage_reached
               and training['BC_stop_after_training_BO3']==pilot_stop and q['complete_training_BO3']==pilot_stop
               and q['game_offset']==0)
    if complete or pilot:
        if ((complete and not m['complete']) or not endpoint or not m['validation_after']
                or m['validation_after']['source_model_revision']!=q['positive_optimizer_steps']
                or m['validation_after']['complete_BO3_ids']!=training['BC_validation_episode_ids']):
            raise ValueError('The final fixed full-pass endpoint and same-model validation are required')
        original=ROOT/training['bundle_path']
        name=f'pb2-main-bc-pilot{pilot_stop}' if pilot else 'pb2-opponent-bc-endpoint' if role=='OPPONENT_BC' else 'pb2-main-bc-endpoint'
        folder=ROOT/'agents/learned'/name
        if folder.exists():raise FileExistsError('Never replace an exported endpoint')
        shutil.copytree(original,folder,ignore=shutil.ignore_patterns('model.pt','__pycache__','*.pyc'))
        source=ROOT/endpoint['path']
        if sha256(source)!=endpoint['sha256']:raise ValueError('Exported actual actor bytes changed')
        shutil.copyfile(source,folder/'model.pt')
        if sha256(folder/'model.pt')!=endpoint['sha256']:raise ValueError('New endpoint copy differs')
        spec=read_json(folder/'spec.json')
        spec.update(id=name,path=folder.relative_to(ROOT).as_posix(),model_sha256=endpoint['sha256'],
            training_run_id=run.name,training_config_sha256=sha256(run/'config.json'),checkpoint_version=0,
            lineage_effective_unique=939244,stage_effective_unique=0,scientific_training_decisions=0,
            PB2_role=role,PB2_compatibility_probe_only=False,PB2_scientific_PPO_credit_from_BC=0,
            BC_complete_training_BO3=q['complete_training_BO3'],BC_nonforced_exposures=q['nonforced_exposures'],
            BC_positive_optimizer_steps=q['positive_optimizer_steps'],BC_fixed_full_pass=complete,
            BC_fixed_registered_pilot=pilot,BC_registered_pilot_BO3=pilot_stop if pilot else None,
            actual_full_state_proof=ref(proof_path))
        atomic_json(folder/'spec.json',spec)
        atomic_json(folder/'PB2-scientific-provenance.json',{'at':utcnow(),'role':role,'source_run_id':run.name,
            'actual_same_role_complete_state':ref(proof_path),'original_independent_CPU_origin':phase['arms'][role]['initial_CPU_origin'],
            'full_actual_actor_weights':endpoint,'no_engineering_state_adopted':True,'PPO_effective_unique_credit':0,
            'full_BPTT_and_every_batch_numerical_gate_accepted':True,'no_test_rows_or_model_selection':True})
        export={'bundle_path':folder.relative_to(ROOT).as_posix(),'spec':ref(folder/'spec.json'),
            'model':ref(folder/'model.pt'),'all_actual_BC_actor_tensors_inherited':True}
    sealed=run/'SCIENTIFIC_SUPERVISED_ENDPOINT_SEALED.json'
    if sealed.exists():raise FileExistsError('Immutable scientific seal')
    report={'at':utcnow(),'complete':complete,'stage_endpoint_reached':stage_reached,
        'fixed_registered_pilot':pilot,'registered_pilot_BO3':pilot_stop if pilot else None,'engineering_only':False,'learning_role':role,
        'PPO_effective_unique_credit':0,'actual_optimizer_steps':q['positive_optimizer_steps'],
        'actual_complete_training_BO3':q['complete_training_BO3'],'actual_complete_actor_games':q['complete_actor_games'],
        'actual_nonforced_exposures':q['nonforced_exposures'],'full_state_semantic_sha256':proof['full_state_semantic_sha256'],
        'supervised_dataset_manifest':c['PB2_supervised_dataset_local'],'full_CPU_archive_proof':ref(proof_path),
        'all_full_hash_ACKs_verified':True,'two_recovery_points_verified':True,
        'exported_model_sha256':endpoint['sha256'] if endpoint else None,'export':export,
        'fixed_validation_before':m['validation_before'],'fixed_validation_after':m.get('validation_after'),
        'no_engineering_positive_state_or_test_inputs_used':True,'no_best_checkpoint_selected':True}
    report.update(continued_original_scientific_seal=continued_source,
                  original_optimizer_log_prefix_and_data_order_exact=True if continued_source else None,
                  latest_GPU_restore_verified=gpu_restore,
                  GPU_restore_required_inline_before_next_optimizer=not gpu_restore,
                  interrupted_scientific_source_scope=proof.get('interrupted_scientific_source_scope'))
    atomic_json(sealed,report)
    arm=phase['arms'][role]
    arm.update(latest_scientific_source=run.name,positive_optimizer_state_exists=True,latest_full_archive_audit=ref(proof_path),
        latest_state_seal=ref(sealed),latest_source_v2={'index_sha256':proof['source_v2_index_sha256'],'point':point},
        training_finished=complete,actual_BC_complete_BO3=q['complete_training_BO3'],
        actual_BC_nonforced_exposures=q['nonforced_exposures'],actual_positive_optimizer_steps=q['positive_optimizer_steps'])
    if export:arm['exported_pilot' if pilot else 'exported_endpoint']=export
    s.update(updated_at=utcnow(),last_completed_action=role+' real scientific state sealed '+run.name)
    atomic_json(state_path,s)
    latest_path=ROOT/'research/autonomy/latest-continuation.json';latest=read_json(latest_path)
    latest.update(at=utcnow(),PB2=phase,budget_snapshot=s['budget_used'],active_run_id=None,
        next_action='Run frozen same-panel auxiliary after evaluation and construct actual fixed PPO opponents' if role=='OPPONENT_BC' and complete else 'Continue only latest same-role complete state to its frozen endpoint; no parent restart')
    atomic_json(latest_path,latest)
    print({'sealed':ref(sealed),'complete':complete,'role':role,'full_BO3':q['complete_training_BO3'],'actual_steps':q['positive_optimizer_steps'],'export':export})


if __name__=='__main__':main()
