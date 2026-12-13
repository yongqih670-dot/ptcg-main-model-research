"""Verify the trained response endpoint on two previously opened native fixtures."""
from contextlib import ExitStack
from functools import partial
from pathlib import Path
import sys
import time
from zipfile import ZipFile

import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ptcg_lab.hs2_predictor import load
from ptcg_lab.hs3_hand_reset import paired_native_engine
from ptcg_lab.hs4_repaired_prior import PublicDeckPrior
from ptcg_lab.hs4_response_policy import ResponsePolicy, ResponseModel
from ptcg_lab.io import read_json, atomic_json, utcnow
from scripts.hs4_register import AUTONOMY, ref, verify
from scripts.hs4_diagnostic import analyze_source
from scripts.hs4_response_holdout import score_pair


def main():
    begun = time.monotonic()
    torch.set_num_threads(1)
    phase = read_json(AUTONOMY / 'state.json')['forward_phases']['HS4']['response']
    contract_path = verify(phase['protocol'])
    contract = read_json(contract_path)
    roster = read_json(verify(contract['source_roster']))
    base = read_json(verify(contract['base_diagnostic_protocol']))
    base.update(repair=read_json(verify(contract['repair_protocol']))['repair'], selector_arms=['old', 'new'],
                response_seed=contract['holdout']['data_seed'])
    spec = read_json(verify(roster['HS3_search_schedule']))['policies']['C']
    metadata = read_json(verify(contract['card_metadata']))
    repair = PublicDeckPrior(metadata['cards'], spec['opponent_deck_priors'], base['repair']['compatible_prior_completion_mass'],
                             base['repair']['catalog_mass'])
    predictor = load(verify(roster['HS2_predictor']))
    native = paired_native_engine(verify(roster['windows_native']).resolve())
    model = ResponseModel()
    selected = read_json(verify(phase['fit_metrics']))['selected']['checkpoint']
    model.load_state_dict(torch.load(verify(selected), weights_only=True, map_location='cpu')['model'])
    responder = ResponsePolicy(model, {x['cardId']: x for x in metadata['cards']}, {x['attackId']: x for x in metadata['attacks']})
    scorer = partial(score_pair, responder=responder)
    with ExitStack() as stack:
        archives = [stack.enter_context(ZipFile(ROOT / item['path'])) for item in roster['source_archives']]
        cases = [analyze_source(archives, row, roster, spec, native, predictor, base, lambda: None, False, [],
                                repair, root_scorer=scorer, factual_labels=True, root_seed=contract['holdout']['data_seed'])
                 for row in roster['groups']['engineering'][:2]]
    roots = [root for row in cases for root in row['roots']]
    if not roots or any(not root['selection_eval_rng_disjoint'] or set(root['selector_status'].values()) != {'complete'}
                         or set(root['calibration']) != {'public', 'current_hand'}
                         or any(len(values) != 8 or None in values for bank in root['calibration'].values() for values in bank.values())
                         for root in roots):
        raise ValueError('Native response fixture did not preserve paired action and forecast coverage')
    changed = sum(root['calibration']['current_hand']['old'] != root['calibration']['current_hand']['new'] for root in roots)
    if not changed:
        raise ValueError('Trained opponent choice did not change any of the fixture forecasts')
    report = {'at': utcnow(), 'fixture_sources': len(cases), 'roots': len(roots), 'changed_factual_forecasts': changed,
              'original_A_parity_calls': sum(row['parity_calls'] for row in cases), 'selected_model': selected,
              'runtime': [ref(ROOT / name) for name in ('ptcg_lab/hs4_response_policy.py', 'scripts/hs4_response_holdout.py',
                 'scripts/hs4_diagnostic.py', 'ptcg_lab/hs4_hand_diagnostic.py', 'ptcg_lab/hs3_hand_reset.py',
                 'ptcg_lab/opponent_hand_search.py', 'scripts/hs4_response_report.py')],
              'holdout_sources_opened': 0, 'CPU_seconds': time.monotonic() - begun, 'fixture_details': cases}
    atomic_json(contract_path.with_name('NATIVE_RESPONSE_ACCEPTANCE.json'), report)
    print({key: report[key] for key in ('roots', 'changed_factual_forecasts', 'CPU_seconds')})


if __name__ == '__main__':
    main()
