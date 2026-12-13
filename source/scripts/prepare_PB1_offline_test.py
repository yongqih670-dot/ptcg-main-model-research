"""Prepare the two original test cases after all actual fixed model endpoints."""
from pathlib import Path
import argparse, copy, sys, time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ptcg_lab.io import read_json, atomic_json, sha256, utcnow
from scripts.prepare_PB1_main_stage import register
from scripts.prepare_PB1_auxiliary_stage import ref


def checked(reference):
    path = ROOT/reference['path']
    if sha256(path) != reference['sha256']:
        raise ValueError('Frozen original evidence changed')
    return read_json(path)


def main():
    began = time.monotonic()
    parser = argparse.ArgumentParser()
    parser.add_argument('--case', choices=['offline_test_acquire_audit', 'offline_test_teacher'], required=True)
    args = parser.parse_args()
    sp = ROOT/'research/autonomy/state.json'
    state = read_json(sp)
    ph = state['forward_phases']['PB1']
    if state.get('active_job') or state.get('active_run_id'):
        raise ValueError('Idle original controller only')
    integration_ref = ph.get('offline_test_CPU_driver_integration')
    if not integration_ref:
        raise ValueError('Offline CPU dispatcher/metrics/assets/raw-accounting integration is still pending; no test config or opening boundary may be registered yet')
    integration = checked(integration_ref)
    if not integration['complete'] or integration['driver_sha256'] != sha256(ROOT/'scripts/run_experiment.py'):
        raise ValueError('Actual tested offline CPU driver integration changed')
    remaining = min(ph['CPU_hours_max']-state['budget_used']['cpu_job_wall_hours']+ph['baseline_budget_used']['cpu_job_wall_hours'],
        read_json(ROOT/'research/autonomy/policy.json')['budget']['cpu_job_wall_hours_max']-12-state['budget_used']['cpu_job_wall_hours'])
    if remaining*3600 < 420 or len(ph['evaluation_run_ids']) >= ph['raw_limits']['evaluation']:
        raise ValueError('Original protected CPU/evaluation remainder must cover preparation')
    protocol = checked(ph['main_science_protocol'])
    if args.case not in protocol['evaluation_cases']:
        raise ValueError('The original pre-model-outcome test cases only')
    sealed = checked(ph['four_fixed_models_sealed'])
    for role in ['BC', 'C', 'D']:
        if not ph['arms'].get(role, {}).get('training_finished'):
            raise ValueError('All actual fixed endpoints must seal before any test opening')
        if not checked(ph['arms'][role]['latest_state_seal'])['complete']:
            raise ValueError('Unfinished or selected intermediate models cannot enter the test')
    if set(sealed['models']) != {'parent', 'BC', 'C', 'D'}:
        raise ValueError('Exactly the frozen four actual models are required')
    from scripts.pb1_evaluate import verify_policy
    for spec in sealed['models'].values():
        verify_policy(spec)
    config = read_json(ROOT/'configs/pb1-auxiliary-before-evaluation-001.json')
    config.update(PB1_science_protocol=ph['main_science_protocol'], PB1_evaluation_case=args.case,
        PB1_four_fixed_models=ph['four_fixed_models_sealed'], PB1_frozen_test_models=sealed['models'],
        PB1_reserved_test_IDs=ph['offline_test_reservation'], workers=1, series_count=0, matchups=[],
        primary_change='Original fixed500-source CPU test after all four actual models seal; every invalid/missing/overlapping source retained, no replacement or further training')
    config.pop('PB1_frozen_analysis_protocol', None)
    if args.case == 'offline_test_teacher':
        sources = [ROOT/'runs'/r for r in ph['evaluation_run_ids']
            if read_json(ROOT/'runs'/r/'config.json').get('PB1_evaluation_case') == 'offline_test_acquire_audit']
        if len(sources) != 1:
            raise ValueError('One original full-cohort acquisition case is required')
        metrics = read_json(sources[0]/'metrics.json')
        if not metrics['complete'] or metrics['model_or_optimizer_steps'] or metrics['four_fixed_models'] != ph['four_fixed_models_sealed']:
            raise ValueError('A complete original fixed-cohort audit and unchanged models are required')
        checked(metrics['test_index'])
        config['PB1_offline_test_index'] = metrics['test_index']
    else:
        from ptcg_lab.pb1_data_contract import test_reservation
        if test_reservation(ROOT, ph['offline_test_reservation'])['complete_BO3_IDs_reserved'] != 500:
            raise ValueError('No new source selection or test sample expansion')
        if ph.get('offline_test_semantic_inspection_started'):
            raise ValueError('Original test acquisition boundary is already armed; reuse the registered original config')
    cp = ROOT/f'configs/pb1-{args.case.replace("_", "-")}-001.json'
    register(cp, config)
    from ptcg_lab.pb1_scope import validate_stage
    validate_stage(ROOT, config, read_json(ROOT/'research/autonomy/policy.json'), state, True, False)
    folder = ROOT/'research/autonomy/activations/PB1-public-replay-20261109'/args.case
    folder.mkdir(exist_ok=False)
    if args.case == 'offline_test_acquire_audit':
        boundary = folder/'TEST_OPENING_BOUNDARY_ARMED.json'
        atomic_json(boundary, {'at': utcnow(), 'four_actual_fixed_models': ph['four_fixed_models_sealed'],
            'source_IDs_frozen': ph['offline_test_reservation'], 'no_test_actions_opened_by_preparation': True,
            'conservative_no_more_GPU_or_training_inhibitor_armed_before_download': True,
            'actual_first_source_opening_receipt_will_be_recorded_by_worker': True})
        ph['offline_test_semantic_inspection_started'] = True
        ph['offline_test_opening_boundary'] = ref(boundary)
    fee = folder/'CPU_ACCOUNTING.json'
    cost = time.monotonic()-began+2
    atomic_json(fee, {'at': utcnow(), 'CPU_seconds': cost, 'new_raw': 0,
        'model_or_optimizer_steps': 0, 'test_replay_actions_opened': False})
    state['budget_used']['cpu_job_wall_hours'] += cost/3600
    ph['CPU_seconds_charged'] = (state['budget_used']['cpu_job_wall_hours']-ph['baseline_budget_used']['cpu_job_wall_hours'])*3600
    ph['support_CPU_receipts'].append(ref(fee))
    ph['last_prepared_config'] = ref(cp)
    state.update(updated_at=utcnow(), last_completed_action='Prepared only the original sealed-model '+args.case)
    atomic_json(sp, state)
    print({'config': ref(cp), 'case': args.case, 'test_source_IDs': 500, 'model_updates': 0})


if __name__ == '__main__':
    main()
