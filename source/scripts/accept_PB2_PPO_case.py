"""Bind only actual original-input native/GPU/PPO/cold/ACK arm evidence."""
from pathlib import Path
import argparse,copy,json,sys,time
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from scripts.freeze_PB2_main_scheme import ref


def main():
    began=time.monotonic();parser=argparse.ArgumentParser();parser.add_argument('--run',required=True);a=parser.parse_args()
    sp=ROOT/'research/autonomy/state.json';s=read_json(sp);ph=s['forward_phases']['PB2'];run=ROOT/'runs'/a.run
    assert not s.get('active_job') and not s.get('active_run_id') and run.name in ph['engineering_run_ids']
    c=read_json(run/'config.json');m=read_json(run/'metrics.json');role=c['PB2_learning_role'];assert role in ('C','D')
    assert c['engineering_only'] and m['complete'] and m['scientific_decision_credit']==0
    assert c['PB2_fork_input']==ph['arms'][role]['initial_CPU_origin'] and c['framework_v3_manifest']==ph['current_runtime_candidate']
    proof_path=run/'postflight'/run.name/'metrics.json'
    if not proof_path.exists():
        from ptcg_lab.pb2_archive_audit import run as audit
        proof_path.parent.mkdir(parents=True,exist_ok=False);audit({'project_path':str(ROOT),'source_run_id':run.name,'latest_only':True},proof_path.parent)
    proof=read_json(proof_path)
    assert proof['complete'] and proof['learning_role']==role and proof['source_run_id']==run.name
    assert proof['all_full_original_hashes_verified'] and proof['two_recovery_points_retained'] and proof['within_800_seconds']
    assert proof['frozen_start']['two_zero_update_points_verified'] and proof['positive_optimizer_evidence']['complete']
    assert proof['actual_unique']==proof['new_PPO_updates']==0 and proof['latest_pending_decisions']>0
    cold_path=run/'remote-results/framework-v2-cold-recovery.json';cold=read_json(cold_path);assert cold['complete'] and cold['fresh_process']
    step_path=run/'remote-results/PB2-cold-next-step-comparison.json';step=read_json(step_path)
    assert step['complete'] and step['fresh_process'] and step['model_optimizer_all_RNG_before_step_exact'] and step['cold_next_step_max_abs']<=5e-6 and step['uninterrupted_repeatability_max_abs']<=5e-6
    bptt_path=run/'remote-results/PB2-real-full-BPTT.json';bptt=read_json(bptt_path);assert bptt['complete'] and bptt['loss_on_second_decision_reaches_first_hidden'] and not bptt['hidden_detached_or_TBPTT']
    parity_path=run/'remote-results/PB2-real-input-parity.json';parity=read_json(parity_path)
    from ptcg_lab.pb2_gpu_checks import validate_parity_metrics
    validate_parity_metrics(parity);assert parity['complete'] and parity['full_complete_game_hidden_replay']
    training=read_json(ROOT/c['training_config_template']);panel_ref=ph['frozen_PPO_opponents'];panel=read_json(ROOT/panel_ref['path'])
    assert c['PB2_opponent_panel']==panel_ref and training['league']['fixed_opponents']==panel['opponents']
    from ptcg_lab.pb2_league import FIXED_WEIGHTS
    assert training['league']['weights']==FIXED_WEIGHTS
    from ptcg_lab.archive_compressed import verify_archive
    catalog=read_json(proof_path.parent/'verified-archive-catalog.json');policies={v['id']:v for v in panel['opponents']};actual=[]
    for row in catalog['objects']:
        ack=row['ack']
        if ack['object'].startswith('series/') and ack['object'].endswith('.json'):
            value=json.loads(verify_archive(ROOT/row['archive_root'],ack,collect=True));assignment=value['assignment'];policy=policies[assignment['opponent_id']]
            assert value['statuses']==['DONE','DONE'] and assignment['exact_deck_sha256']==policy['exact_deck_sha256'] and assignment['frozen_weight']==policy['weight']
            if training['league'].get('engineering_probe_opponent_id'):
                assert training['league']['disposable_engineering_probe'] and assignment['opponent_id']==training['league']['engineering_probe_opponent_id'] and assignment['disposable_engineering_conditional_probe']
            else:assert assignment['same_frozen_C_D_panel']
            actual.append({'series_id':value['series_id'],'learner_decisions':value['learner_decisions'],'actual_opponent':assignment})
    assert actual
    native_path=ROOT/'research/autonomy/activations/PB2-coverage-20261111/native-development-v1/metrics.json';native=read_json(native_path)
    assert native['complete'] and native['series_returned']==360
    old_native=s['forward_phases']['PB1']['native_compatibility_acceptance'];assert sha256(ROOT/old_native['path'])==old_native['sha256'] and read_json(ROOT/old_native['path'])['complete']
    privacy_path=ROOT/'research/autonomy/activations/PB1-public-replay-20261109/INFERENCE_PRIVACY_RESET_FORWARD_REUSE.json';privacy=read_json(privacy_path);assert privacy['complete']
    for v in privacy['current_unchanged_CPU_adapter_bindings']:assert sha256(ROOT/v['current']['path'])==v['current']['sha256']
    spent=sum(v.get('counted_execution_seconds',v['seconds']) for v in read_json(run/'attempts.json'))
    if (run/'controller-preparation-CPU.json').exists():spent+=read_json(run/'controller-preparation-CPU.json')['CPU_seconds']
    cost=time.monotonic()-began+2
    returned=None
    if (run/'CPU_RETURN_COMPLETED.json').exists():
        returned=read_json(run/'CPU_RETURN_COMPLETED.json');rr=ROOT/'runs'/returned['return_run_id']
        assert sha256(ROOT/returned['return_metrics']['path'])==returned['return_metrics']['sha256']
        receipt=read_json(ROOT/returned['return_metrics']['path'])
        assert receipt['complete'] and receipt['source_run_id']==run.name and receipt['no_GPU_model_optimizer_or_sampling_executed']
        assert returned['return_run_id'] in ph['data_job_ids'] and read_json(rr/'config.json')['operation']=='ppo_collect'
        assert read_json(run/'attempts.json')[-1]['status']=='wall_timeout' and m['original_controller_wall_timeout_preserved']
        support=sum(v['counted_execution_seconds'] for v in read_json(rr/'attempts.json'))
        assert support+cost<=1800 and read_json(rr/'attempts.json')[-1]['result']=='completed'
    else:assert spent+cost<=c['training_wall_seconds']
    target=run/'ACTUAL_NATIVE_PPO_ACCEPTANCE.json';assert not target.exists()
    report={'at':utcnow(),'complete':True,'scientific_decision_credit':0,'accepted_learning_roles':[role],
        'framework_v3_manifest_sha256':c['framework_v3_manifest']['sha256'],'actual_GPU_source_run_id':run.name,
        'actual_CPU_archive_proof':ref(proof_path),'actual_cold_proof':ref(cold_path),'actual_next_step_proof':ref(step_path),
        'actual_full_BPTT_proof':ref(bptt_path),'actual_full_input_parity':ref(parity_path),'actual_native_BO3_fixture':actual,
        'engineering_conditional_fixture_only':bool(training['league'].get('engineering_probe_opponent_id')),'scientific_distribution_not_conditioned':True,
        'frozen_policy_plus_deck_panel':panel_ref,'all_panel_members_claimed_sampled_in_this_small_fixture':False,
        'actual_full360_development':ref(native_path),'established_rule_native_evidence_reused':old_native,
        'source_bound_original_privacy_reset_reuse':ref(privacy_path),'original_full_CPU_origin':c['PB2_fork_input'],
        'changed_public_support_CPU_gradient_and_cold_verified':True,'inherited_GPU_BC_full_game_optimizer_and_cold_evidence_reused':True,
        'changed_input_full_CPU_GPU_parity_enforced_before_first_optimizer':True,'all_positive_states_latest_only_with_two_recovery_points':True,
        'actual_public_support_CPU_evidence':ref(ROOT/'research/autonomy/activations/PB2-coverage-20261111/SHARED_PUBLIC_SUPPORT.json'),
        'positive_full_inherited_actor_optimizer_evidence':proof['positive_optimizer_evidence'],'same_original_engineering_raw_total_seconds':spent+cost,
        'engineering_positive_states_not_adopted':True,'all_original_failures_attempts_and_fees_preserved':True,
        'separate_CPU_return_of_original_successful_GPU_result':returned,
        'original_case_timeout_not_reclassified':bool(returned)}
    from ptcg_lab.pb2_framework import validate_report
    validate_report(report,role);atomic_json(target,report);ph.setdefault('PPO_arm_difference_acceptance',{})[role]=ref(target)
    if all(r in ph['PPO_arm_difference_acceptance'] for r in ['C','D']):
        for row in ph['PPO_arm_difference_acceptance'].values():
            assert sha256(ROOT/row['path'])==row['sha256'];v=read_json(ROOT/row['path']);assert v['framework_v3_manifest_sha256']==report['framework_v3_manifest_sha256'] and v['frozen_policy_plus_deck_panel']==panel_ref
        combined=copy.deepcopy(report);combined.update(at=utcnow(),accepted_learning_roles=['C','D'],both_actual_independent_arm_cases=ph['PPO_arm_difference_acceptance'])
        both=ROOT/'research/autonomy/activations/PB2-coverage-20261111/BOTH_ARM_REAL_PPO_ACCEPTANCE.json';assert not both.exists();atomic_json(both,combined)
        ph.update(real_difference_acceptance=ref(both),PPO_acceptance_complete=True,scientific_training_admitted=True)
    fee=run/'ACCEPTANCE_BINDER_CPU.json';atomic_json(fee,{'at':utcnow(),'CPU_seconds':cost,'same_original_raw':run.name,'new_raw':0,'includes_actual_full_archive_audit':True})
    ph['support_CPU_receipts'].append(ref(fee));s['budget_used']['cpu_job_wall_hours']+=cost/3600;ph['CPU_seconds_charged']=(s['budget_used']['cpu_job_wall_hours']-ph['baseline_budget_used']['cpu_job_wall_hours'])*3600
    s.update(updated_at=utcnow(),last_completed_action=role+' real native/PPO/cold/ACK difference accepted; same original CPU origin retained');atomic_json(sp,s)
    lp=ROOT/'research/autonomy/latest-continuation.json';l=read_json(lp);l.update(at=utcnow(),PB2=ph,budget_snapshot=s['budget_used'],next_action='Original C/D scientific zero origins only after both actual independent arm cases.');atomic_json(lp,l)
    print({'accepted':ref(target),'role':role,'both_arms_science_admitted':ph['PPO_acceptance_complete'],'new_scientific_credit':0},flush=True)


if __name__=='__main__':main()
