"""Audit the fitted pressure responder on previously opened paired fixtures."""
from contextlib import ExitStack
from functools import partial
from pathlib import Path
import sys
import time
from zipfile import ZipFile

import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ptcg_lab.hs4_response_policy import ResponseModel, ResponsePolicy
from ptcg_lab.io import atomic_json, read_json, utcnow
from scripts.hs4_diagnostic import analyze_source
from scripts.hs4_pressure_probe import load_models
from scripts.hs4_register import AUTONOMY, ref, verify
from scripts.hs4_response_dispatch import PRESSURE
from scripts.hs4_response_holdout import score_pair


def main():
    started = time.monotonic()
    torch.set_num_threads(1)
    state = read_json(AUTONOMY/'state.json')
    phase = state['forward_phases']['HS4']['pressure']
    if state['active_job'] or phase['status'] != 'pfit_archived':
        raise ValueError('Pressure fit must be sealed before the native difference check')
    original = read_json(verify(phase['protocol']))
    contract = read_json(verify(phase['forward_contract']))
    roster = read_json(verify(original['source_roster']))
    repair, spec, engine, predictor, old = load_models(original, roster, roster['windows_native'])
    fit = read_json(verify(phase['pfit_metrics']))
    selected = fit['selected']['checkpoint']
    checkpoint = torch.load(verify(selected), weights_only=True, map_location='cpu')
    if not fit['pressure_only'] or not fit['cold_reload_exact_tuning'] or checkpoint['protocol'] != phase['forward_contract']:
        raise ValueError('Pressure fit endpoint is incompatible')
    model = ResponseModel()
    model.load_state_dict(checkpoint['model'], strict=True)
    new = ResponsePolicy(model, old.cards, old.attacks)
    scoring = read_json(verify(contract['base_diagnostic_protocol']))
    scoring.update(repair=read_json(verify(contract['repair_protocol']))['repair'], selector_arms=['old','new'],
                   response_seed=contract['holdout']['data_seed'])
    scorer = partial(score_pair, responder=new, baseline_responder=old)
    items = read_json(verify(original['development_cohort']))['sources'][:3]
    with ExitStack() as stack:
        archives = [stack.enter_context(ZipFile(ROOT/item['path'])) for item in roster['source_archives']]
        same_A = []
        fixtures = [analyze_source(archives, item, roster, spec, engine, predictor, scoring, lambda: None,
                    False, same_A, repair, root_scorer=scorer, factual_labels=True,
                    root_seed=contract['holdout']['data_seed'], pressure_only=True) for item in items]
    roots = [root for row in fixtures for root in row['roots']]
    if not roots or any(not root.get('selection_eval_rng_disjoint') or
                       'current_hand' not in root.get('calibration', {}) for root in roots):
        raise ValueError('Pressure native difference check lacks jointly simulated fixtures')
    changed = sum(root['calibration']['current_hand']['old'] != root['calibration']['current_hand']['new'] for root in roots)
    result = {'at': utcnow(), 'selected_model': selected, 'fixture_BO3': len(fixtures), 'roots': len(roots),
              'changed_prize_forecasts': changed, 'same_A_parity_calls': sum(row['parity_calls'] for row in fixtures),
              'holdout_sources_opened': 0, 'CPU_seconds': time.monotonic()-started,
              'runtime': [ref(ROOT/name) for name in ('scripts/hs4_pressure_holdout.py','scripts/hs4_response_holdout.py',
                'scripts/hs4_diagnostic.py','scripts/hs4_response_report.py','ptcg_lab/hs4_response_policy.py',
                'ptcg_lab/hs3_hand_reset.py','ptcg_lab/hs4_hand_diagnostic.py')], 'fixtures': fixtures}
    atomic_json(PRESSURE/'NATIVE_FIT_ACCEPTANCE.json', result)
    print({k:result[k] for k in ('roots','changed_prize_forecasts','same_A_parity_calls','CPU_seconds')})


if __name__ == '__main__':
    main()
