"""Read-only budget/capacity calculation. This module cannot launch a job."""
import argparse
import json
import math
from pathlib import Path

GIB = 2**30


def finite(value, label):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
        raise ValueError('Invalid ' + label)
    return value


def forecast(plan, used, capacity, segments=(), pending_CPU_seconds=0):
    """Recompute from terminal measurements; never reset failed-job charges."""
    parent = plan['parent']['actual_unique']
    target = plan['absolute_target']
    latest = parent
    rates = []
    seen = set()
    for row in segments:
        rid = row['run_id']
        if rid in seen:
            raise ValueError('Duplicate segment receipt')
        seen.add(rid)
        if row.get('terminal_verified') is not True or row.get('complete_archive_ACK') is not True or row.get('two_recovery_points_verified') is not True:
            raise ValueError('Unverified terminal/recovery receipt')
        end = finite(row['actual_unique'], 'actual unique')
        seconds = finite(row['counted_execution_seconds'], 'net execution')
        wall = finite(row['wall_seconds'], 'wall seconds')
        waiting = finite(row['verified_shared_wait_seconds'], 'verified waiting')
        if waiting and row.get('waiting_identity_verified') is not True:
            raise ValueError('Shared waiting lacks identity-bound evidence')
        if (abs(wall - waiting - seconds) > 1 or wall > plan['fixed_safety_window_seconds']
                or seconds > plan['segment_net_seconds_max'] or seconds <= 0 or end <= latest):
            raise ValueError('Invalid segment timing or non-increasing coverage')
        rates.append((end - latest) / seconds)
        latest = end
    if latest > target:
        remaining = 0  # Complete-update overshoot remains in the original receipt.
    else:
        remaining = target - latest
    # Latest and cumulative observations both matter; do not budget from only
    # collection/optimizer speed while omitting recovery, ACK or archival work.
    if segments:
        cumulative = (latest - parent) / sum(r['counted_execution_seconds'] for r in segments)
        rate = min(rates[-1], cumulative)
        source = 'latest_and_cumulative_terminal_segments'
    else:
        rate = plan['reference_throughput']['effective_unique_per_net_job_second']
        source = 'TR15_historical_forecast_only'
    finite(rate, 'throughput')
    if rate <= 0:
        raise ValueError('No positive throughput evidence')
    b = plan['unchanged_project_compute_budget']
    gpu = b['GPU_max_hours'] - b['GPU_final_reserve_hours'] - finite(used['gpu_job_wall_hours'], 'GPU debit')
    cpu = b['CPU_max_hours'] - b['CPU_final_reserve_hours'] - finite(used['cpu_job_wall_hours'], 'CPU debit') - finite(pending_CPU_seconds, 'unposted CPU debit') / 3600
    raw = plan['research_raw']['project_max_prepared'] - plan['research_raw']['final_reserve'] - finite(used['executed_research_experiments'], 'raw debit')
    if any(used[k] < plan['baseline_budget_used'][k] for k in ('gpu_job_wall_hours', 'cpu_job_wall_hours', 'executed_research_experiments')):
        raise ValueError('Historical charges regressed')
    prediction = remaining / rate / 3600
    slots = plan['planned_train_segments'] - len(segments)
    needed_slots = math.ceil(prediction * plan['forecast_execution_safety_factor'] * 3600 / plan['segment_net_seconds_max']) if remaining else 0
    required_raw = needed_slots + plan['research_raw']['endpoint_evaluation_raw_reserved']
    growth = plan['capacity']['next_segment_forecast_GiB']
    local = capacity['local_project_GiB']
    server = sum(capacity['server']['project_logical_bytes'].values()) / GIB
    local_ok = local + growth['local'] <= plan['capacity']['local']['hard_GiB'] and capacity['local_physical_free_GiB'] - growth['local'] >= 20
    server_ok = server + growth['server'] <= plan['capacity']['server']['hard_GiB'] and capacity['server']['physical_free_bytes'] / GIB - growth['server'] >= 20
    budget_ok = prediction * plan['forecast_execution_safety_factor'] + plan['GPU_engineering_planning_reserve_hours'] <= gpu and cpu >= plan['CPU_evaluation_analysis_planning_reserve_hours']
    return {
        'training_authorized': False,
        'launch_supported_by_this_tool': False,
        'latest_actual_unique': latest, 'remaining_effective_unique': remaining,
        'throughput_source': source, 'effective_unique_per_net_job_second': rate,
        'project_ordinary_remaining_GPU_hours': gpu, 'project_ordinary_remaining_CPU_hours': cpu,
        'predicted_remaining_train_GPU_hours': prediction,
        'predicted_with_margin_GPU_hours': prediction * plan['forecast_execution_safety_factor'] + plan['GPU_engineering_planning_reserve_hours'],
        'ordinary_raw_remaining_under_prepared_policy': raw,
        'predicted_training_raw_needed': needed_slots,
        'available_planned_training_raw': slots,
        'compute_forecast_fits': budget_ok,
        'raw_forecast_fits': required_raw <= raw and needed_slots <= slots,
        'next_segment_capacity_forecast_fits': local_ok and server_ok,
        'local_warning_reached': local >= plan['capacity']['local']['warning_GiB'],
        'server_warning_reached': server >= plan['capacity']['server']['warning_GiB'],
        'requires_fresh_capacity_identity_lease_and_latest_restore_before_actual_launch': True,
        'global_policy_and_server_storage_profile_activation_pending': True,
        'stopping_rule': 'If observed throughput/raw/compute/capacity no longer fits, save a complete state and block the next segment; never reset costs or move the fixed endpoint.',
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--segments', type=Path, help='JSON list of verified terminal segment receipts')
    args = p.parse_args()
    here = Path(__file__).resolve().parent
    root = here.parents[3]
    load = lambda path: json.loads(path.read_text(encoding='utf-8'))
    plan = load(here / 'STAGE_PLAN.json')
    state = load(root / 'research/autonomy/state.json')
    accounting = load(here / 'PREPARATION_CPU_ACCOUNTING.json')
    print(json.dumps(forecast(plan, state['budget_used'], load(here / 'CAPACITY_INVENTORY.json'),
                              load(args.segments) if args.segments else [],
                              accounting['CPU_seconds_conservative_pending_posting']), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
