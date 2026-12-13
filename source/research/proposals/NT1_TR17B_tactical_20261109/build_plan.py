"""Static NT1 revision package; no live activation or training side effects."""
import copy
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
OLD = ROOT / 'research/autonomy/activations/TR18-tactical-D0D1-20261106/frozen-design'


def read(p):
    return json.loads(Path(p).read_text(encoding='utf-8-sig'))


def bind(p):
    p = Path(p); data = p.read_bytes()
    return {'path': p.relative_to(ROOT).as_posix(), 'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()}


def write(name, obj):
    with (OUT / name).open('x', encoding='utf-8', newline='\n') as f:
        json.dump(obj, f, ensure_ascii=False, indent=2); f.write('\n')


def main():
    at = datetime.now(timezone.utc).isoformat()
    protected = [ROOT / p for p in ['AGENTS.md','research/autonomy/CURRENT_GOAL.md','research/autonomy/state.json',
        'research/autonomy/policy.json','research/autonomy/latest-continuation.json']]
    before = [bind(p) for p in protected]
    state = read(ROOT / 'research/autonomy/state.json'); oldstate = state['forward_phases']['TR18']
    assert not oldstate['scientific_training_started'] and not oldstate['training_run_ids']
    assert state['active_run_id'] is None and state['active_job'] is None
    parent = read(ROOT / 'research/autonomy/TR17_RESULTS.json')['endpoints']['B']
    assert parent['lineage_effective_unique'] == 939244 and parent['checkpoint_version'] == 120
    base = ROOT / 'runs' / parent['training_run_id']; proof_path = base / 'postflight' / base.name / 'metrics.json'
    proof = read(proof_path)
    assert proof['actual_unique'] == 939244 and proof['latest_pending_decisions'] == 0
    assert proof['all_full_original_hashes_verified'] and proof['local_and_server_full_recovery_verified']
    assert bind(ROOT / parent['path'] / 'model.pt')['sha256'] == parent['model_sha256']
    parent_binding = {'parent_export_spec': parent, 'full_state_proof': bind(proof_path),
        'latest_point': proof['latest_point'], 'source_index_sha256': proof['source_v2_index_sha256'],
        'baseline_effective_unique': 939244, 'parent_pending': 0, 'target_per_arm': 100000,
        'nominal_endpoint_per_arm': 1039244, 'raw_cursor_counter_not_effective_unique': True,
        'full_model_sha256': proof['latest_point']['model']['object']['sha256'],
        'accepted_runtime': state['forward_phases']['TR17']['accepted_runtime_manifest'],
        'NT1_fresh_gpu_restore_and_new_module_acceptance_still_required': True}
    write('PARENT_BINDING.json', parent_binding)
    evidence = read(OUT / 'SOURCE_AUTHORIZATION_EVIDENCE.json')
    write('USER_AUTHORIZATION.json', {'at_utc': at, 'source_thread_id': evidence['source_thread_id'],
        'source_turn_id': evidence['turn_id'], 'source_message_id': evidence['user_message']['id'],
        'verbatim_user_text': evidence['user_message']['content'][0]['text'].strip(),
        'requested_model': 'gpt-6.1-sol', 'requested_thinking': 'xhigh',
        'project_id': '00000000-0000-0000-0000-7b4609439ba1',
        'authorizes_one_new_controller_chat_and_handoff': True,
        'phase': 'NT1', 'supersedes_future_TR18_execution_only': True,
        'automatic_measured_need_budget_raw_bounded_time_extension': True})
    for label in ['D0','D1']:
        arm = read(OLD / ('arm_'+label+'.json'))
        arm.update(phase='NT1', arm='NT1-'+label, parent_run_id=parent['training_run_id'], parent_version=120,
            parent_export_spec=parent, parent_full_model_sha256=parent_binding['full_model_sha256'],
            baseline_effective_unique=939244, nominal_lineage_endpoint=1039244, excluded_pending=0,
            feature_schema='NT1-zone-gru-v2-additive-tactical-v1',
            ppo_replay='full_game_current_weights_hidden_from_zero_full_BPTT',
            truncate_BPTT=False, hidden_reset='each_player_each_game', hidden_advance='once_per_nonforced_decision',
            recurrent_replay_tolerance=1e-4, store_old_full_logp=True, sequence_index_required=True,
            parent_model_extensions=parent['model_extensions'],
            optimizer='inherit ALL TR17-B final Adam moments steps groups; identical fresh groups only for NEW tactical tensors',
            agent_kind='NT1 recurrent tactical adapter; load original zone_memory_rl parent',
            inherited_numeric_path=parent_binding['accepted_runtime'],
            preserve_all_B_trained_residual_and_GRU_parameters=True)
        arm['model_extensions']['recurrent_memory'] = 'inherited B GRU128 preserved; no extra GRU'
        arm['model_extensions']['policy_and_value_output_init'] = 'zero NEW tactical outputs only; never zero inherited B outputs'
        arm['fork_policy']['learner_sampling_seed'] = 2026110901
        arm['fork_policy']['parent_RNG_league_cursor_archived'] = True
        arm['league']['weights'] = {'latest_frozen_learner': 1.0, 'historical_learner': 0.0,
            'fixed_diverse': 0.0, 'weakness_training_opponents': 0.0}
        arm['sequence_batch_policy'] = 'inherit accepted B full-game grouping; 256 nominal decisions is NOT permission to truncate/shuffle timesteps; freeze same grouping in both arms before science'
        arm['document_kind'] = 'NT1 execution blueprint pending sole new controller activation'
        write('arm_'+label+'.json', arm)
    protocol = read(OLD / 'protocol.json')
    protocol.update(phase='NT1', parent_effective_unique=939244, nominal_endpoint_per_arm=1039244,
        scientific_status='authorized_new_parent_revision_not_yet_activated',
        policy_seed_base=2026110901, candidate_specs={'C':parent,'D0':'bind_NT1_D0_endpoint','D1':'bind_NT1_D1_endpoint'},
        policy_seed_derivation='int.from_bytes(SHA256(UTF8("NT1|2026110901|"+cell_id+"|"+str(seat)+"|"+str(zero_based_series_within_seat))).digest()[:4],"big")',
        preserve_parent_if_no_eligible_endpoint=True)
    protocol.pop('preserve_TR16_if_no_eligible_endpoint',None)
    protocol['bootstrap']['seed'] = 2026110902
    protocol['reference_C_definition'] = 'TR17-B v120/939244 frozen parent, freshly evaluated'
    for cell in protocol['cells']:cell['cell_id'] = 'NT1-'+cell['cell_id']
    write('protocol.json',protocol)
    budget = read(OLD / 'budget_policy.json'); budget['phase'] = 'NT1'
    bsegs=state['forward_phases']['TR17']['arms']['B']['accepted_segments']
    budget['measured_original_path_basis'] = {'TR17_B_effective_unique':100124,
        'TR17_B_scientific_segment_GPU_seconds_including_failures':sum(x['charged_GPU_seconds'] for x in bsegs),
        'basis_limit':'includes historical interruptions; measure current recurrent path and new module before NT1 forecast',
        'TR17_A_runtime_forecast_not_applicable':True}
    budget['controller_transition'] = 'old main yields; one explicitly requested new GPT6.1Sol xhigh chat becomes sole NT1 executor'
    budget.pop('no_new_Goal_chat_agent_heartbeat_paid_cloud_final_pool_champion_or_submission',None)
    budget['no_new_Goal_agents_heartbeat_paid_cloud_final_pool_champion_or_submission'] = True
    budget['one_new_chat_explicitly_authorized'] = True
    budget['used_snapshot'] = state.get('budget_used')
    write('budget_policy.json',budget)
    inputs={}
    def add(path):
        v=bind(path);inputs[v['path']]=v;return v
    for p in protected+[ROOT/'research/autonomy/TR17_RESULTS.json',proof_path,ROOT/parent['path']/'model.pt',
            ROOT/parent['path']/'spec.json',ROOT/parent['path']/'deck.csv',base/'postflight'/base.name/'verified-archive-catalog.json',
            ROOT/parent_binding['accepted_runtime']['path']]:add(p)
    for name in ['protocol.json','arm_D0.json','arm_D1.json','budget_policy.json']:add(OLD/name)
    for cell in protocol['cells']:
        ref=cell['reference']
        for name,h in ref.get('files',{}).items():assert add(ROOT/ref['path']/name)['sha256']==h
        if ref.get('model_sha256'):assert add(ROOT/ref['path']/'model.pt')['sha256']==ref['model_sha256']
    for p in (ROOT/'ptcg_lab').glob('tr18*.py'):add(p)
    for p in (ROOT/'ptcg_lab').glob('tr17*.py'):add(p)
    write('INPUT_BINDINGS.json',{'at_utc':at,'files':list(inputs.values()),'reuse_prior_full_archive_proof':True,
        'candidate_TR18_code_NOT_accepted_NT1_runtime':True})
    assert sum(c['series_count'] for c in protocol['cells'])==24150
    a=read(OUT/'arm_D0.json');b=read(OUT/'arm_D1.json')
    diff=[k for k in a.keys()|b.keys() if a.get(k)!=b.get(k)]
    assert set(diff)=={'arm','tactical_input_mode'},diff
    assert [bind(p) for p in protected]==before
    write('VALIDATION.json',{'at_utc':at,'design_and_input_validation':'passed','runtime_acceptance':False,
        'scientific_training_started':False,'input_files_checked':len(inputs),'arm_only_differences':diff,
        'total_evaluation_BO3':24150,'baseline':939244,'per_arm_target':100000,'endpoint':1039244,
        'parent_pending':0,'inherited_recurrent_model':True,'protected_files_unchanged':True,'protected_before':before})
    files=[bind(p) for p in sorted(OUT.iterdir()) if p.is_file() and p.name not in ['PLAN_MANIFEST.json','DELIVERY_RECEIPT.json']]
    write('PLAN_MANIFEST.json',{'at_utc':at,'files':files,'scope':'immutable NT1 task inputs before controller handoff',
        'handoff_and_creation_receipts_written_after_manifest':True})
    print(json.dumps({'manifest':bind(OUT/'PLAN_MANIFEST.json'),'inputs':len(inputs),'arm_differences':diff},ensure_ascii=False))


if __name__=='__main__':main()
