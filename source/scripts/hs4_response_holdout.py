"""One blind component holdout, paired by original state and simulation world."""
from collections import Counter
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
from ptcg_lab.hs3_hand_reset import IncompleteGrid, paired_native_engine, score_leaves, simulate_common_grid
from ptcg_lab.hs4_hand_diagnostic import selected_action, terminal_bank
from ptcg_lab.hs4_repaired_prior import PublicDeckPrior, regularize_posterior
from ptcg_lab.hs4_response_policy import ResponseModel, ResponsePolicy, SCHEMA
from ptcg_lab.io import append_series, atomic_json, read_json, utcnow
from scripts.hs4_diagnostic import analyze_source
from scripts.hs4_register import ref, verify
from scripts.hs4_response_fit import finalize, worker_inputs


def score_pair(engine, public, token, actions, baseline, proposal, history, hand, root_key, predictor,
               protocol, check, engineering, *, repaired, responder, baseline_responder=None):
    n = protocol['selection_and_evaluation']['worlds_per_bank']
    base = actions.index(baseline)
    choices = dict.fromkeys(('A', 'old', 'new'), base)
    statuses = dict.fromkeys(('old', 'new'), 'missing_token' if not token else 'no_public_prior')
    result = {'choices': choices, 'selector_status': statuses, 'banks': {}, 'calibration': {}}
    if not token or proposal is None:
        return result
    key = f'HS4-response:{protocol["response_seed"]}:{root_key}'
    select_worlds, select_seeds = proposal.bank(key, 'select-public', n)
    public_worlds, public_seeds = proposal.bank(key, 'score-public', n)
    if set(select_seeds) & set(public_seeds):
        raise ValueError('Selection and holdout scoring seeds intersect')
    weights, diagnostics = regularize_posterior(predictor.posterior(public, history, select_worlds),
                                                 protocol['repair']['HS2_ess_floor'])
    result['HS2_weight_diagnostics'] = diagnostics
    variants = (('old', baseline_responder), ('new', responder))
    for label, policy in variants:
        try:
            leaves, _ = simulate_common_grid(engine, public, token, select_worlds, actions, 128, select_seeds, check, policy)
        except IncompleteGrid:
            statuses[label] = 'incomplete'
            continue
        score = score_leaves(predictor, leaves, public['current']['yourIndex'])
        choices[label] = selected_action(actions, score, weights, baseline, .025, 3)['index']
        statuses[label] = 'complete'
    current = proposal.condition(hand)
    banks = {'public': (public_worlds, public_seeds)}
    if current is not None:
        truth_worlds, truth_seeds = proposal.bank(key, 'score-current-hand', n, current)
        if any(Counter(world[4]) != Counter(hand) for world in truth_worlds):
            raise ValueError('Oracle score-world current hand differs')
        banks['current_hand'] = (truth_worlds, truth_seeds)
    evaluation = protocol['selection_and_evaluation']
    selected = sorted(set(choices.values()))
    for bank, (worlds, seeds) in banks.items():
        forecasts = {}
        for label, policy in variants:
            leaves, _ = terminal_bank(engine, public, token, worlds, seeds, [baseline], 128, 2, check, responder=policy)
            forecasts[label] = [entry['opp_prizes_collected'] for entry in leaves[0]]
        result['calibration'][bank] = forecasts
        leaves, _ = terminal_bank(engine, public, token, worlds, seeds, [actions[i] for i in selected],
            evaluation['max_actions_per_terminal_branch'], evaluation['max_turns_per_terminal_branch'], check, responder=responder)
        result['banks'][bank] = {str(i): row for i, row in zip(selected, leaves, strict=True)}
    result['selection_eval_rng_disjoint'] = True
    return result


def main(case='HS4_response_holdout'):
    torch.set_num_threads(1)
    params, job, output, contract, roster, archives, deadline = worker_inputs(case)
    pressure = case == 'HS4_pressure_holdout'
    corpus = read_json(verify(params['trained_corpus']))
    if corpus['component_holdout_reads']:
        raise ValueError('The component holdout was read during fitting')
    endpoint = torch.load(verify(params['selected_checkpoint']), map_location='cpu', weights_only=True)
    if endpoint['schema'] != SCHEMA or endpoint['protocol'] != contract['self_ref'] or not endpoint['steps']:
        raise ValueError('The frozen positive response fit endpoint differs')
    model = ResponseModel()
    model.load_state_dict(endpoint['model'], strict=True)
    engine = paired_native_engine(verify(roster['linux_native']).resolve())
    predictor = load(verify(roster['HS2_predictor']))
    meta = read_json(verify(contract['card_metadata']))
    cards, attacks = {c['cardId']: c for c in meta['cards']}, {a['attackId']: a for a in meta['attacks']}
    responder = ResponsePolicy(model, cards, attacks)
    baseline_responder = None
    if pressure:
        old = torch.load(verify(contract['response_model']), map_location='cpu', weights_only=True)
        if old['schema'] != SCHEMA or not old['steps']:
            raise ValueError('Frozen original responder checkpoint differs')
        original_model = ResponseModel()
        original_model.load_state_dict(old['model'], strict=True)
        baseline_responder = ResponsePolicy(original_model, cards, attacks)
    spec = read_json(verify(roster['HS3_search_schedule']))['policies']['C']
    original = read_json(verify(contract['base_diagnostic_protocol']))
    original.update(repair=read_json(verify(contract['repair_protocol']))['repair'], selector_arms=['old', 'new'],
                    response_seed=contract['holdout']['data_seed'])
    repair = PublicDeckPrior(meta['cards'], spec['opponent_deck_priors'], original['repair']['compatible_prior_completion_mass'],
                             original['repair']['catalog_mass'])
    if pressure:
        fresh = read_json(verify(params['fresh_slot_manifest']))
        if fresh['schedule'] != contract['fresh_schedule']:
            raise ValueError('Fresh source slots are not from the frozen pressure schedule')
        schedule = read_json(verify(contract['fresh_schedule']))
        roster.update(A=schedule['A'], policy_seed=schedule['policy_seed'])
        expected = fresh['subjects']
    else:
        expected = read_json(verify(contract['component_sources']))['validation']
    if len(expected) != contract['holdout']['sources'] or (not pressure and
            {row['series_id'] for row in expected} & {row['series_id'] for row in corpus['sources']}):
        raise ValueError('Holdout source identities overlap fit or tuning')
    prior = set(read_json(verify(contract['exclusion_index']))['keys'])
    prior.update(row[k] for row in corpus['sources'] for k in ('source_SHA256', 'public_trajectory_SHA256'))
    if pressure:
        prior_corpus = read_json(verify(contract['original_fit_corpus']))
        prior.update(row[k] for row in prior_corpus['sources'] for k in ('source_SHA256', 'public_trajectory_SHA256'))
    records = []
    journal = output / 'HOLDOUT_BO3.jsonl'
    shared_a = []
    scorer = partial(score_pair, responder=responder, baseline_responder=baseline_responder)

    def check():
        if time.time() >= deadline:
            raise TimeoutError('Holdout reached its hard finishing reserve')

    with ExitStack() as stack:
        sources = [stack.enter_context(ZipFile(path)) for path in archives]
        for row in expected:
            check()
            record = analyze_source(sources, row, roster, spec, engine, predictor, original, check, False, shared_a,
                                    repair, prior, root_scorer=scorer, factual_labels=True,
                                    root_seed=contract['holdout']['data_seed'], pressure_only=pressure)
            append_series(journal, record)
            records.append(record)
            atomic_json(job / 'progress.json', {'at': utcnow(), 'stage': 'blind_paired_holdout', 'sources_done': len(records),
                'sources_target': len(expected), 'sampled_roots': sum(len(item['roots']) for item in records),
                'joint_roots': sum(all(status == 'complete' for status in root['selector_status'].values())
                                   for item in records for root in item['roots']),
                'new_optimizer_steps': 0, 'selected_fit_steps': endpoint['steps']})
    result = {'complete': True, 'scheduled_sources': len(records), 'sampled_roots': sum(len(row['roots']) for row in records),
              'source_journal': ref(journal), 'protocol': contract['self_ref'], 'model': params['selected_checkpoint'],
              'new_optimizer_steps': 0, 'new_formal_BO3': 0}
    finalize(job, output, result)


if __name__ == '__main__':
    main()
