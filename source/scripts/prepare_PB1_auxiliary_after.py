"""Register the previously frozen auxiliary after panel from its actual endpoint."""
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
    if state.get('active_job') or state.get('active_run_id'):
        raise ValueError('The original auxiliary scientific job must be terminal first')
    phase = state['forward_phases']['PB1']
    arm = phase['arms']['OPPONENT_BC']
    if not arm.get('training_finished'):
        raise ValueError('Only the fixed full-pass scientific endpoint is eligible')
    seal_ref = arm['latest_state_seal']
    if sha256(ROOT / seal_ref['path']) != seal_ref['sha256']:
        raise ValueError('Scientific endpoint seal changed')
    seal = read_json(ROOT / seal_ref['path'])
    if (not seal['complete'] or seal['engineering_only'] or seal['learning_role'] != 'OPPONENT_BC'
            or seal['actual_complete_training_BO3'] != 102 or seal['PPO_effective_unique_credit'] != 0):
        raise ValueError('The original fixed102 endpoint is required')
    original_path = ROOT / 'configs/pb1-auxiliary-before-evaluation-001.json'
    original = read_json(original_path)
    if original['PB1_science_protocol'] != phase['frozen_science_protocol']:
        raise ValueError('The auxiliary before/after protocol must remain frozen')
    protocol_ref = phase['frozen_science_protocol']
    if sha256(ROOT / protocol_ref['path']) != protocol_ref['sha256']:
        raise ValueError('The frozen protocol changed')
    protocol = read_json(ROOT / protocol_ref['path'])
    if protocol['evaluation_cases']['auxiliary_after']['BO3'] != 60:
        raise ValueError('The fixed after-panel sample count changed')
    export = seal['export']
    if sha256(ROOT / export['spec']['path']) != export['spec']['sha256']:
        raise ValueError('The actual scientific endpoint spec changed')
    endpoint = freeze_spec(read_json(ROOT / export['spec']['path']))
    if sha256(ROOT / endpoint['path'] / 'model.pt') != seal['exported_model_sha256']:
        raise ValueError('Only actual full-pass auxiliary model bytes are eligible')
    result = copy.deepcopy(original)
    result.update(PB1_evaluation_case='auxiliary_after',
                  TR17_lineage_parent_run_id=arm['latest_scientific_source'],
                  primary_change='Frozen after102-BO3 auxiliary endpoint on the identical three policy/deck opponents and physical seat allocation',
                  PB1_actual_supervised_endpoint=seal_ref,
                  PB1_before_panel_config=ref(original_path))
    for cell, before in zip(result['matchups'], original['matchups']):
        if (cell['series_count'] != 20 or cell['reference'] != before['reference']
                or cell['candidate']['exact_deck_sha256'] != endpoint['exact_deck_sha256']):
            raise ValueError('Opponent policy, own exact deck or fixed sample count changed')
        cell.update(candidate=copy.deepcopy(endpoint), candidate_id='OPPONENT_BC_after',
                    cell_id='OPPONENT_BC_after__' + cell['opponent_id'])
    path = ROOT / 'configs/pb1-auxiliary-after-evaluation-001.json'
    if path.exists():
        raise FileExistsError('The registered after-panel config is immutable')
    atomic_json(path, result)
    registry_path = ROOT / 'research/autonomy/PB1-approved-configurations.json'
    registry = read_json(registry_path)
    digest = hashlib.sha256(json.dumps(result, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    registry['configs'][digest] = {**ref(path), 'role': 'evaluation', 'staged_auxiliary_only': True}
    atomic_json(registry_path, registry)
    phase['auxiliary_after_registered_config'] = ref(path)
    state.update(updated_at=utcnow(), last_completed_action='Fixed auxiliary after60 panel registered from the actual complete scientific endpoint')
    atomic_json(state_path, state)
    print({'config': ref(path), 'BO3': 60, 'same_opponents_and_seats': True, 'actual_endpoint': seal_ref})


if __name__ == '__main__':
    main()
