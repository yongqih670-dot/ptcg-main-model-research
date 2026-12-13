"""Accept only actual same-role PB1 native PPO/cold/original-byte engineering evidence."""
from pathlib import Path
import argparse
import copy
import json
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.pb1_framework import REQUIRED,validate_report
from ptcg_lab.pb1_gpu_checks import validate_parity_metrics


def ref(path):return {'path':path.relative_to(ROOT).as_posix(),'sha256':sha256(path)}


def main():
    began=time.monotonic()
    parser=argparse.ArgumentParser();parser.add_argument('--run',required=True);args=parser.parse_args()
    state_path=ROOT/'research/autonomy/state.json';state=read_json(state_path)
    if state.get('active_run_id') or state.get('active_job'):raise ValueError('Idle sole controller only')
    phase=state['forward_phases']['PB1'];run=ROOT/'runs'/args.run
    if run.resolve().parent!=ROOT/'runs' or run.name not in phase['engineering_run_ids']:
        raise ValueError('Only an actually registered original PB1 engineering raw may be accepted')
    config=read_json(run/'config.json');metrics=read_json(run/'metrics.json');role=config['PB1_learning_role']
    if (role not in ('C','D') or config['forward_phase']!='PB1' or not config['engineering_only']
            or not metrics['complete'] or metrics['scientific_decision_credit']!=0
            or config['PB1_fork_input']!=phase['arms'][role]['initial_CPU_origin']
            or config['framework_v3_manifest']!=phase['current_runtime_candidate']):
        raise ValueError('The actual current-runtime original same-role disposable positive cut is required')
    proof_path=run/'postflight'/run.name/'metrics.json';proof=read_json(proof_path)
    cold_path=run/'remote-results/framework-v2-cold-recovery.json';cold=read_json(cold_path)
    next_path=run/'remote-results/PB1-cold-next-step-comparison.json';step=read_json(next_path)
    bptt_path=run/'remote-results/PB1-real-full-BPTT.json';bptt=read_json(bptt_path)
    parity_path=run/'remote-results/PB1-real-input-parity.json';parity=read_json(parity_path)
    validate_parity_metrics(parity)
    if (not proof['complete'] or proof['learning_role']!=role or proof['source_run_id']!=run.name
            or not proof['all_full_original_hashes_verified'] or not proof['two_recovery_points_retained']
            or not proof['within_800_seconds'] or not proof['positive_optimizer_evidence']['complete']
            or not proof['frozen_start']['two_zero_update_points_verified']
            or proof['actual_unique']!=0 or proof['new_PPO_updates']!=0 or proof['latest_pending_decisions']<=0):
        raise ValueError('Actual full native input, positive partial state and original full-hash archive proof required')
    if (not cold['complete'] or not cold['fresh_process'] or len(cold['two_points'])!=2
            or not all(p['full_CPU_and_GPU_values_RNG_exact'] for p in cold['two_points'])
            or not step['complete'] or not step['model_optimizer_all_RNG_before_step_exact']
            or not step['sequence_permutation_cursor_coverage_preserved']
            or step['cold_next_step_max_abs']>5e-6 or step['uninterrupted_repeatability_max_abs']>5e-6
            or not bptt['complete'] or not bptt['loss_on_second_decision_reaches_first_hidden']
            or not bptt['first_hidden_gradient_norm']>0 or bptt['hidden_detached_or_TBPTT']):
        raise ValueError('Actual two-cold, unchanged5e-6 next-step and complete-game BPTT gates required')
    terminal=read_json(run/'remote-terminal.json');props=terminal['service_properties']
    start=read_json(run/'server-start-observation.json')['gpu-start-probe.json']
    if (props['Result']!='success' or props['ExecMainStatus']!='0' or props['ControlGroup']
            or terminal['identity']!=metrics['final_service_identity'] or props['MemoryMax']!=str(48*2**30)
            or int(start['selected_row'][0]) not in (4,5,6,7)
            or start['capacity_evidence']['GPU_free_MiB']<6144
            or metrics['own_service_gpu_memory_peak_mib']>10240):
        raise ValueError('Exact original service/authorized shared GPU/resource protection differs')
    training=read_json(ROOT/config['training_config_template'])
    panel_ref=phase['frozen_PPO_opponents'];panel=read_json(ROOT/panel_ref['path'])
    if (sha256(ROOT/panel_ref['path'])!=panel_ref['sha256'] or config['PB1_opponent_panel']!=panel_ref
            or training['league']['fixed_opponents']!=panel['opponents']):
        raise ValueError('Actual C/D frozen concrete policy/deck panel changed')
    from ptcg_lab.pb1_league import FIXED_WEIGHTS
    if training['league']['weights']!=FIXED_WEIGHTS:raise ValueError('Opponent mixture buckets changed')
    policies={p['id']:p for p in panel['opponents']}
    if len(policies)<4 or len({p['archetype'] for p in policies.values()})<4:
        raise ValueError('A diverse concrete policy/deck panel is required')
    from ptcg_lab.archive_compressed import verify_archive
    catalog=read_json(proof_path.parent/'verified-archive-catalog.json')
    actual_series=[]
    for row in catalog['objects']:
        ack=row['ack']
        if ack['object'].startswith('series/') and ack['object'].endswith('.json'):
            value=json.loads(verify_archive(ROOT/row['archive_root'],ack,collect=True))
            assignment=value['assignment'];policy=policies[assignment['opponent_id']]
            if (value['statuses']!=['DONE','DONE'] or assignment['exact_deck_sha256']!=policy['exact_deck_sha256']
                    or assignment['frozen_weight']!=policy['weight'] or not assignment['same_frozen_C_D_panel']):
                raise ValueError('Actual native BO3 opponent assignment differs from the frozen mixture')
            actual_series.append({'series_id':value['series_id'],'learner_decisions':value['learner_decisions'],
                                  'actual_opponent':assignment})
    if not actual_series:raise ValueError('A template cannot replace actual complete native BO3 input')
    privacy_path=ROOT/'research/autonomy/activations/PB1-public-replay-20261109/INFERENCE_PRIVACY_RESET_FORWARD_REUSE.json'
    privacy=read_json(privacy_path)
    if not privacy['complete'] or privacy['fresh_PB1_native_adapter_comparison_claimed']:
        raise ValueError('Explicit actual source-bound privacy/reset reuse required')
    for row in privacy['current_unchanged_CPU_adapter_bindings']:
        if sha256(ROOT/row['current']['path'])!=row['current']['sha256']:
            raise ValueError('The reused CPU privacy/reset source changed')
    native=phase['native_compatibility_acceptance'];native_metrics=read_json(ROOT/native['path'])
    if sha256(ROOT/native['path'])!=native['sha256'] or not native_metrics['complete']:
        raise ValueError('Actual concrete deck compatibility acceptance required')
    after=[r for r in phase['evaluation_run_ids'] if read_json(ROOT/'runs'/r/'config.json').get('PB1_evaluation_case')=='auxiliary_after']
    if len(after)!=1 or not read_json(ROOT/'runs'/after[0]/'metrics.json')['complete']:
        raise ValueError('The fixed actual auxiliary endpoint native panel must complete')
    # Bound the necessary CPU final audit and this binder to the SAME original
    #1800-second engineering case; no counter reset or extra attempt.
    spent=sum(a.get('counted_execution_seconds',a['seconds']) for a in read_json(run/'attempts.json'))
    prep=run/'controller-preparation-CPU.json'
    if prep.exists():spent+=read_json(prep)['CPU_seconds']
    for support in run.glob('CPU-terminal-support-*/attempt.json'):spent+=read_json(support)['CPU_seconds']
    for support in run.glob('CPU-original-terminal-fetch-*/CPU_ACCOUNTING.json'):spent+=read_json(support)['CPU_seconds']
    probes=list(run.glob('LIVE_OWNED_READONLY_*.json'))
    probe_seconds=sum(read_json(p)['CPU_seconds'] for p in probes)
    cost=time.monotonic()-began+2+probe_seconds
    if spent+cost>1800:raise ValueError('The original engineering raw total bound was exhausted')
    target=run/'ACTUAL_NATIVE_PPO_ACCEPTANCE.json'
    if target.exists():raise FileExistsError('Immutable actual engineering acceptance')
    report={'at':utcnow(),'complete':True,'scientific_decision_credit':0,
        'framework_v3_manifest_sha256':config['framework_v3_manifest']['sha256'],'accepted_learning_roles':[role],
        'actual_GPU_source_run_id':run.name,'actual_CPU_archive_proof':ref(proof_path),
        'actual_cold_proof':ref(cold_path),'actual_next_step_proof':ref(next_path),
        'actual_full_BPTT_proof':ref(bptt_path),'actual_full_input_parity':ref(parity_path),
        'actual_native_BO3_fixture':actual_series,'frozen_policy_plus_deck_panel':panel_ref,
        'all_panel_members_claimed_sampled_in_this_small_fixture':False,
        'actual_other_panel_native_compatibility':native,'actual_auxiliary_after_native_run':after[0],
        'source_bound_original_privacy_reset_reuse':ref(privacy_path),'fresh_PB1_adapter_probe_claimed':False,
        'original_full_CPU_origin':config['PB1_fork_input'],'original_parent_source_acceptance':phase['original_full_parent_CPU_acceptance'],
        'full_actor_only_source_data_acceptance':phase['CPU_full_input_acceptance'],
        'reserved_unopened_test':phase['offline_test_reservation'],'frozen_teacher_date_split':phase['supervision_split'],
        'positive_full_inherited_actor_optimizer_evidence':proof['positive_optimizer_evidence'],
        'same_original_engineering_raw_total_seconds':spent+cost,'engineering_positive_states_not_adopted':True,
        'all_original_failures_attempts_and_fees_preserved':True}
    for name in REQUIRED:report[name]=True
    validate_report(report,role);atomic_json(target,report)
    phase.setdefault('PPO_arm_difference_acceptance',{})[role]=ref(target)
    phase['supervised_training_admitted']=True
    if role=='C':
        old_ref=phase['supervised_difference_acceptance'];old=read_json(ROOT/old_ref['path'])
        if sha256(ROOT/old_ref['path'])!=old_ref['sha256']:
            raise ValueError('The original forward supervised reuse report changed')
        renewed=copy.deepcopy(old);renewed.update(at=utcnow(),actual_current_runtime_C_GPU_transport_acceptance=ref(target),
            prior_forward_supervised_reuse=old_ref,main_BC_current_transport_GPU_gate_complete=True)
        path=run/'SUPERVISED_AFTER_CURRENT_TRANSPORT_C_ACCEPTED.json';atomic_json(path,renewed)
        phase['supervised_difference_acceptance']=ref(path)
    arms=phase['PPO_arm_difference_acceptance']
    if all(r in arms for r in ('C','D')):
        if any(sha256(ROOT/arms[r]['path'])!=arms[r]['sha256'] for r in ('C','D')):
            raise ValueError('An actual accepted independent arm report changed')
        both=[read_json(ROOT/arms[r]['path']) for r in ('C','D')]
        if any(p['framework_v3_manifest_sha256']!=report['framework_v3_manifest_sha256'] or p['frozen_policy_plus_deck_panel']!=panel_ref for p in both):
            raise ValueError('Both arms must pass on the identical runtime/opponent panel')
        combined=copy.deepcopy(report);combined.update(at=utcnow(),accepted_learning_roles=['C','D'],
            both_actual_independent_arm_cases=arms,engineering_positive_states_not_adopted=True)
        path=ROOT/'research/autonomy/activations/PB1-public-replay-20261109/BOTH_ARM_REAL_PPO_ACCEPTANCE.json'
        if path.exists():raise FileExistsError('Immutable both-arm acceptance')
        atomic_json(path,combined);phase['real_difference_acceptance']=ref(path)
        phase['PPO_acceptance_complete']=True;phase['scientific_training_admitted']=True
    fee=run/'ACCEPTANCE_BINDER_CPU.json';atomic_json(fee,{'at':utcnow(),'CPU_seconds':cost,'same_original_raw':run.name,'new_raw':0,
        'includes_original_pending_readonly_probe_CPU_seconds':probe_seconds,'readonly_probe_receipts':[ref(p) for p in probes]})
    phase['support_CPU_receipts'].append(ref(fee));phase['CPU_seconds_charged']+=cost
    state['budget_used']['cpu_job_wall_hours']+=cost/3600
    state.update(updated_at=utcnow(),last_completed_action=role+' actual native PPO/cold/ACK engineering accepted; science gates remain explicitly scoped')
    atomic_json(state_path,state)
    lp=ROOT/'research/autonomy/latest-continuation.json';latest=read_json(lp)
    latest.update(at=utcnow(),PB1=phase,budget_snapshot=state['budget_used'],active_run_id=None,active_job_identity=None,
        active_cost_not_finalized=False,next_action='Freeze measured main BC and equal PPO protocol, then main before panel and original main BC; D engineering and C/D science remain held' if role=='C' else 'Both real arm cases accepted; run only frozen original C/D independent scientific origins')
    atomic_json(lp,latest)
    print({'actual_acceptance':ref(target),'role':role,'both_arm_PPO_admitted':phase['PPO_acceptance_complete'],
           'same_raw_total_seconds':spent+cost,'new_scientific_credit':0})


if __name__=='__main__':main()
