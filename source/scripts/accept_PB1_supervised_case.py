"""Bind real joint GPU/cold/archive evidence to the unchanged BC procedure."""
from pathlib import Path
import argparse
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.pb1_framework import SUPERVISED_REQUIRED,validate_report
from ptcg_lab.pb1_gpu_checks import validate_parity_metrics
from ptcg_lab.pb1_data_contract import deck_digest,test_reservation


def ref(path):return {'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path)}


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--run',required=True);args=parser.parse_args()
    state_path=ROOT/'research/autonomy/state.json'
    state=read_json(state_path)
    if state.get('active_job') or state.get('active_run_id'):raise ValueError('Idle sole controller only')
    phase=state['forward_phases']['PB1']
    run=ROOT/'runs'/args.run
    config=read_json(run/'config.json')
    metrics=read_json(run/'metrics.json')
    terminal_completion=None
    completions=sorted(run.glob('CPU-terminal-completion-*/ACTUAL_ENGINEERING_COMPLETED.json'))
    if not metrics.get('complete') and completions:
        terminal_completion=completions[-1]
        completed=read_json(terminal_completion)
        elapsed=read_json(terminal_completion.parent/'attempt.json')
        attempts=read_json(run/'attempts.json')
        if (not config['engineering_only'] or not completed['complete'] or not elapsed['complete']
                or elapsed['combined_original_raw_seconds']>1800 or len(attempts)!=1 or attempts[0]['exit_code']!=15
                or not (run/'CONTROLLED_CPU_TERMINAL_HANDOFF.json').exists()
                or not completed['all_queued_original_bytes_ACK_verified']
                or not completed['endpoint_exact_full_reliable_model_verified']):
            raise ValueError('Only actual successful GPU work and bounded same-original-raw CPU completion may be composed')
        original_terminal=read_json(ROOT/completed['actual_terminal']['path'])
        if sha256(ROOT/completed['actual_terminal']['path'])!=completed['actual_terminal']['sha256']:
            raise ValueError('Exact terminal proof changed')
        metrics={**read_json(run/'remote-results/trial-metrics.json'),
                 'final_service_identity':original_terminal['identity']}
    proof_path=run/'postflight'/run.name/'metrics.json'
    proof=read_json(proof_path)
    if (config.get('forward_phase')!='PB1' or not config['engineering_only'] or not metrics['complete']
            or not proof['complete'] or proof['source_run_id']!=run.name or proof['learning_role']!='BC'):
        raise ValueError('Actual terminal joint engineering and CPU archive proof required')
    cold=read_json(run/'remote-results/framework-v2-cold-recovery.json')
    step=read_json(run/'remote-results/PB1-BC-cold-next-step-comparison.json')
    bptt=read_json(run/'remote-results/PB1-real-full-BPTT.json')
    if (not cold['complete'] or not cold['fresh_process'] or len(cold['two_points'])!=2
            or not all(p['full_CPU_and_GPU_values_RNG_exact'] for p in cold['two_points'])
            or not step['complete'] or not step['before_model_Adam_all_RNG_and_input_cursor_exact']
            or step['cold_next_step_max_abs']>5e-6 or step['warm_repeatability_max_abs']>5e-6):
        raise ValueError('Actual strict two-point/cold-next-step acceptance incomplete')
    if (not bptt['complete'] or not bptt['loss_on_second_decision_reaches_first_hidden']
            or not bptt['first_hidden_gradient_norm']>0 or bptt['hidden_detached_or_TBPTT']):
        raise ValueError('Actual complete-game inherited recurrent BPTT proof missing')
    if (not proof['frozen_start']['two_zero_update_points_verified'] or not proof['all_full_original_hashes_verified']
            or not proof['two_recovery_points_retained'] or not proof['within_800_seconds']
            or proof['actual_unique'] or proof['new_PPO_updates'] or proof['latest_pending_decisions']):
        raise ValueError('A disposable acceptance cannot earn scientific credit or lose recovery')
    positive=proof['positive_optimizer_evidence']
    if not positive['complete'] or not positive['value_only_heads_byte_equal_during_BC']:
        raise ValueError('Original full B actor-only positive optimizer evidence missing')
    terminal=original_terminal if terminal_completion else read_json(run/'remote-terminal.json')
    start=read_json(run/'server-start-observation.json')
    if (terminal['identity']!=metrics['final_service_identity'] or terminal['service_properties']['MemoryMax']!=str(48*2**30)
            or terminal['service_properties'].get('ControlGroup')
            or start['gpu-start-probe.json']['selected_row'][0] not in ('4','5','6','7')
            or not start['gpu-start-probe.json']['no_existing_compute_users']):
        raise ValueError('Actual exact service identity, idle authorized start or original memory bound differs')
    dataset=read_json(ROOT/config['PB1_supervised_dataset_local']['path'])
    from ptcg_lab import pb1_bc_cursor as cursor
    training=read_json(ROOT/config['training_config_template'])
    before=cursor.begin(dataset['train_groups'],training['seed'],training['bc']['target_nonforced_per_batch'])
    batch=cursor.next_batch(before,dataset['train_groups'],training['BC_stop_after_training_BO3'])
    games=[dataset['train_groups'][p['group_index']]['games'][p['game_index']] for p in batch['games']]
    decks=sorted({deck_digest(g['metadata']['own_deck']) for g in games})
    expected=sorted(config['PB1_combined_supervised_procedure_acceptance']['actual_first_positive_fixture_deck_hashes'])
    logs=proof['supervised_state']['logs']
    if (decks!=expected or len(logs)!=1 or proof['supervised_state']['positive_optimizer_steps']!=1
            or logs[0]['full_game_input_SHA256']!=[g['arrays']['sha256'] for g in games]
            or logs[0]['nonforced_decisions']!=batch['nonforced']):
        raise ValueError('Both frozen deck cohorts must participate in the actual positive step')
    validate_parity_metrics(logs[0]['input_parity'])
    test_reservation(ROOT,phase['offline_test_reservation'])
    if phase.get('offline_test_semantic_inspection_started'):raise ValueError('The reserved test must remain unopened')
    parent=read_json(ROOT/phase['original_full_parent_CPU_acceptance']['path'])
    data=read_json(ROOT/phase['CPU_full_input_acceptance']['path'])
    if not parent['complete'] or not parent['original_full_parent_exact'] or not data['complete']:
        raise ValueError('Full original model/data/sequence source acceptance missing')
    if config['framework_v3_manifest']!=phase['current_runtime_candidate']:
        raise ValueError('Actual accepted runtime differs from current candidate')
    report={'at':utcnow(),'complete':True,'scientific_decision_credit':0,
        'framework_v3_manifest_sha256':config['framework_v3_manifest']['sha256'],
        'accepted_learning_roles':['BC','OPPONENT_BC'],
        'actual_GPU_source_run_id':run.name,'actual_CPU_archive_proof':ref(proof_path),
        'actual_cold_proof':ref(run/'remote-results/framework-v2-cold-recovery.json'),
        'actual_next_step_proof':ref(run/'remote-results/PB1-BC-cold-next-step-comparison.json'),
        'actual_full_BPTT_proof':ref(run/'remote-results/PB1-real-full-BPTT.json'),
        'full_original_CPU_origins':phase['original_full_parent_CPU_acceptance'],
        'full_source_data_CPU_acceptance':phase['CPU_full_input_acceptance'],
        'frozen_source_supervision':phase['supervision_split'],'reserved_unopened_test':phase['offline_test_reservation'],
        'actual_positive_batch':{'full_actor_games':len(games),'nonforced_decisions':batch['nonforced'],'exact_deck_hashes':decks},
        'positive_original_actor_optimizer_proof':positive,
        'separate_OPPONENT_BC_positive_step_or_initial_seed_GPU_probe_claimed':False,
        'same_model_loss_optimizer_loader_and_recovery_code_for_both_supervised_roles':True,
        'every_scientific_role_must_restore_original_own_CPU_origin_and_all_RNG':True,
        'every_new_scientific_complete_game_batch_requires_unchanged1e4_input_gate':True,
        'maximum_reliable_gap_seconds':proof['maximum_reliable_commit_gap_seconds'],
        'actual_cold_next_step_max_abs':step['cold_next_step_max_abs'],
        'actual_warm_repeatability_max_abs':step['warm_repeatability_max_abs'],
        'all_original_failures_and_fees_retained':True,'engineering_positive_states_not_adopted':True}
    if terminal_completion:
        report.update(same_original_raw_CPU_terminal_completion=ref(terminal_completion),
            original_wrapper_exit15_and_CPU_preparation_failure_retained=True,
            accepted_evidence_is_actual_GPU_success_and_complete_CPU_closure=True)
    # Each field is supported by the fail-closed actual proofs checked above;
    # no template field substitutes for an unexecuted numerical/native test.
    for name in SUPERVISED_REQUIRED:report[name]=True
    validate_report(report,'BC');validate_report(report,'OPPONENT_BC')
    target=ROOT/'research/autonomy/activations/PB1-public-replay-20261109/SUPERVISED_REAL_ACCEPTANCE.json'
    if target.exists():raise FileExistsError('Immutable accepted report')
    atomic_json(target,report)
    phase['supervised_difference_acceptance']=ref(target)
    phase['supervised_actual_GPU_and_archive_acceptance_complete']=True
    state.update(updated_at=utcnow(),last_completed_action='Actual joint full B BC input/optimizer/BPTT/two-cold/next-step/ACK acceptance sealed; science protocol still required')
    atomic_json(state_path,state)
    latest_path=ROOT/'research/autonomy/latest-continuation.json'
    latest=read_json(latest_path)
    latest.update(at=utcnow(),PB1=phase,next_action='Freeze auxiliary-only102BC/before-after60BO3 stage; main equal PPO target awaits actual C engineering throughput')
    atomic_json(latest_path,latest)
    print({'accepted':ref(target),'actual_batch_nonforced':batch['nonforced'],'scientific_credit':0})


if __name__=='__main__':main()
