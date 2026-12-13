"""Paired high-pressure factorial search with two frozen responders and values."""
from collections import Counter
from functools import partial
import json
from pathlib import Path
import sys
import time
from zipfile import ZipFile

import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.hs3_hand_reset import IncompleteGrid, score_leaves, simulate_common_grid
from ptcg_lab.hs4_branch_value import branch_input, load_branch_value, revised_values
from ptcg_lab.hs4_hand_diagnostic import selected_action, terminal_bank
from ptcg_lab.hs4_repaired_prior import regularize_posterior
from ptcg_lab.hs4_response_policy import ResponseModel, ResponsePolicy, SCHEMA
from ptcg_lab.io import append_series, atomic_json, read_json, utcnow
from scripts.hs4_diagnostic import analyze_source
from scripts.hs4_pressure_probe import load_models
from scripts.hs4_register import ref, verify
from scripts.hs4_response_fit import finalize, worker_inputs

ARMS = ('old','response','value','combo')
RESPONSES = (('old',('old','value')),('new',('response','combo')))
MODELS = ('response_model','new_responder','new_value')


def load_components(contract, roster, library):
    repair,spec,engine,predictor,old = load_models(contract,roster,library)
    meta = read_json(verify(contract['card_metadata']))
    loaded = torch.load(verify(contract['new_responder']),weights_only=True,map_location='cpu')
    if loaded['schema']!=SCHEMA or not loaded['steps'] or loaded['protocol']!=contract['responder_parent']:
        raise ValueError('Incorrect frozen high-pressure responder')
    model = ResponseModel()
    model.load_state_dict(loaded['model'],strict=True)
    new = ResponsePolicy(model,{x['cardId']:x for x in meta['cards']},{x['attackId']:x for x in meta['attacks']})
    value = load_branch_value(ROOT,contract['new_value'],contract['value_parent'])
    return repair,spec,engine,predictor,{'old':old,'new':new},value


def value_pair(engine, observation, token, actions, baseline, worlds, seeds, weights, predictor,
               responder, value, settings, check):
    grid,_ = simulate_common_grid(engine,observation,token,worlds,actions,settings['step_limit'],seeds,check,responder)
    seat = observation['current']['yourIndex']
    teacher = score_leaves(predictor,grid,seat)
    choices = [selected_action(actions,teacher,weights,baseline,settings['minimum_edge'],settings['minimum_ess'])]
    if value is not None:
        features, mask = branch_input(observation,actions,grid,teacher)
        revised = revised_values(value,features,mask,teacher)
        choices.append(selected_action(actions,revised,weights,baseline,settings['minimum_edge'],settings['minimum_ess']))
    check()
    return choices


def score_root(engine, public, token, actions, baseline, proposal, history, hand, root_key, predictor,
               protocol, check, engineering, *, repaired, responders, value):
    base = actions.index(baseline)
    status = 'missing_token' if not token else 'no_public_prior'
    out = {'choices':dict.fromkeys(('A',*ARMS),base),'selector_status':dict.fromkeys(ARMS,status),
           'selection_scores':{},'banks':{}}
    if not token or proposal is None:
        return out
    settings, limits = protocol['combo_selector'], protocol['selection_and_evaluation']
    n = settings['worlds']
    key = f'HS4-combo:{settings["world_seed"]}:{root_key}'
    worlds,seeds = proposal.bank(key,'select-public',n)
    weights,details = regularize_posterior(predictor.posterior(public,history,worlds),protocol['repair']['HS2_ess_floor'])
    for response, pair in RESPONSES:
        try:
            decisions = value_pair(engine,public,token,actions,baseline,worlds,seeds,weights,predictor,
                                   responders[response],value,settings,check)
        except IncompleteGrid:
            out['selector_status'].update(dict.fromkeys(pair,'incomplete'))
            continue
        for arm, decision in zip(pair,decisions,strict=True):
            out['choices'][arm] = decision['index']
            out['selection_scores'][arm] = decision['scores']
            out['selector_status'][arm] = 'complete'
    out['HS2_weight_diagnostics'] = details
    # No action selection runs after this point. The current real hand is offline only.
    truth = proposal.condition(hand)
    bank_specs = [('public',None)]
    if truth is not None:
        bank_specs.append(('current_hand',truth))
    candidates = sorted(set(out['choices'].values()))
    for bank, conditional in bank_specs:
        scoring, score_seeds = proposal.bank(key,'score-'+bank.replace('_','-'),n,conditional)
        if set(seeds)&set(score_seeds) or (bank=='current_hand' and any(Counter(w[4])!=Counter(hand) for w in scoring)):
            raise ValueError('Independent terminal world or hidden-hand condition differs')
        for judge,policy in responders.items():
            grid,_ = terminal_bank(engine,public,token,scoring,score_seeds,[actions[i] for i in candidates],
                                   limits['max_actions_per_terminal_branch'],limits['max_turns_per_terminal_branch'],check,
                                   responder=policy)
            out['banks'][bank+'/'+judge] = {str(i):[w['terminal_score'] for w in row] for i,row in zip(candidates,grid,strict=True)}
    out['selection_eval_rng_disjoint'] = True
    return out


def search_settings(contract):
    settings = read_json(verify(contract['base_diagnostic_protocol']))
    settings.update(repair=read_json(verify(contract['repair_protocol']))['repair'],selector_arms=ARMS,
                    combo_selector=contract['selector'])
    return settings


def main():
    torch.set_num_threads(1)
    case = read_json(Path(sys.argv[1]))['case']
    if case=='HS4_combo_source':
        from scripts.hs4_pressure_source import main as collect_fresh
        collect_fresh(case)
        return
    params,job,output,contract,roster,archives,deadline = worker_inputs('HS4_combo_holdout')
    if len(archives)!=1:
        raise ValueError('Fresh factorial holdout must use exactly the new source archive')
    manifest = read_json(verify(params['fresh_slot_manifest']))
    settings = search_settings(contract)
    if manifest['schedule']!=contract['fresh_schedule'] or len(manifest['subjects'])!=contract['holdout']['sources']:
        raise ValueError('Frozen factorial holdout source roster differs')
    fresh = read_json(verify(contract['fresh_schedule']))
    exclusions = set(read_json(verify(contract['exclusion_index']))['keys'])
    repair,spec,engine,predictor,responders,value = load_components(contract,roster,roster['linux_native'])
    journal = output/'HOLDOUT_BO3.jsonl'
    scorer = partial(score_root,responders=responders,value=value)
    shared, roots, coverage = [], 0, 0

    def check():
        if time.time()>=deadline:
            raise TimeoutError('Factorial holdout reached the hard finishing reserve')

    with ZipFile(archives[0]) as archive:
        for count, row in enumerate(manifest['subjects'],1):
            check()
            result = analyze_source([archive],row,{**roster,'policy_seed':fresh['policy_seed']},spec,engine,predictor,
                                    settings,check,False,shared,repair,exclusions,root_scorer=scorer,
                                    root_seed=contract['holdout']['root_seed'],pressure_only=True)
            append_series(journal,result)
            roots += len(result['roots'])
            coverage += sum(all(s=='complete' for s in root['selector_status'].values()) for root in result['roots'])
            if count==1 or count%4==0 or count==len(manifest['subjects']):
                atomic_json(job/'progress.json',{'at':utcnow(),'stage':'blind_pressure_factorial','sources_done':count,
                            'sources_target':len(manifest['subjects']),'sampled_roots':roots,'joint_roots':coverage,
                            'optimizer_steps':0,'formal_BO3':0})
    finalize(job,output,{'complete':True,'scheduled_sources':len(manifest['subjects']),'sampled_roots':roots,
                          'source_journal':ref(journal),'models':{m:contract[m] for m in MODELS},
                          'protocol':contract['self_ref'],'optimizer_steps':0,'formal_BO3':0})


if __name__=='__main__':
    main()
