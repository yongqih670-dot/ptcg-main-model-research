"""Freeze concrete multi-deck opponents and register the original C-only GPU cut."""
from pathlib import Path
import copy
import hashlib
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ptcg_lab.io import atomic_json, read_json, sha256, utcnow
from scripts.prepare_PB1_auxiliary_stage import freeze_spec, ref


def main():
    state_path = ROOT / 'research/autonomy/state.json'
    state = read_json(state_path)
    if state.get('active_run_id') or state.get('active_job'):
        raise ValueError('Only the idle sole controller may freeze the next engineering input')
    phase = state['forward_phases']['PB1']
    if len(phase['engineering_run_ids']) != 9:
        raise ValueError('This is the tenth engineering raw, not an unbounded retry')
    arm = phase['arms']['OPPONENT_BC']
    if not arm.get('training_finished'):
        raise ValueError('Use only the real fixed102 auxiliary scientific endpoint')
    after_runs = [r for r in phase['evaluation_run_ids']
                  if read_json(ROOT/'runs'/r/'config.json').get('PB1_evaluation_case') == 'auxiliary_after']
    if len(after_runs) != 1:
        raise ValueError('The frozen auxiliary after panel must have exactly one actual run')
    after = read_json(ROOT/'runs'/after_runs[0]/'metrics.json')
    if not after['complete'] or not after['all_recorded_BO3_reliable'] or after['series_count'] != 60:
        raise ValueError('All fixed60 actual auxiliary BO3 must be reliable; no win-rate selection gate')
    runtime = phase['current_runtime_candidate']
    if not runtime['path'].endswith('PB1-runtime-candidate-009.json'):
        raise ValueError('The separately evidenced PPO-only namespace repair is required first')
    from ptcg_lab.pb1_framework import validate_manifest_local
    validate_manifest_local(ROOT, {'framework_v3_manifest': runtime})
    folder = ROOT/'research/autonomy/activations/PB1-public-replay-20261109/C-multi-deck-engineering-20261110'
    folder.mkdir(exist_ok=False)
    (folder/'state.before.bin').write_bytes(state_path.read_bytes())
    native = read_json(ROOT/'configs/pb1-cpu-native-deck-probe-002.json')
    rules = {cell['reference']['id']: cell['reference'] for cell in native['matchups']}
    parent = freeze_spec(read_json(ROOT/'agents/learned/pb1-native-candidate-da197928-v2/spec.json'))
    parent.update(id='PB1-frozen-parent-dragapult', archetype='dragapult', weight=.25)
    auxiliary = freeze_spec(read_json(ROOT/arm['exported_endpoint']['spec']['path']))
    auxiliary.update(id='PB1-frozen-auxiliary-kangaskhan', archetype='kangaskhan', weight=.20)
    dhelmise = freeze_spec(rules['pb1-dhelmise-rule'])
    dhelmise.update(archetype='dhelmise', weight=.20)
    archaludon = freeze_spec(rules['archaludon'])
    archaludon.update(archetype='metal_tank', weight=.20)
    alakazam = freeze_spec(rules['alakazam'])
    alakazam.update(archetype='psychic_counters', weight=.15)
    opponents = [parent, dhelmise, auxiliary, archaludon, alakazam]
    if len({s['archetype'] for s in opponents}) != 5 or abs(sum(s['weight'] for s in opponents)-1)>1e-9:
        raise ValueError('Five concrete distinct archetypes and fixed normalized weights required')
    panel_path = folder/'FROZEN_PPO_OPPONENTS.json'
    atomic_json(panel_path, {'at': utcnow(), 'opponents': opponents,
        'policy_plus_exact_sixty_card_deck_not_archetype_label_only': True,
        'same_C_and_D_distribution': True, 'no_historical_or_latest_learner_sampling': True,
        'auxiliary_actual_scientific_seal': arm['latest_state_seal'],
        'weights_fixed_before_C_engineering_and_main_BC': True,
        'weight_basis': 'Concrete mirror and four available native-verified distinct archetypes; fixed bounded coverage, not fitted to candidate wins',
        'coverage_limit': 'Metal coverage uses the reviewed Archaludon policy/deck; it does not reproduce public Excadrill/MegaScizor lists. No ladder-representative weighting claim.',
        'held_out_of_PPO_planned': ['lucario-public-rule', 'stock-grass-public-PPO', 'original-full-B-kangaskhan-policy']})
    template = read_json(ROOT/'research/autonomy/activations/PB1-public-replay-20261109/training-joint-supervised-engineering-002.json')
    training = copy.deepcopy(template)
    for name in ['bc','supervised_dataset_manifest','BC_stop_after_training_BO3','BC_validation_episode_ids','BC_profiled_maximum_batch_seconds']:
        training.pop(name, None)
    training.update(PB1_arm='C', seed=2026110901, target_decisions=1024,
                    PB1_native_acceptance=True, PB1_engineering_case='cut')
    training['ppo']['rollout_complete_learner_decisions'] = 128
    training['league']['fixed_opponents'] = opponents
    training_path = folder/'training-C-native-positive-cut.json'
    atomic_json(training_path, training)
    config = read_json(ROOT/'configs/pb1-joint-supervised-gpu-acceptance-005.json')
    for name in ['PB1_supervised_dataset_local','PB1_supervised_source_map','PB1_input_capsule',
                 'PB1_combined_supervised_procedure_acceptance','PB1_failed_archive_transport_reuse_only',
                 'prelaunch_metadata_transport_revision']:
        config.pop(name, None)
    config.update(PB1_arm='C', PB1_learning_role='C', PB1_role='engineering', engineering_only=True,
        target_decisions=1024, training_wall_seconds=1800, framework_v3_manifest=runtime,
        training_config_template=training_path.relative_to(ROOT).as_posix(), training_config_template_sha256=sha256(training_path),
        PB1_fork_input=phase['arms']['C']['initial_CPU_origin'], PB1_opponent_panel=ref(panel_path),
        PB1_engineering_case='cut', PB1_native_adapter_comparison=False,
        local_archive_sources=[], inline_archive_postflight=True,
        TR17_lineage_parent_run_id='20261109T193641Z_pb1-cpu-original-parent-001_024997',
        primary_change='Disposable C native whole-BO3 PPO positive cut from ORIGINAL C zero fork against the fixed concrete five-policy/deck panel',
        success_criteria='Actual native complete-game input, fixed-weight selection, frozen1e-4 full parity, real PPO step/full BPTT, two exact cold states and warm/cold next-step5e-6, original full ACKs; zero scientific credit')
    config_path = ROOT/'configs/pb1-C-native-PPO-acceptance-001.json'
    if config_path.exists():
        raise FileExistsError('The C engineering config is immutable')
    atomic_json(config_path, config)
    registry_path = ROOT/'research/autonomy/PB1-approved-configurations.json'
    registry = read_json(registry_path)
    digest = hashlib.sha256(json.dumps(config, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    registry['configs'][digest] = {**ref(config_path), 'role': 'engineering',
                                  'registered_C_native_positive_cut': True}
    atomic_json(registry_path, registry)
    phase['frozen_PPO_opponents'] = ref(panel_path)
    phase['last_prepared_config'] = ref(config_path)
    phase['scientific_training_admitted'] = False
    phase['PPO_acceptance_complete'] = False
    state.update(updated_at=utcnow(), last_completed_action='Fixed five actual policy/deck opponents and original C positive-cut engineering input registered; C/D science remains held')
    atomic_json(state_path, state)
    print({'config': ref(config_path), 'panel': ref(panel_path), 'engineering_rollout_only': 128,
           'science_rollout_unchanged': 8192, 'science_volume_not_yet_frozen': True})


if __name__ == '__main__':
    main()
