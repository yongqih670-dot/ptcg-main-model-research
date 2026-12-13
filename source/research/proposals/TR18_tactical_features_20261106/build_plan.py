"""Build a static TR18 task package. Does not activate a stage or launch jobs."""
import copy
import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent


def read(rel):
    return json.loads((ROOT / rel).read_text(encoding='utf-8-sig'))


def binding(rel):
    p = ROOT / rel
    data = p.read_bytes()
    return {'path': p.relative_to(ROOT).as_posix(), 'bytes': len(data),
            'sha256': hashlib.sha256(data).hexdigest()}


def write(name, data):
    with (OUT / name).open('x', encoding='utf-8', newline='\n') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write('\n')


def main():
    at = datetime.now(timezone.utc).isoformat()
    guarded = ['AGENTS.md', 'research/autonomy/CURRENT_GOAL.md',
               'research/autonomy/state.json', 'research/autonomy/policy.json',
               'research/autonomy/latest-continuation.json']
    before = [binding(p) for p in guarded]
    state = read('research/autonomy/state.json')
    assert state['active_run_id'] is None and state['active_job'] is None
    assert state['current_phase'] == 'TR17_complete_training_stopped'
    old = read('research/proposals/TR17_full_scheme_AB_20261104/protocol.json')
    arm0 = read('research/proposals/TR17_full_scheme_AB_20261104/arm_A.json')
    result = read('research/autonomy/TR17_RESULTS.json')
    assert result['complete'] and result['classification'] == 'inconclusive'
    assert binding(result['endpoints']['C']['path'] + '/model.pt')['sha256'] == result['endpoints']['C']['model_sha256']
    auth = {
        'schema_version': 1, 'recorded_at_utc': at,
        'source': 'Direct human user message in sending chat, read back with Codex read_thread',
        'source_thread_id': '00000000-0000-0000-0000-16c7880f7f8d',
        'source_turn_id': '00000000-0000-0000-0000-1cce43f29019',
        'source_message_id': '00000000-0000-0000-0000-d11d7c95be2a',
        'verbatim_user_text': '根据方案设计完整实验任务，让主训练进程推进训练，时间限制等预算按实际需求自行增加',
        'destination_thread_id': '00000000-0000-0000-0000-eae5e339ca7f',
        'authorized': ['complete experiment task design', 'send task to sole existing main controller',
                       'main controller implementation, acceptance, scientific training and fixed evaluation',
                       'prospective budget, raw count and bounded job time increases based on actual need'],
        'interpretation': 'New TR18 two-arm tactical-information experiment; does not reopen old stages or authorize infinite science.',
        'source_tool_evidence': 'SOURCE_AUTHORIZATION_EVIDENCE.json',
        'not_a_signed_runtime_ticket': True,
    }
    write('USER_AUTHORIZATION.json', auth)
    shared = copy.deepcopy(arm0)
    shared.update(phase='TR18', document_kind='execution_blueprint_main_controller_must_activate',
                  new_branch_hidden_width=128, scientific_training_seeds=1)
    shared['fork_policy']['learner_sampling_seed'] = 2026110618
    shared['feature_schema'] = 'TR18-additive-tactical-v1-freeze-layout-before-science'
    shared['model_extensions'] = {'type': 'same_capacity_blind_tactical_residual', 'hidden_width': 128,
        'activation': 'GELU', 'policy_and_value_output_init': 'zero',
        'old_feature_semantics_unchanged': True, 'recurrent_memory': False,
        'reads_existing_context_and_candidates': True}
    shared['optimizer'] = 'inherit original parent Adam for inherited tensors; identical new groups and fresh moments for new tensors'
    shared['agent_kind'] = 'TR18 adapter to be registered and accepted by main controller'
    shared['frozen_existing_ppo_reference'] = binding('research/proposals/TR17_full_scheme_AB_20261104/arm_A.json')
    for label, mode in [('D0', 'zero_tactical_values_and_validity_masks'), ('D1', 'public_information_tactical_values_and_validity_masks')]:
        arm = copy.deepcopy(shared)
        arm.update(arm='TR18-' + label, tactical_input_mode=mode)
        write('arm_' + label + '.json', arm)
    protocol = copy.deepcopy(old)
    protocol.pop('teacher_commit', None)
    protocol.update(phase='TR18', scientific_status='authorized_task_not_yet_activated',
        hypothesis='effect_of_public_dynamic_damage_and_KO_information_at_equal_architecture_and_training_volume',
        training_order=['D0', 'D1'], policy_seed_base=2026110618,
        evaluation_total_complete_BO3=24150,
        candidate_specs={'C': result['endpoints']['C'], 'D0': 'bind_fixed_D0_endpoint', 'D1': 'bind_fixed_D1_endpoint'},
        evaluation_order='reliability C,D0,D1; panel C,D0,D1; auxiliary C,D0,D1',
        policy_seed_derivation='int.from_bytes(SHA256(UTF8("TR18|2026110618|"+cell_id+"|"+str(seat)+"|"+str(zero_based_series_within_seat))).digest()[:4],"big")',
        result_scope='one predefined training seed, development panel, no universal or holdout claim')
    rolemap = {'C': 'C', 'A': 'D0', 'B': 'D1'}
    for cell in protocol['cells']:
        old_role = cell['role']; cell['role'] = rolemap[old_role]
        cell['cell_id'] = rolemap[old_role] + cell['cell_id'][len(old_role):]
        if cell['purpose'] == 'primary_panel':
            cell['series_count'] = 400; cell['seat_counts'] = [200, 200]
        elif cell['purpose'] == 'auxiliary_ppo':
            cell['series_count'] = 4800; cell['seat_counts'] = [2400, 2400]
        elif cell['purpose'] == 'reliability':
            cell['series_count'] = 50; cell['seat_counts'] = [25, 25]
        else:
            raise ValueError(cell['purpose'])
    protocol['primary'].update(delta='D1_minus_D0')
    protocol['primary'].pop('B_wins'); protocol['primary'].pop('A_wins')
    protocol['primary'].update(D1_wins='delta>=0.05 and CI95_low>0', D0_wins='delta<=-0.05 and CI95_high<0',
        otherwise='inconclusive_no_information_module_winner')
    protocol['bootstrap'].update(seed=2026110619,
        comparison_order=['D1-D0-panel', 'D0-C-panel', 'D1-C-panel', 'D0-C-auxiliary', 'D1-C-auxiliary', 'D1-D0-auxiliary'])
    protocol['classification'] = ['D1_wins_eligible', 'D0_wins_eligible', 'inconclusive',
        'winner_fails_adoption_guard', 'both_regress_keep_C', 'invalid_experiment']
    protocol['replay_capture'] = {'primary_per_opponent_per_seat': 'first 10 preassigned within-seat indices',
        'auxiliary_per_seat': 'first 50 preassigned within-seat indices', 'reliability': 'all 50',
        'all_anomalies': True, 'selection_independent_of_outcome': True, 'planned_regular_full_BO3_replays': 930}
    protocol['diagnostic_metrics'] = ['supported_rule_coverage', 'damage_prediction_error', 'KO_false_positive_and_negative',
        'direct_legal_KO_choice_descriptive', 'deck_out_and_draw_to_empty', 'seat_opponent_prize_breakdown',
        'end_to_end_cost_and_inference_latency']
    protocol['precision_planning'] = {'variance_bound': 0.25, 'independent_difference_half_width_normal95':
        {str(n): 1.96 * math.sqrt(0.5 / n) for n in [1600, 3200, 4800]},
        'scope': 'approximate planning precision, not measured CI, power or guaranteed success'}
    write('protocol.json', protocol)
    budget = read('research/proposals/TR17_full_scheme_AB_20261104/budget_policy.json')
    budget = {
        'schema_version': 1, 'phase': 'TR18', 'document_kind': 'allocation_and_automatic_amendment_blueprint',
        'initial_allocation': {'GPU_job_hours': 48, 'CPU_job_hours': 24,
                               'training_raw': 8, 'engineering_raw': 12, 'evaluation_raw': 9},
        'measured_original_path_basis': {'TR17_A_effective_unique': 100110,
            'TR17_A_total_accepted_segment_GPU_seconds': sum(x['charged_GPU_seconds'] for x in state['forward_phases']['TR17']['arms']['A']['accepted_segments']),
            'new_module_runtime': 'must_measure; no transfer of TR17-B slowdown assumption'},
        'used_snapshot': state.get('budget_used'),
        'cap_formula': 'actual consumed + other outstanding commitments + allocated remaining fixed work + protected final reserve, never reduce old cap',
        'final_reserve': {'GPU_job_hours': 8, 'CPU_job_hours': 12, 'raw': 6},
        'automatic_extension': {'margin': 1.30, 'trigger': 'conservative remaining measured cost exceeds available allocation',
            'GPU_chunk_hours': 24, 'CPU_chunk_hours': 12, 'train_raw_chunk': 4,
            'engineering_and_evaluation_raw': 'actual necessary finite count',
            'new_bounded_ticket_extension': True, 'new_scientific_volume_or_seed_extension': False,
            'append_only_receipt_before_new_ticket': True, 'retroactive_change': False},
        'default_net_seconds': {'training': 28800, 'evaluation': 21600, 'CPU_engineering': 1800, 'GPU_engineering': 5400},
        'default_safety_wall_seconds': 86400,
        'resource': budget['resource'],
        'checkpoint': {'maximum_reliable_completed_gap_seconds': 800, 'two_full_recovery_points': True,
            'commit_trigger': 'inherit latest accepted conservative high-water reserve, do not revert to stale 740s trigger'},
        'waiting': budget['waiting'], 'repeat_failure_policy': budget['repeat_failure_policy'],
        'all_failure_preparation_restore_archive_engineering_evaluation_costs_retained': True,
        'no_new_Goal_chat_agent_heartbeat_paid_cloud_final_pool_champion_or_submission': True,
    }
    write('budget_policy.json', budget)
    inputs = {}
    def bind(rel):
        item = binding(rel); inputs[item['path']] = item; return item
    for rel in guarded + ['research/autonomy/TR17_RESULTS.json', 'research/autonomy/SCHEME_DECISION.json',
        'research/proposals/TR17_full_scheme_AB_20261104/arm_A.json',
        'research/proposals/TR17_full_scheme_AB_20261104/protocol.json',
        'ptcg_lab/public_cg/metadata.json',
        'agents/learned/tr17-b-endpoint/ptcg/rl/encoder.py',
        'agents/learned/tr17-b-endpoint/ptcg/effects.py']:
        bind(rel)
    for key in ['parent_full_state_audit', 'parent_archive_catalog', 'CPU_parent_fork_acceptance']:
        expected = state['forward_phases']['TR17'][key]
        assert bind(expected['path'])['sha256'] == expected['sha256']
    bind(result['endpoints']['C']['path'] + '/model.pt')
    bind(result['endpoints']['C']['path'] + '/deck.csv')
    for cell in protocol['cells']:
        ref = cell['reference']
        for name, expected in ref.get('files', {}).items():
            assert bind(str(Path(ref['path']) / name))['sha256'] == expected, (ref['id'], name)
        if ref.get('model_sha256'):
            assert bind(ref['path'] + '/model.pt')['sha256'] == ref['model_sha256']
    for rel in ['runs/20261106T091527Z_tr17-eval-08-a-auxiliary-ppo_e07d72/episode-00000.json.gz',
                'runs/20261106T093337Z_tr17-eval-09-b-auxiliary-ppo_3c8234/episode-00000.json.gz']:
        bind(rel)
    write('INPUT_BINDINGS.json', {'at_utc': at, 'files': list(inputs.values()),
        'source_hash_check_not_full_new_recovery_acceptance': True})
    write('EVIDENCE.json', {'source': 'read-only audit of TR17 original public observations and logs',
        'A_B_encoder_cards_tracker_effects_identical': True,
        'retained_AB_BO3_count': 12,
        'conditional_attack_audit': {'A': {'attacks': 26, 'actual_KOs': 23, 'KO_flag_zero': 23},
                                      'B': {'attacks': 40, 'actual_KOs': 35, 'KO_flag_zero': 34}},
        'damage_example': {'run': '20261106T093337Z_tr17-eval-09-b-auxiliary-ppo_3c8234',
            'episode': 0, 'round': 1, 'step': 37, 'damage': 180, 'defender_HP': 170, 'base_damage': 30},
        'deckout_example': {'run': '20261106T091527Z_tr17-eval-08-a-auxiliary-ppo_e07d72',
            'episode': 0, 'round': 2, 'step': 338, 'deck_before': 2, 'deck_after': 0,
            'legal_attack_before_draw': True, 'subsequent_terminal_reason': 2,
            'alternative_guaranteed_win_claim': False},
        'limitations': ['not a representative full-evaluation error rate', 'not proof of cause of B-A strength difference',
                       'used diagnostic cases are not independent strength validation'],
        'purpose': 'regression and hypothesis rationale only'})
    totals = {role: sum(c['series_count'] for c in protocol['cells'] if c['role'] == role) for role in ['C', 'D0', 'D1']}
    assert totals == {'C': 8050, 'D0': 8050, 'D1': 8050}, totals
    assert sum(totals.values()) == 24150
    assert all(sum(c['seat_counts']) == c['series_count'] for c in protocol['cells'])
    assert all(c['seat_counts'][0] == c['seat_counts'][1] for c in protocol['cells'])
    after = [binding(p) for p in guarded]
    assert before == after
    write('VALIDATION.json', {'at_utc': at, 'status': 'design_and_input_checks_passed',
        'actual_runtime_acceptance': False, 'training_started': False,
        'evaluation_totals': totals, 'total_BO3': 24150, 'regular_replays': 930,
        'input_file_hashes_checked': len(inputs), 'control_files_unchanged': True,
        'before': before, 'after': after})
    files = [binding(str(p.relative_to(ROOT))) for p in sorted(OUT.iterdir())
             if p.is_file() and p.name not in ['PLAN_MANIFEST.json', 'DELIVERY_RECEIPT.json']]
    write('PLAN_MANIFEST.json', {'at_utc': at, 'files': files,
        'delivery_receipt_excluded_because_created_after_dispatch': True})
    print(json.dumps({'output_dir': str(OUT), 'manifest': binding(str((OUT / 'PLAN_MANIFEST.json').relative_to(ROOT))),
                      'input_files': len(inputs), 'BO3': 24150, 'guarded_files_unchanged': True}, ensure_ascii=False))


if __name__ == '__main__':
    main()
