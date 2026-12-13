"""Build a separate preparation package; never activate the primary controller."""
from copy import deepcopy
from pathlib import Path
import hashlib
import json
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT))
from ptcg_lab.io import atomic_json, read_json, sha256, utcnow


def ref(path):
    return {'path': path.relative_to(ROOT).as_posix(), 'sha256': sha256(path)}


def main():
    stamp = utcnow()
    state_path = ROOT / 'research/autonomy/state.json'
    policy_path = ROOT / 'research/autonomy/policy.json'
    state = read_json(state_path)
    policy = read_json(policy_path)
    assert state['active_run_id'] is None and state['active_job'] is None
    assert state['current_phase'] == 'TR15_complete_training_stopped'
    phase = state['forward_phases']['TR15']
    assert phase['status'] == 'complete' and phase['no_further_training'] is True
    assert phase['actual_unique'] == 407152 and phase['latest_pending_decisions'] == 0
    capacity = read_json(HERE / 'CAPACITY_INVENTORY.json')
    assert capacity['state_sha256'] == sha256(state_path)
    for name, source in [('policy.json', policy_path), ('state.json', state_path),
                         ('CURRENT_GOAL.md', ROOT / 'research/autonomy/CURRENT_GOAL.md'),
                         ('storage_profile.py', ROOT / 'ptcg_lab/storage_profile.py')]:
        dest = HERE / 'before' / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists():
            assert dest.read_bytes() == source.read_bytes()
        else:
            dest.write_bytes(source.read_bytes())
    authority = {
        'at': stamp, 'scope': 'TR16_preparation_only',
        'source': 'Direct user messages in this side conversation; preparation mutations only, primary scientific controller remains unchanged.',
        'user_stage_text': '我同意安排成一个固定终点的 60 万训练阶段、分成约 6 个受控计算段。先落实容量方案和 raw 额度，再依据每段实际吞吐核对预算。先不开展训练。',
        'user_capacity_text': '本地工作集和服务器上限也不用定死，如果还有空间，可以提高上限',
        'training_authorized': False, 'evaluation_launch_authorized': False,
        'numerical_implementation_not_verbatim_user_numbers': {'project_research_raw_max': 70, 'local_hard_GiB': 240, 'local_warning_GiB': 200, 'server_hard_GiB': 192, 'server_warning_GiB': 160},
        'original_compute_totals_final_reserves_and_old_closed_stages_preserved': True,
        'no_Goal_chat_subagent_heartbeat_publishing_or_full_data_upload': True,
        'primary_controller_must_reconcile_before_any_activation': True,
    }
    atomic_json(HERE / 'PREPARATION_AUTHORITY.json', authority)
    source_run = ROOT / 'runs' / phase['latest_full_state_source']
    metrics = read_json(source_run / 'metrics.json')
    attempts = read_json(source_run / 'attempts.json')
    seconds = sum(r['counted_execution_seconds'] for r in attempts)
    covered = metrics['new_actual_unique_PPO_decisions']
    old_state = read_json(ROOT / 'research/autonomy/activations/TR15-selfplay-100000-20261101/before/research/autonomy/state.json')
    local_growth = state['budget_used']['new_workspace_artifacts_gib'] - old_state['budget_used']['new_workspace_artifacts_gib']
    server_growth = metrics['project_growth_bytes'] / 2**30
    old_budget = policy['budget']
    final_raw = 6
    new_raw = state['budget_used']['executed_research_experiments'] + 6 + 3 + final_raw
    assert new_raw == 70 and old_budget['executed_research_experiments_max'] == 64
    parent_audit = read_json(ROOT / phase['latest_full_state_audit']['path'])
    assert sha256(ROOT / phase['latest_full_state_audit']['path']) == phase['latest_full_state_audit']['sha256']
    assert parent_audit['complete'] and parent_audit['all_full_original_hashes_verified'] and parent_audit['two_recovery_points_retained']
    reuse = ROOT / 'research/autonomy/activations/TR15-selfplay-100000-20261101/ACCEPTANCE_REUSE.json'
    plan = {
        'at': stamp, 'phase': 'TR16', 'status': 'prepared_not_activated',
        'training_authorized': False, 'scientific_runs_registered': [], 'engineering_jobs_started': [],
        'authority': ref(HERE / 'PREPARATION_AUTHORITY.json'),
        'parent': {'stage': 'TR15', 'version': 54, 'actual_unique': 407152, 'pending_decisions': 0,
                   'source_run_id': source_run.name, 'full_state_audit': phase['latest_full_state_audit'],
                   'archive_catalog': phase['latest_archive_catalog'], 'recovery_index_sha256': parent_audit['source_v2_index_sha256']},
        'additional_effective_unique': 600000, 'absolute_target': 1007152,
        'decision_accounting': 'unique successful first-epoch optimization coverage; inherited history and PPO epochs not added again',
        'fixed_endpoint_only': True, 'whole_BO3_PPO_boundary_overshoot_reported': True,
        'planned_train_segments': 6, 'nominal_segment_increment_for_planning_only': 100000,
        'segment_is_not_a_new_hypothesis_or_checkpoint_selection': True,
        'segment_net_seconds_max': 28800, 'evaluation_raw_net_seconds_max': 21600,
        'fixed_safety_window_seconds': 86400, 'only_identity_verified_shared_wait_exempt': True,
        'training_controls': {'inherit_frozen_TR15_PPO_and_latest_frozen_self_opponent': True,
                              'refresh_opponent_only_after_full_PPO_commit': True,
                              'AMP': False, 'no_other_scientific_variable_change': True,
                              'minimum_complete_recovery_points': 2, 'completed_checkpoint_gap_max_seconds': 800,
                              'reuse_evidence': ref(reuse), 'check_latest_parent_and_exact_GPU_optimizer_all_RNG_before_science': True,
                              'single_GPU_indices': [4, 5, 6, 7], 'dynamic_CPU_choices': [4, 2, 1],
                              'original_memory_and_shared_protection_unchanged': True},
        'baseline_budget_used': deepcopy(state['budget_used']),
        'unchanged_project_compute_budget': {'GPU_max_hours': 120, 'CPU_max_hours': 60, 'GPU_final_reserve_hours': 8, 'CPU_final_reserve_hours': 12},
        'research_raw': {'project_max_before': 64, 'project_max_prepared': new_raw, 'already_used': 55,
                         'final_reserve': final_raw, 'training_raw_reserved': 6, 'endpoint_evaluation_raw_reserved': 3,
                         'extra_failed_scientific_raw_cushion': 0, 'failed_raw_still_count': True,
                         'engineering_raw_separate_from_research_raw': True,
                         'engineering_execution_allowance_granted_by_this_preparation': 0,
                         'no_automatic_seventh_train_raw_or_retry': True},
        'reference_throughput': {'run_id': source_run.name, 'metrics': ref(source_run / 'metrics.json'),
                                 'attempts': ref(source_run / 'attempts.json'), 'effective_unique': covered,
                                 'counted_execution_seconds': seconds, 'effective_unique_per_net_job_second': covered / seconds,
                                 'all_restore_checkpoint_ACK_overhead_included': True, 'forecast_is_not_a_completion_guarantee': True},
        'forecast_execution_safety_factor': 1.15, 'GPU_engineering_planning_reserve_hours': 1,
        'CPU_evaluation_analysis_planning_reserve_hours': 2,
        'compute_reserves_are_planning_margins_not_new_spending_authority': True,
        'capacity': {'local': {'hard_GiB': 240, 'warning_GiB': 200, 'physical_free_GiB_min': 20},
                     'server': {'hard_GiB': 192, 'warning_GiB': 160, 'physical_free_GiB_min': 20},
                     'next_segment_forecast_GiB': {'local': 12, 'server': 16},
                     'forecast_source': 'Observed full TR15 local stage growth (including engineering/evaluation) and scientific server growth; remeasure each segment.',
                     'reference_local_growth_GiB': local_growth, 'reference_server_growth_GiB': server_growth,
                     'projected_local_after_600000_GiB': capacity['local_project_GiB'] + local_growth * 600000 / covered,
                     'projected_server_after_600000_GiB': sum(capacity['server']['project_logical_bytes'].values()) / 2**30 + server_growth * 600000 / covered,
                     'server_retained_HDD1_counts_in_total': True,
                     'server_only_writable_root': '/srv/storage2/project_user/ptcg-hybrid-v3',
                     'raise_again_only_after_fresh_owner_mount_logical_and_physical_capacity_proof': True,
                     'hard_ceiling_never_overrides_physical_free_reserve': True},
        'archive': {'inventory': ref(HERE / 'CAPACITY_INVENTORY.json'),
                    'candidate_files': capacity['server']['candidate_files'],
                    'candidate_original_and_duplicate_bytes': capacity['server']['candidate_logical_bytes'],
                    'reclaim_not_credited_before_actual_measurement': True,
                    'reuse_complete_local_gzip_hash_archives_and_transfer_only_missing_encoded_objects': True,
                    'full_encoded_and_decompressed_raw_SHA256_on_both_sides_before_ACK_or_release': True,
                    'recheck_all_global_recovery_hash_and_inode_dependencies_immediately_before_release': True,
                    'retain_models_optimizer_two_recovery_points_league_and_experiment_records': True,
                    'batch_original_files_max': 256, 'batch_original_bytes_max': 3 * 2**30,
                    'no_archival_or_unlink_executed_by_this_preparation': True,
                    'archive_runtime_difference_acceptance_required_if_existing_reader_or_codec_changes': True},
        'endpoint_evaluation': {'protocol_reused_from': ref(ROOT / 'research/autonomy/TR15_EVALUATION_FROZEN.json'),
                                'parent_TR15_2400_BO3_reuse': True, 'new_endpoint_BO3': 2450,
                                'reliability': 50, 'primary': 1600, 'development': 800,
                                'gain_min': 0.05, 'bootstrap_95_CI_lower_gt': 0, 'bootstrap_samples': 20000,
                                'no_intermediate_strength_selection_sample_extension_final_pool_promotion_submission': True,
                                'new_stage_bound_protocol_required_before_any_scientific_launch': True},
        'activation': {'primary_controller_only': True, 'required_new_direct_training_instruction': True,
                       'no_launch_command_or_registered_training_configuration_created': True,
                       'compare_and_swap_policy_state_and_latest_parent_before_activation': True,
                       'fresh_mount_ownership_capacity_and_remote_lease_recheck_required': True,
                       'server_storage_profile_and_validator_not_installed_by_this_preparation': True},
    }
    atomic_json(HERE / 'STAGE_PLAN.json', plan)
    prepared = deepcopy(policy)
    prepared['policy_version'] = '2026-11-02-TR16-preparation-only-not-activated'
    prepared['budget'].update(executed_research_experiments_max=70,
                              new_workspace_artifacts_gib_max=240, new_workspace_artifacts_warning_gib=200)
    prepared['execution']['hybrid'].update(server_workspace_hard_max_gib=192,
                                           server_workspace_warning_gib=160, server_workspace_target_gib=160)
    prepared['forward_authorizations']['TR16_preparation'] = ref(HERE / 'PREPARATION_AUTHORITY.json')
    prepared['preparation_only'] = {'training_authorized': False, 'do_not_replace_effective_policy_without_primary_controller_reconciliation': True}
    atomic_json(HERE / 'PREPARED_POLICY.json', prepared)
    accounting = {'at': stamp, 'event': 'TR16_local_preparation_only', 'CPU_seconds_conservative_pending_posting': 120,
                  'measured_capacity_inspection_wall_seconds': capacity['inspection_wall_seconds'],
                  'GPU_seconds': 0, 'scientific_raw_added': 0, 'new_effective_unique': 0,
                  'posted_to_primary_state': False,
                  'post_once_after_primary_reconciliation_never_to_closed_TR15': True,
                  'basis': 'Conservative charge for bounded metadata/SSH inspections, preparation file generation and focused local checks; no training or compression executed.'}
    atomic_json(HERE / 'PREPARATION_CPU_ACCOUNTING.json', accounting)
    storage_authority = {'scope': 'TR16 capacity preparation; no training authority',
                         'preparation_authority': ref(HERE / 'PREPARATION_AUTHORITY.json'),
                         'authorized_target_root': '/srv/storage2/project_user/ptcg-hybrid-v3',
                         'source_root_read_only': '/srv/storage1/project_user/ptcg-hybrid-v3',
                         'server_total_project_working_set_hard_GiB': 192, 'server_warning_GiB': 160,
                         'server_free_disk_reserve_GiB': 20}
    digest = hashlib.sha256(json.dumps(storage_authority, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    profile = {'schema': 'ptcg_HDD2_TR16_storage_v3', 'project_id': '00000000-0000-0000-0000-4000ec5b6d9f',
               'root': '/srv/storage2/project_user/ptcg-hybrid-v3', 'hard_max_bytes': 192 * 2**30,
               'warning_bytes': 160 * 2**30, 'free_reserve_bytes': 20 * 2**30,
               'retained_roots': ['/srv/storage1/project_user/ptcg-hybrid-v3'],
               'authority': storage_authority, 'authority_canonical_sha256': digest,
               'preparation_only_not_installed': True}
    atomic_json(HERE / 'SERVER_STORAGE_PROFILE.prepared.json', profile)
    source = (ROOT / 'ptcg_lab/storage_profile.py').read_text(encoding='utf-8-sig')
    branch = '''    if value.get('schema')=='ptcg_HDD2_TR16_storage_v3':
        authority=value.get('authority',{})
        digest=hashlib.sha256(json.dumps(authority,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        if (str(root)!=NEW or value.get('project_id')!=PROJECT or value.get('root')!=NEW
                or value.get('hard_max_bytes')!=192*GIB or value.get('warning_bytes')!=160*GIB
                or value.get('free_reserve_bytes')!=20*GIB or value.get('retained_roots')!=[OLD]
                or digest!='AUTH_DIGEST' or value.get('authority_canonical_sha256')!=digest):
            raise ValueError('TR16 storage authority or ownership scope differs')
        return value
'''.replace('AUTH_DIGEST', digest)
    candidate = source.replace('def validate(value,root):\n', 'def validate(value,root):\n' + branch, 1)
    assert candidate != source
    (HERE / 'storage_profile.prepared.py').write_text(candidate, encoding='utf-8')
    # Controller files remain byte-identical. Activation is deliberately absent.
    assert (HERE / 'before/policy.json').read_bytes() == policy_path.read_bytes()
    assert (HERE / 'before/state.json').read_bytes() == state_path.read_bytes()
    print(json.dumps({'phase': 'TR16', 'prepared_only': True, 'absolute_target': plan['absolute_target'],
                      'raw_max_prepared': 70, 'local_hard_GiB_prepared': 240,
                      'server_hard_GiB_prepared': 192, 'training_started': False}, indent=2))


if __name__ == '__main__':
    main()
