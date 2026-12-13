"""Seal only actual original same-arm scientific PPO states and exact exports."""
from pathlib import Path
import argparse,copy,shutil,sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.pb2_scope import phase_name
from scripts.freeze_PB2_main_scheme import ref
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--run',required=True);a=parser.parse_args()
    sp=ROOT/'research/autonomy/state.json';s=read_json(sp)
    if s.get('active_job') or s.get('active_run_id'):raise ValueError('Original raw must be terminal')
    run=(ROOT/'runs'/a.run).resolve()
    if run.parent!=ROOT/'runs':raise ValueError('An original registered training raw is required')
    c=read_json(run/'config.json');stage=phase_name(c);ph=s['forward_phases'][stage]
    if run.name not in ph['training_run_ids']:raise ValueError('An original registered training raw is required')
    m=read_json(run/'metrics.json');role=c['PB2_learning_role']
    if c['engineering_only'] or role not in ('C','D') or ph['role_run_ids'][role][-1]!=run.name:raise ValueError('Latest actual same-arm science only')
    pr=run/'postflight'/run.name/'metrics.json';proof=read_json(pr)
    if (not proof['complete'] or proof['source_run_id']!=run.name or proof['learning_role']!=role
            or not proof['all_full_original_hashes_verified'] or not proof['two_recovery_points_retained']
            or not proof['within_800_seconds'] or not (proof.get('positive_optimizer_evidence') or {}).get('complete')):
        raise ValueError('Actual positive optimizer, original full hashes and complete cold state required')
    binding=ph['frozen_science_protocol'] if stage=='AC1' else ph['main_science_protocol']
    if ref(ROOT/binding['path'])!=binding:raise ValueError('Fixed endpoint protocol changed')
    protocol=read_json(ROOT/binding['path']);target=protocol['PPO_effective_unique_decisions_per_arm']
    if c['target_decisions']!=target or c['PB2_science_protocol']!=binding:raise ValueError('Fixed endpoint changed')
    if c.get('PB2_fork_input'):
        if c['PB2_fork_input']!=ph['arms'][role]['initial_CPU_origin']:raise ValueError('Original zero origin differs')
    else:
        prior_ref=c['PB2_latest_scientific_state_seal'];prior=read_json(ROOT/prior_ref['path'])
        if sha256(ROOT/prior_ref['path'])!=prior_ref['sha256'] or prior['learning_role']!=role or prior['source_run_id']!=c['source_run_id']:
            raise ValueError('Original latest-only scientific lineage differs')
        if proof['actual_unique']<prior['actual_effective_unique']:raise ValueError('Effective unique accounting regressed')
    complete=bool(m['complete'] and proof['actual_unique']>=target and proof['endpoint_model'] and not proof['checked_points'][-1]['partial_PPO'] and proof['latest_pending_decisions']==0)
    endpoint=proof['endpoint_model'];export=None
    stage_base=protocol['parent_stage_unique'] if stage=='AC1' else 0
    credit=proof['actual_unique']-stage_base
    origin=protocol['parent_full_state'] if stage=='AC1' else ph['arms'][role]['initial_CPU_origin']
    bundle_name='ac1-A-coverage-endpoint' if stage=='AC1' else f'pb2-{role}-PPO-endpoint'
    if complete:
        training=read_json(ROOT/c['training_config_template']);folder=ROOT/'agents/learned'/bundle_name
        if folder.exists():raise FileExistsError('Never replace a sealed scientific endpoint')
        shutil.copytree(ROOT/training['bundle_path'],folder,ignore=shutil.ignore_patterns('model.pt','__pycache__','*.pyc'))
        if sha256(ROOT/endpoint['path'])!=endpoint['sha256']:raise ValueError('Exact exported actor changed')
        shutil.copyfile(ROOT/endpoint['path'],folder/'model.pt')
        spec=read_json(folder/'spec.json');spec.update(id=bundle_name,path=folder.relative_to(ROOT).as_posix(),
            model_sha256=endpoint['sha256'],training_run_id=run.name,training_config_sha256=sha256(run/'config.json'),
            checkpoint_version=proof['latest_point']['cursor']['version'],lineage_effective_unique=939244+proof['actual_unique'],
            stage_effective_unique=credit,scientific_training_decisions=credit,PB2_role=role,
            PB2_compatibility_probe_only=False,nominal_fixed_stage_target=target-stage_base,actual_full_state_proof=ref(pr))
        atomic_json(folder/'spec.json',spec);atomic_json(folder/'PB2-scientific-provenance.json',{'at':utcnow(),
            'source_run_id':run.name,'original_independent_origin':origin,
            'full_CPU_archive_proof':ref(pr),'actual_effective_unique':proof['actual_unique'],'nominal_fixed_target':target,
            'whole_BO3_and_minibatch_overshoot_retained':True,'no_engineering_state_adopted':True,'no_test_or_checkpoint_selection':True})
        export={'bundle_path':folder.relative_to(ROOT).as_posix(),'spec':ref(folder/'spec.json'),'model':ref(folder/'model.pt')}
    out=run/'SCIENTIFIC_PPO_STATE_SEALED.json'
    if out.exists():raise FileExistsError('Immutable scientific PPO seal')
    report={'at':utcnow(),'complete':complete,'engineering_only':False,'learning_role':role,'source_run_id':run.name,
        'nominal_fixed_effective_unique_target':target,'actual_effective_unique':proof['actual_unique'],
        'whole_BO3_minibatch_overshoot':max(0,proof['actual_unique']-target),'actual_PPO_updates':proof['new_PPO_updates'],
        'latest_pending_decisions':proof['latest_pending_decisions'],'partial_PPO_preserved':proof['checked_points'][-1]['partial_PPO'],
        'full_CPU_archive_proof':ref(pr),'all_original_hash_ACKs_and_two_recovery_points_verified':True,
        'full_state_semantic_sha256':proof['full_state_semantic_sha256'],'latest_point':proof['latest_point'],
        'original_independent_CPU_origin':origin,'export':export,
        'no_engineering_or_test_input_adoption':True,'no_best_checkpoint_selected':True,'all_original_costs_and_failures_retained':True}
    atomic_json(out,report);arm=ph['arms'][role]
    arm.update(latest_scientific_source=run.name,positive_optimizer_state_exists=True,latest_full_archive_audit=ref(pr),
        latest_state_seal=ref(out),latest_source_v2={'index_sha256':proof['source_v2_index_sha256'],'point':proof['latest_point']},
        training_finished=complete,actual_effective_unique=proof['actual_unique'])
    if export:arm['exported_endpoint']=export
    s.update(updated_at=utcnow(),last_completed_action=role+' original scientific PPO state sealed; '+('fixed endpoint complete' if complete else 'latest-only continuation required'))
    if stage=='AC1':
        arm['stage_new_effective_unique']=credit
        ph['status']='training_complete' if complete else 'science'
        s.update(current_phase='AC1_TRAINING_COMPLETE' if complete else 'AC1_LATEST_ARCHIVED',
                 next_action='Run the frozen fresh comparison between A and AC1.' if complete else 'Resume only the exact latest AC1 training state.')
    atomic_json(sp,s);lp=ROOT/'research/autonomy/latest-continuation.json';latest=read_json(lp)
    next_action=s['next_action'] if stage=='AC1' else 'Continue only unfinished original same-arm latest full state; after both fixed endpoints seal all four models before native/offline test'
    latest.update(at=utcnow(),budget_snapshot=s['budget_used'],next_action=next_action)
    latest[stage]=ph
    if stage=='AC1':latest['current_phase']=s['current_phase']
    atomic_json(lp,latest);print({'sealed':ref(out),'complete':complete,'actual_effective_unique':proof['actual_unique'],'export':export})
if __name__=='__main__':main()
