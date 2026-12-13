"""Build this directory's design artifacts only. Never imports training code."""
from __future__ import annotations

import copy
import datetime as dt
import hashlib
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
RUN = '20261103T214510Z_tr16-s007_11b9d8'
SIDE = '00000000-0000-0000-0000-de0504018228'
MAIN = '00000000-0000-0000-0000-eae5e339ca7f'


def read(path):
    return json.loads((ROOT / path).read_text(encoding='utf-8-sig'))


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def binding(path, expected=None):
    p = ROOT / path
    digest = sha(p)
    if expected is not None:
        assert digest == expected, f'Hash mismatch: {path}'
    return {'path': p.relative_to(ROOT).as_posix(), 'bytes': p.stat().st_size,
            'sha256': digest}


def write(name, obj):
    p = HERE / name
    assert p.parent == HERE
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def main():
    # This generator is for initial packaging, not regeneration after activation.
    assert not (HERE / 'DELIVERY_RECEIPT.json').exists(), 'Already delivered; do not rewrite frozen plan'
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    protected = ['research/autonomy/policy.json', 'research/autonomy/state.json',
                 'research/autonomy/latest-continuation.json', 'research/autonomy/CURRENT_GOAL.md']
    before = [binding(p) for p in protected]
    state = read('research/autonomy/state.json')
    assert state.get('active_job') is None and state.get('active_run_id') is None
    train = read('research/autonomy/TR16-training-frozen.json')
    evaluation = read('research/autonomy/TR16_EVALUATION_FROZEN.json')
    proof_path = f'runs/{RUN}/postflight/{RUN}/metrics.json'
    catalog_path = f'runs/{RUN}/postflight/{RUN}/verified-archive-catalog.json'
    proof, catalog = read(proof_path), read(catalog_path)
    assert proof['actual_unique'] == 839120 and proof['latest_pending_decisions'] == 4174
    assert proof['latest_point']['model']['version'] == 107
    assert proof['complete'] and proof['all_full_original_hashes_verified']
    assert proof['checked_points'][0]['partial_PPO'] is False
    endpoint_path = 'research/autonomy/activations/TR16-volume-600000-20261102/v107-endpoint-evaluation-20261104/ENDPOINT_SPEC.json'
    endpoint = read(endpoint_path)
    assert endpoint['lineage_effective_unique'] == 839120

    authorization = {
        'schema_version': 1, 'phase': 'TR17', 'recorded_at_utc': now,
        'source_thread_id': SIDE, 'destination_thread_id': MAIN,
        'source_type': 'direct_human_message_in_sending_side_chat',
        'provenance_limit': 'Assistant-recorded verbatim quote; not a platform-signed transcript. Forwarded at explicit human request.',
        'exact_user_quote': '那还是沿用单卡策略吧，设计完整的执行方案让主进程执行，时间限制或预算等内容都可自行增加，无需询问。现在授权你设计完方案后让主进程推进训练实验。',
        'referenced_context': 'User annotated complete-scheme TR17-A/B proposal: TR16 v107/839120; original versus teacher history+zone+GRU; +100000 effective unique decisions per arm; single GPU serial.',
        'authorizes': ['write execution plan', 'send plan to existing main controller',
                      'main-controller implementation and necessary acceptance',
                      'serial A and B training from frozen parent', 'fixed endpoint evaluation and analysis',
                      'prospective autonomous compute/time/raw/capacity quota increases within owned resources'],
        'not_authorized_by_this_extension': ['additional science beyond fixed two arms and minimal indivisible overshoot',
            'second controller or simultaneous heavy jobs', 'new Goal/chat/subagent/heartbeat',
            'paid cloud or broader hardware entitlements', 'hidden final-pool tuning',
            'automatic Kaggle submission or upload of full recovery/training archives'],
        'activation_owner': 'existing main thread only', 'side_chat_started_training': False,
    }
    write('USER_AUTHORIZATION.json', authorization)

    source_manifest_path = f'runs/{RUN}/source-manifest.json'
    source_manifest = read(source_manifest_path)
    source_bindings = []
    for relative, expected in source_manifest.items():
        path = f'runs/{RUN}/source/' + relative.replace('\\', '/')
        source_bindings.append(binding(path, expected))
    artifact_paths = [proof_path, catalog_path, endpoint_path, source_manifest_path,
        f'runs/{RUN}/config.json', f'runs/{RUN}/environment.json',
        'research/autonomy/TR16-training-frozen.json', 'research/autonomy/TR16_EVALUATION_FROZEN.json']
    artifacts = [binding(p) for p in artifact_paths]
    teacher_zip = binding('output/tr15_laptop_handoff_20261104/teacher_94147fb_source.zip',
                         '1eef384432da2972fe43344aaa2dc0dfe96900892e786ab460c2da9e2206c4c6')
    parent_export = binding(endpoint['path'] + '/model.pt', endpoint['model_sha256'])
    # Reuse full archive proof; verify compressed latest model/tail/manifest bytes now.
    latest = proof['latest_point']
    important = [latest['model']['object'], latest['tail'], latest['manifest']]
    compressed = []
    for obj in important:
        entries = [o for o in catalog['objects'] if o['sha256'] == obj['sha256']]
        assert entries, obj['path']
        e = entries[0]
        assert e['storage'] == 'gzip_ack'
        ack = e['ack']
        compressed.append({'original': obj, 'ack': ack,
            'encoded_file_verified': binding(e['archive_root'] + '/' + ack['archive_relative'], ack['storage']['sha256'])})
    panel = evaluation['endpoint_development_cells']
    assert len(panel) == 8
    opponent_bindings = []
    for cell in panel:
        ref = cell['reference']
        for relative, expected in ref['files'].items():
            opponent_bindings.append(binding(ref['path'] + '/' + relative.replace('\\', '/'), expected))
    write('INPUT_BINDINGS.json', {
        'schema_version': 1, 'built_at_utc': now,
        'root_at_design': str(ROOT), 'mutable_context_snapshot_not_activation_precondition': before,
        'parent': {'run_id': RUN, 'version': 107, 'effective_unique': 839120,
            'excluded_preserved_pending': 4174, 'export_spec': endpoint,
            'export_file': parent_export, 'latest_point': latest,
            'checked_points': proof['checked_points'],
            'full_archive_verification_reused_from': proof_path,
            'reuse_caveat': 'Existing proof includes storage_capacity_difference_passed=false; no new capacity acceptance is inferred. Main must perform TR17 capacity/ticket gate checks.',
            'latest_compressed_objects_checked_now': compressed},
        'teacher': {'commit': '94147fb4b1f2779fdba2fb31220d14d01f023c86',
            'branch': 'codex/history-zone-gru',
            'server_read_only_source': '/srv/storage3/project_user/ptcg-main-model-research',
            'source_zip': teacher_zip},
        'artifacts': artifacts, 'accepted_TR16_source_files': source_bindings,
        'frozen_opponent_files': opponent_bindings,
        'live_training_source_not_yet_frozen': True,
    })
    common = {'schema_version': 1, 'document_kind': 'design_blueprint_not_signed_job_ticket',
        'phase': 'TR17', 'parent_run_id': RUN, 'parent_version': 107,
        'parent_full_model_sha256': latest['model']['object']['sha256'],
        'parent_export_spec': endpoint,
        'baseline_effective_unique': 839120, 'target_new_effective_unique': 100000,
        'nominal_lineage_endpoint': 939120, 'excluded_pending': 4174,
        'fork_policy': {'preserve_parent_archive': True, 'new_sampling_only': True,
            'new_arm_namespaced_series_ids': True, 'learner_sampling_seed': 2026110400,
            'reset_sampling_rng_after_model_construction': True,
            'claim_bit_exact_parent_continuation': False},
        'ppo': copy.deepcopy(train['ppo']), 'precision': 'float32', 'amp': False,
        'engine_manifest_sha256': train['engine_manifest_sha256'],
        'feature_schema': endpoint['feature_schema'], 'learner_sampling_mode': 'inherit_TR16',
        'opponent_action_mode': 'greedy_inherit_TR16', 'opponent_refresh': 'after_complete_PPO_commit',
        'opponent_identity_scope': 'whole_BO3',
        'stop': 'first_complete_update_at_or_above_100000_first_epoch_successfully_covered_unique_new_decisions',
        'overshoot': 'minimal_indivisible_complete_BO3_game_update_only_report_actual_and_pending',
        'remaining_training_after_endpoint': False,
    }
    a = copy.deepcopy(common)
    a.update({'arm': 'TR17-A', 'model_extensions': None, 'agent_kind': 'transformer_rl',
        'optimizer': 'inherit_full_parent_Adam_steps_moments_groups', 'preserve_parent_value': True,
        'ppo_replay': 'original_nonrecurrent',
        'league': {'weights': {'latest_frozen_learner': 1.0, 'historical_learner': 0.0,
                              'fixed_diverse': 0.0, 'weakness_training_opponents': 0.0}}})
    b = copy.deepcopy(common)
    b.update({'arm': 'TR17-B', 'model_extensions': {'zone_readout': True, 'heads': 4, 'memory_size': 128},
        'agent_kind': 'zone_memory_rl', 'model_schema': 'zone-gru-v2',
        'optimizer': 'new_Adam_teacher_complete_scheme', 'preserve_parent_value': True,
        'initialization': {'new_residual_outputs_zero': True, 'new_modules_seed': 2026110402,
                           'CPU_parent_behavior_absolute_tolerance': 1e-6},
        'ppo_replay': 'full_game_current_weights_hidden_from_zero_full_BPTT',
        'recurrent_replay_tolerance': 1e-4, 'store_old_full_logp': True,
        'sequence_index_required': True, 'truncate_BPTT': False,
        'hidden_reset': 'each_player_each_game', 'hidden_advance': 'once_per_nonforced_decision',
        'league': {'weights': {'latest_frozen_learner': .8, 'historical_learner': .2,
                              'fixed_diverse': 0.0, 'weakness_training_opponents': 0.0},
            'history_window': 8, 'history_startup': 'latest_frozen_learner',
            'history_sampling': 'uniform_recent_noncurrent_compatible_committed_versions',
            'initial_history': [], 'initial_latest': 'extended_TR16_parent',
            'import_original_architecture_history': False}})
    write('arm_A.json', a)
    write('arm_B.json', b)

    cells = []
    for role in ['C', 'A', 'B']:
        for old in panel:
            cells.append({'cell_id': role + '-panel-' + old['reference']['id'],
                'role': role, 'purpose': 'primary_panel', 'series_count': 200,
                'seat_counts': [100, 100], 'reference': copy.deepcopy(old['reference'])})
        for purpose, n in [('auxiliary_ppo', 1600), ('reliability', 50)]:
            cells.append({'cell_id': role + '-' + purpose, 'role': role, 'purpose': purpose,
                'series_count': n, 'seat_counts': [n // 2, n // 2],
                'reference': copy.deepcopy(evaluation['endpoint_primary_cell']['reference'])})
    protocol = {
        'schema_version': 1, 'phase': 'TR17', 'scientific_status': 'designed_not_executed',
        'hypothesis': 'complete_teacher_scheme_vs_original_at_equal_new_effective_unique_volume',
        'training_order': ['A', 'B'], 'max_concurrent_heavy_jobs': 1, 'GPU_count': 1,
        'scientific_training_seeds_per_arm': 1, 'new_effective_unique_per_arm': 100000,
        'parent_effective_unique': 839120, 'nominal_endpoint_per_arm': 939120,
        'teacher_commit': '94147fb4b1f2779fdba2fb31220d14d01f023c86',
        'candidate_specs': {'C': endpoint, 'A': 'bind_fixed_A_endpoint_after_training',
                            'B': 'bind_fixed_B_endpoint_after_training_as_zone_memory_rl'},
        'evaluation_begins_after_both_endpoints_frozen': True,
        'evaluation_total_complete_BO3': 9750, 'cells': cells,
        'evaluation_order': 'reliability C,A,B; primary_panel C,A,B in frozen cell order; auxiliary_ppo C,A,B',
        'policy_seed_base': 2026110400,
        'policy_seed_derivation': 'int.from_bytes(SHA256(UTF8("TR17|2026110400|"+cell_id+"|"+str(seat)+"|"+str(zero_based_series_within_seat))).digest()[:4],"big")',
        'seats': [0, 1], 'paired_environment_claim': False,
        'native_environment_seed_exposed': False, 'reuse_old_strength_rows': False,
        'primary': {'score': {'win': 1.0, 'draw': .5, 'loss': 0.0},
            'aggregation': 'equal_weight_eight_opponents_each_balanced_seats',
            'delta': 'B_minus_A', 'practical_margin': .05,
            'B_wins': 'delta>=0.05 and CI95_low>0',
            'A_wins': 'delta<=-0.05 and CI95_high<0',
            'otherwise': 'no_clear_winner_keep_original_scheme'},
        'bootstrap': {'samples': 20000, 'seed': 2026110401,
            'unit': 'complete_BO3', 'method': 'independent_by_role_stratified_by_opponent_and_seat',
            'interval': 'percentile_95',
            'comparison_order': ['B-A-panel', 'A-C-panel', 'B-C-panel', 'A-C-auxiliary', 'B-C-auxiliary']},
        'adoption_guards': {'algorithm_errors': 0, 'invalid_actions': 0, 'fallbacks': 0,
            'panel_relative_C': 'point_delta>=0 and CI95_low>-0.03',
            'auxiliary_relative_C': 'point_delta>=0 and CI95_low>-0.03',
            'not_strict_no_regression_proof': True},
        'classification': ['B_wins_eligible', 'A_wins_eligible', 'inconclusive',
            'winner_fails_adoption_guard', 'both_regress_keep_TR16', 'invalid_experiment'],
        'preserve_TR16_if_no_eligible_endpoint': True,
        'result_scope': 'single_training_seed_screening_not_universal_algorithm_claim',
        'no_sample_extension_no_checkpoint_selection_no_final_pool': True,
        'automatic_champion_or_submission': False,
    }
    write('protocol.json', protocol)

    used = state['budget_used']
    budget = {'schema_version': 1, 'phase': 'TR17', 'automatic_increases_authorized': True,
        'initial_stage': {'gpu_job_hours': 72, 'cpu_job_hours': 24, 'combined_job_hours': 96,
            'GPU_allocation': {'A_training': 16, 'B_training': 48, 'engineering': 8},
            'CPU_allocation': {'engineering_archiving_analysis': 8, 'endpoint_evaluation': 16},
            'raw': {'A_training': 3, 'B_training': 8, 'engineering': 8, 'evaluation': 9, 'total': 28},
            'attempts_per_raw': 1, 'repair_requires_new_counted_raw': True},
        'old_final_reserves_untouched': {'gpu_job_hours': 8, 'cpu_job_hours': 12, 'raw': 6},
        'design_time_used_snapshot': used,
        'illustrative_minimum_project_caps_recompute_at_activation': {
            'gpu_job_hours': math.ceil(used['gpu_job_wall_hours'] + 72 + 8),
            'cpu_job_hours': math.ceil(used['cpu_job_wall_hours'] + 24 + 12),
            'raw': used['executed_research_experiments'] + 28 + 6},
        'cap_formula': 'max(existing_cap, used_at_activation + TR17_allocation + original_final_reserve)',
        'default_net_seconds': {'training_raw': 28800, 'evaluation_raw': 21600,
            'CPU_engineering_raw': 1800, 'GPU_engineering_raw': 3600},
        'default_safety_wall_seconds': 86400,
        'autonomous_extension': {'GPU_chunk_hours': 24, 'CPU_chunk_hours': 12,
            'training_raw_chunk': 4, 'engineering_and_evaluation_raw': 'actual_needed_count',
            'remaining_cost_forecast_margin': 1.3,
            'trigger': 'before_next_ticket_if_conservative_forecast_plus_remaining_fixed_evaluation_exceeds_available',
            'require_append_only_amendment_receipt_before_ticket': True,
            'allow_prospective_bounded_ticket_limit_increase': True,
            'retroactive_old_ticket_or_cost_change': False,
            'science_quantity_extension': False},
        'waiting': 'only_identity_bound_measured_shared_resource_blocked_time_exempt; actual_work_charged',
        'resource': {'server_owned_write_root': '/srv/storage2/project_user/ptcg-hybrid-v3',
            'authorized_GPU_ids': [4, 5, 6, 7], 'preferred_GPU_ids': [6, 7],
            'concurrent_GPU_count': 1, 'global_heavy_jobs': 1,
            'foreign_process_presence_alone_requires_wait': False,
            'CPU_and_RAM': 'inherit_latest_effective_per_GPU_shares_dynamic_CPU_2_or_1_allowed',
            'scientific_PPO_on_local_machine': False,
            'capacity_GiB': {'local_hard': 240, 'local_warning': 200,
                'server_hard': 240, 'server_warning': 200, 'physical_free_min': 20},
            'capacity_increase': '64GiB_steps_owned_root_only_after_mount_owner_free_capacity_gate_acceptance'},
        'checkpoint': {'complete_to_complete_seconds_max': 800, 'commit_reserve_seconds_min': 60,
            'trigger_seconds': 740, 'reliable_points_retained': 2,
            'release_original_only_after_full_ACK_and_no_recovery_reference': True},
        'repeat_failure_policy': 'after_three_same_root_cause_failures_require_root_cause_review_and_reproducer_proof_before_next_attempt',
        'budget_numbers_are_allocations_not_runtime_predictions': True,
    }
    write('budget_policy.json', budget)

    assert sum(c['series_count'] for c in cells) == 9750
    assert len(cells) == 30
    for role in ['C', 'A', 'B']:
        assert sum(c['series_count'] for c in cells if c['role'] == role) == 3250
        for c in (x for x in cells if x['role'] == role):
            assert sum(c['seat_counts']) == c['series_count']
    assert a['nominal_lineage_endpoint'] == b['nominal_lineage_endpoint'] == 839120 + 100000
    assert a['ppo'] == b['ppo']
    after = [binding(p) for p in protected]
    assert before == after, 'Live control files changed during packaging; inspect rather than overwrite'
    write('VALIDATION.json', {'at_utc': dt.datetime.now(dt.timezone.utc).isoformat(),
        'status': 'PASS_DESIGN_AND_INPUT_BINDINGS_ONLY',
        'checks': {'json_parse_and_design_invariants': True, '30_cells_9750_complete_BO3': True,
            'two_arms_100000_each': True, 'common_PPO_equal': True,
            'protected_live_control_files_unchanged_during_build': True,
            'frozen_opponent_files_verified': len(opponent_bindings),
            'accepted_TR16_source_files_verified': len(source_bindings),
            'latest_encoded_recovery_objects_verified': len(compressed),
            'teacher_source_zip_hash_verified': True, 'parent_export_hash_verified': True},
        'not_performed_here': ['new_training_code_integration', 'TR17_CPU_native_GPU_acceptance',
                              'scientific_training', 'new_endpoint_evaluation'],
        'all_original_full_archive_hashes_reused_from_prior_proof_not_recomputed_here': True})
    own = [binding(p.relative_to(ROOT).as_posix()) for p in sorted(HERE.iterdir())
           if p.is_file() and p.name not in ('PLAN_MANIFEST.json', 'DELIVERY_RECEIPT.json')]
    write('PLAN_MANIFEST.json', {'at_utc': now, 'files': own,
        'delivery_receipt_excluded_because_created_after_dispatch': True})
    print(json.dumps({'status': 'built_and_validated', 'files': len(own),
        'opponent_file_checks': len(opponent_bindings), 'accepted_source_checks': len(source_bindings),
        'plan_manifest_sha256': sha(HERE / 'PLAN_MANIFEST.json'),
        'protected_control_files_unchanged': True}))


if __name__ == '__main__':
    main()
