"""Bind the four actual fixed endpoints to the predeclared4400 BO3 panel."""
from pathlib import Path
import copy, sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ptcg_lab.io import read_json, atomic_json, sha256, utcnow
from scripts.prepare_PB1_main_stage import register
from scripts.prepare_PB1_auxiliary_stage import freeze_spec, ref


def checked(reference):
    path = ROOT/reference['path']
    if sha256(path) != reference['sha256']:
        raise ValueError('Frozen actual evidence changed')
    return read_json(path)


def main():
    sp = ROOT/'research/autonomy/state.json'
    state = read_json(sp)
    ph = state['forward_phases']['PB1']
    if state.get('active_run_id') or state.get('active_job'):
        raise ValueError('All scientific work must be terminal')
    protocol = checked(ph['main_science_protocol'])
    panel = checked(protocol['native_panel'])
    models = {'parent': freeze_spec(read_json(ROOT/'agents/learned/pb1-native-candidate-da197928-v2/spec.json'))}
    sources = {}
    for role in ['BC', 'C', 'D']:
        arm = ph['arms'][role]
        seal = checked(arm['latest_state_seal'])
        if not arm.get('training_finished') or not seal['complete'] or seal['learning_role'] != role or seal['engineering_only']:
            raise ValueError('Each actual frozen endpoint needs a complete same-role scientific seal')
        if role == 'BC' and seal['actual_complete_training_BO3'] != protocol['BC_stop_points']['BC'][-1]:
            raise ValueError('Use the full one-pass BC endpoint only')
        if role != 'BC' and seal['actual_effective_unique'] < protocol['PPO_effective_unique_decisions_per_arm']:
            raise ValueError('No shortened scientific PPO arm')
        exported = arm['exported_endpoint']
        spec = checked(exported['spec'])
        if sha256(ROOT/exported['model']['path']) != exported['model']['sha256'] or spec['model_sha256'] != exported['model']['sha256']:
            raise ValueError('Actual original actor bytes changed')
        models[role] = freeze_spec(spec)
        sources[role] = arm['latest_state_seal']
    if len({spec['exact_deck_sha256'] for spec in models.values()}) != 1:
        raise ValueError('All four actual variants must use the same selected60-card deck')
    opponents = {row['policy']['id']: row for row in panel['opponents']}
    case = 'final_independent'
    definition = protocol['evaluation_cases'][case]
    cells = []
    for row in definition['fixed_cells']:
        opponent = opponents[row['opponent_id']]
        cells.append({**row, 'candidate': copy.deepcopy(models[row['candidate_id']]),
            'reference': opponent['policy'], 'archetype': opponent['policy']['archetype'],
            'overlaps_PPO_training_opponents': opponent['overlaps_PPO_training_opponents']})
    if (sum(row['series_count'] for row in cells) != definition['BO3'] or definition['BO3'] != 4400
            or any(sum(row['series_count'] for row in cells if row['candidate_id'] == role) != 1100 for role in models)):
        raise ValueError('Original fixed equal panel counts changed')
    config = read_json(ROOT/'configs/pb1-auxiliary-before-evaluation-001.json')
    analysis = checked(protocol['final_analysis_protocol'])
    if analysis['frozen_cell_definitions'] != definition['fixed_cells'] or analysis['evaluation_case'] != case:
        raise ValueError('Original before-outcome analysis and concrete panel differ')
    config.update(PB1_science_protocol=ph['main_science_protocol'], PB1_evaluation_case=case,
        PB1_frozen_analysis_protocol=protocol['final_analysis_protocol'],
        policy_seed=protocol['evaluation_policy_seeds'][case], series_count=definition['BO3'], matchups=cells,
        primary_change='Four fixed actual endpoints, identical frozen eight policy/deck opponents, balanced seats; primary heldoutD-C and full original results retained')
    folder = ROOT/'research/autonomy/activations/PB1-public-replay-20261109/final-four-model-seal'
    folder.mkdir(exist_ok=False)
    mp = folder/'FOUR_FIXED_MODELS_SEALED.json'
    atomic_json(mp, {'at': utcnow(), 'models': models, 'original_scientific_source_seals': sources,
        'parent_model_sha256': models['parent']['model_sha256'], 'frozen_protocol': ph['main_science_protocol'],
        'no_test_replay_actions_opened': not ph.get('offline_test_semantic_inspection_started'),
        'no_checkpoint_selection': True, 'all_four_actual_models_frozen_before_any_test_opening': True})
    cp = ROOT/'configs/pb1-final-independent-evaluation-001.json'
    config['PB1_four_fixed_models'] = ref(mp)
    register(cp, config)
    from ptcg_lab.pb1_scope import validate_stage
    validate_stage(ROOT, config, read_json(ROOT/'research/autonomy/policy.json'), state, True, False)
    ph['four_fixed_models_sealed'] = ref(mp)
    ph['last_prepared_config'] = ref(cp)
    ph['status'] = 'evaluation'
    state.update(updated_at=utcnow(), last_completed_action='All four actual fixed models sealed and original4400 BO3 evaluation registered')
    atomic_json(sp, state)
    print({'config': ref(cp), 'four_fixed_models': ref(mp), 'BO3': 4400, 'test_rows_opened': False})


if __name__ == '__main__':
    main()
