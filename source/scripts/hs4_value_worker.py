"""Collect paired labels or score a frozen pressure branch head on blind BO3."""
from collections import Counter
from contextlib import ExitStack
from functools import partial
from itertools import combinations
from pathlib import Path
from random import Random
import sys
import time
from zipfile import ZipFile

import torch
from torch.nn import functional as F

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ptcg_lab.hs3_hand_reset import IncompleteGrid, score_leaves, simulate_common_grid
from ptcg_lab.hs4_branch_value import BranchValue, SCHEMA, branch_input, load_branch_value, revised_values
from ptcg_lab.hs4_hand_diagnostic import selected_action, terminal_bank
from ptcg_lab.hs4_repaired_prior import regularize_posterior
from ptcg_lab.io import append_series, atomic_json, read_json, utcnow
from ptcg_lab.tensor_io import atomic_torch_save
from scripts.hs4_diagnostic import analyze_source
from scripts.hs4_pressure_probe import load_models
from scripts.hs4_register import ref, verify
from scripts.hs4_response_fit import finalize, worker_inputs


def pairs(leaves):
    values = [[world['terminal_score'] for world in row] for row in leaves]
    for i, j in combinations(range(len(values)), 2):
        diff = [x-y for x,y in zip(values[i], values[j], strict=True) if x is not None and y is not None]
        yield i, j, len(diff), sum(diff)/len(diff) if diff else None


def duplicated(records, excluded=()):
    fields = ('source_SHA256','public_trajectory_SHA256')
    counts = {field:Counter(row[field] for row in records) for field in fields}
    return [row for row in records if row.get('duplicate_preexisting_source')
            or any(counts[field][row[field]] > 1 or row[field] in excluded for field in fields)]


def score_root(engine, public, token, actions, baseline, proposal, history, hand, root_key, predictor, protocol,
               check, engineering, *, repaired, responder, model, examples):
    base = actions.index(baseline)
    status = 'missing_token' if not token else 'no_public_prior'
    result = {'choices': dict.fromkeys(('A', 'old', 'new'), base), 'selector_status': dict.fromkeys(('old','new'),status),
              'banks': {}, 'ranking': {}}
    if not token or proposal is None:
        return result
    settings = protocol['selection_and_evaluation']
    n = settings['worlds_per_bank']
    key = f'HS4-value:{protocol["value_seed"]}:{root_key}'
    select_worlds, select_seeds = proposal.bank(key, 'select-public', n)
    try:
        grid, _ = simulate_common_grid(engine, public, token, select_worlds, actions, 128, select_seeds, check, responder)
    except IncompleteGrid:
        result['selector_status'] = dict.fromkeys(('old', 'new'), 'incomplete')
        return result
    weights, diag = regularize_posterior(predictor.posterior(public, history, select_worlds), protocol['repair']['HS2_ess_floor'])
    seat = public['current']['yourIndex']
    teacher = score_leaves(predictor, grid, seat)
    features, learnable = branch_input(public, actions, grid, teacher)
    revision = teacher if model is None else revised_values(model, features, learnable, teacher)
    old, new = (selected_action(actions, values, weights, baseline, .025, 3) for values in (teacher, revision))
    result.update(choices={'A': base, 'old': old['index'], 'new': new['index']},
                  selector_status=dict.fromkeys(('old','new'),'complete'), HS2_weight_diagnostics=diag,
                  selection_scores={'old': old['scores'], 'new': new['scores']})
    score_banks = []
    truth = proposal.condition(hand)
    if truth is not None:
        score_banks.append(('current_hand', *proposal.bank(key, 'score-current-hand', n, truth)))
    if model is not None:
        score_banks.append(('public', *proposal.bank(key, 'score-public', n)))
    for name, worlds, seeds in score_banks:
        if set(select_seeds) & set(seeds):
            raise ValueError('A value-selection seed was reused by terminal evaluation')
        if name == 'current_hand' and any(Counter(world[4]) != Counter(hand) for world in worlds):
            raise ValueError('Current hand differs in the offline label bank')
        leaves, _ = terminal_bank(engine, public, token, worlds, seeds, actions, settings['max_actions_per_terminal_branch'],
                                  settings['max_turns_per_terminal_branch'], check, responder=responder)
        match = list(pairs(leaves))
        result['ranking'][name] = match
        if model is None:
            usable = [(i,j,y) for i,j,count,y in match if count == n and (learnable[i] | learnable[j]).any()]
            if usable:
                indices = torch.tensor([(i,j) for i,j,_ in usable], dtype=torch.long).T.contiguous()
                examples.append((features, learnable, torch.tensor(weights), indices, torch.tensor([y for _,_,y in usable])))
        else:
            result['banks'][name] = {str(i): leaves[i] for i in sorted(set(result['choices'].values()))}
    result['selection_eval_rng_disjoint'] = True
    return result


def source_set(contract, params, phase):
    if phase == 'fit':
        return read_json(verify(contract['development_sources']))['subjects'], set()
    manifest = read_json(verify(params['fresh_slot_manifest']))
    if manifest['schedule'] != contract['fresh_schedule'] or len(manifest['subjects']) != contract['holdout']['sources']:
        raise ValueError('Independent source plan differs')
    fit = read_json(verify(params['fit_corpus']))
    if fit['fresh_holdout_reads']:
        raise ValueError('Fresh holdout was read before freezing the head')
    excluded = set(read_json(verify(contract['exclusion_index']))['keys'])
    excluded.update(row[field] for row in fit['sources'] for field in ('source_SHA256','public_trajectory_SHA256'))
    return manifest['subjects'], excluded


def collect_sources(contract, roster, archives, params, output, progress, deadline, phase):
    repair, spec, engine, predictor, responder = load_models(contract, roster, roster['linux_native'])
    settings = read_json(verify(contract['base_diagnostic_protocol']))
    settings.update(repair=read_json(verify(contract['repair_protocol']))['repair'], selector_arms=['old','new'],
                    value_seed=contract[phase]['world_seed'])
    subjects, exclusions = source_set(contract, params, phase)
    fresh = read_json(verify(contract['fresh_schedule']))
    if phase == 'holdout':
        model = load_branch_value(ROOT, params['selected_checkpoint'], contract['self_ref'])
    else:
        model = None
    examples, records, shared_a = {}, [], []
    journal = output / ('DEVELOPMENT_BO3.jsonl' if phase == 'fit' else 'HOLDOUT_BO3.jsonl')

    def check():
        if time.time() >= deadline:
            raise TimeoutError('Branch value worker reached its hard finishing reserve')

    with ExitStack() as stack:
        sources = [stack.enter_context(ZipFile(path)) for path in archives]
        for i, subject in enumerate(subjects, 1):
            check()
            items = []
            scorer = partial(score_root, responder=responder, model=model, examples=items)
            actor_seed = subject.get('actor_seed', fresh['policy_seed'])
            record = analyze_source(sources, subject, {**roster, 'policy_seed': actor_seed}, spec, engine, predictor,
                                    settings, check, False, shared_a, repair, exclusions, root_scorer=scorer,
                                    root_seed=contract[phase]['root_seed'], pressure_only=True)
            if phase == 'fit':
                for label in ('source_SHA256', 'public_trajectory_SHA256'):
                    if record[label] != subject['expected_' + label]:
                        raise ValueError('Development source hash differs from the prior sealed replay')
                examples[record['source_SHA256']] = items
            records.append(record)
            append_series(journal, record)
            if i == 1 or i % 4 == 0 or i == len(subjects):
                roots = sum(len(row['roots']) for row in records)
                progress({'stage': 'paired_terminal_value_' + phase, 'sources_done': i, 'sources_target':len(subjects),
                          'sampled_roots': roots, 'optimizer_steps': 0, 'fresh_holdout_opened': phase == 'holdout'})
    return records, examples, ref(journal), exclusions


def pair_errors(model, row):
    features, mask, weights, indices, target = row
    teacher = features[..., -1]
    values = torch.where(mask, (teacher+model(features)).clamp(0,1), teacher)
    scores = (values * (weights/weights.sum())).sum(dim=-1)
    return scores[indices[0]] - scores[indices[1]], target


@torch.inference_mode()
def evaluate_tune(model, rows):
    errors, correct = [], []
    for row in rows:
        predicted, target = pair_errors(model, row)
        errors.append(float((predicted-target).square().mean()))
        sign = target != 0
        if sign.any():
            vote = ((predicted.sign() == target.sign()).float() + .5*(predicted == 0))[sign]
            correct.append(float(vote.mean()))
    if not correct:
        raise ValueError('Tuning has no paired terminal ranking contrasts')
    return {'gap_MSE': sum(errors)/len(errors), 'rank_agreement': sum(correct)/len(correct), 'roots':len(rows)}


def fit_model(contract, records, examples, journal, output, progress, deadline):
    cfg = contract['fit']
    # Slot IDs originated in different native cohorts. Discard copies by identity across both cohorts.
    fields = ('source_SHA256','public_trajectory_SHA256')
    rejected = {row['source_SHA256'] for row in duplicated(records)}
    train, tune, bindings = [], [], []
    for row in records:
        valid = row['source_SHA256'] not in rejected
        data = examples[row['source_SHA256']] if valid else []
        bindings.append({**{field:row[field] for field in (*fields, 'series_id','replay','partition')},
                         'accepted':valid,'paired_roots':len(data),'paired_differences':sum(len(x[-1]) for x in data)})
        if data:
            (train if row['partition']=='fit' else tune).append(data)
    train_count = sum(map(len, train))
    if train_count < cfg['minimum_fit_roots'] or sum(map(len,tune)) < cfg['minimum_tune_roots']:
        raise ValueError('Insufficient distinct complete paired training or tuning roots')
    corpus = output/'CORPUS.json'
    atomic_json(corpus, {'sources':bindings,'paired_journal':journal,'fresh_holdout_reads':0})
    receipt = ref(corpus)
    torch.manual_seed(cfg['seed'])
    model = BranchValue()
    optimizer = torch.optim.AdamW(model.parameters(), lr=cfg['learning_rate'], weight_decay=.02)
    initial = evaluate_tune(model, [row for group in tune for row in group])
    checkpoints = output/'checkpoints'; checkpoints.mkdir()
    last_commit = time.monotonic()
    steps, epochs = 0, []
    for epoch in range(cfg['epochs']):
        order = list(range(len(train)))
        Random(cfg['seed']+epoch).shuffle(order)
        rows = [row for i in order for row in train[i]]
        for cursor in range(0,len(rows),cfg['batch_roots']):
            if time.time() >= deadline or time.monotonic()-last_commit > 740:
                raise TimeoutError('Branch value fit reached its time or checkpoint reserve')
            optimizer.zero_grad(set_to_none=True)
            batch = rows[cursor:cursor+cfg['batch_roots']]
            losses = []
            for row in batch:
                predicted, target = pair_errors(model, row)
                losses.append(F.smooth_l1_loss(predicted, target, beta=.2))
            loss = torch.stack(losses).mean()
            before = model.adjust.weight.detach().clone() if not steps else None
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1., error_if_nonfinite=True)
            optimizer.step()
            steps += 1
            if before is not None and torch.equal(before, model.adjust.weight):
                raise ValueError('First pairwise optimizer step did not change the head')
            if steps <= 2 or time.monotonic()-last_commit >= 240:
                point = save_value(checkpoints/f'step-{steps:05}.pt', model, optimizer, epoch, cursor+len(batch), steps,
                                   receipt, contract['self_ref'])
                last_commit = time.monotonic()
                progress({'stage':'supervised_paired_ranking','optimizer_steps':steps,'checkpoint':point,'fresh_holdout_opened':False})
        tuning = evaluate_tune(model, [row for group in tune for row in group])
        point = save_value(checkpoints/f'epoch-{epoch+1:02}.pt', model, optimizer, epoch+1, 0, steps, receipt, contract['self_ref'])
        last_commit = time.monotonic()
        epochs.append({'epoch':epoch+1,'steps':steps,'tune':tuning,'checkpoint':point})
        atomic_json(output/'TUNING.json', {'zero_residual':initial,'epochs':epochs})
    best = min(epochs,key=lambda row:(row['tune']['gap_MSE'], -row['tune']['rank_agreement'], row['epoch']))
    reloaded = load_branch_value(ROOT, best['checkpoint'], contract['self_ref'])
    opt = torch.optim.AdamW(reloaded.parameters(),lr=cfg['learning_rate'])
    opt.load_state_dict(torch.load(verify(best['checkpoint']),weights_only=True,map_location='cpu')['optimizer'])
    if not opt.state or evaluate_tune(reloaded,[row for group in tune for row in group]) != best['tune']:
        raise ValueError('Cold loading did not exactly reproduce the selected head and tuning result')
    return {'complete':True,'optimizer_steps':steps,'selected':best,'initial_tune':initial,'fit_roots':train_count,
            'fit_BO3_with_pairs':len(train),'tune_BO3_with_pairs':len(tune),'corpus':receipt,
            'fit_pairs':sum(len(row[-1]) for group in train for row in group),'cold_reload_exact':True,'fresh_holdout_reads':0}


def save_value(path, model, optimizer, epoch, cursor, steps, corpus, protocol):
    atomic_torch_save(path, {'schema':SCHEMA,'model':model.state_dict(),'optimizer':optimizer.state_dict(),'epoch':epoch,
                            'cursor':cursor,'steps':steps,'rng':torch.get_rng_state(),'corpus':corpus,'protocol':protocol}, replace=False)
    return ref(path)


def main():
    torch.set_num_threads(1)
    case = read_json(Path(sys.argv[1]))['case']
    if case == 'HS4_value_source':
        from scripts.hs4_pressure_source import main as collect_fresh
        collect_fresh(case)
        return
    phase = {'HS4_value_fit':'fit','HS4_value_holdout':'holdout'}[case]
    params, job, output, contract, roster, archives, deadline = worker_inputs(case)

    def progress(row):
        atomic_json(job/'progress.json', {'at':utcnow(), **row})

    records, examples, journal, prior = collect_sources(contract, roster, archives, params, output, progress, deadline, phase)
    if phase == 'fit':
        result = fit_model(contract,records,examples,journal,output,progress,deadline)
    else:
        dropped = sorted(row['series_id'] for row in duplicated(records,prior))
        result = {'complete':True,'scheduled_sources':len(records),'eligible_sources':len(records)-len(dropped),'excluded':dropped,
                  'source_journal':journal,'protocol':contract['self_ref'],'model':params['selected_checkpoint'],
                  'new_optimizer_steps':0,'new_formal_BO3':0}
    finalize(job,output,result)


if __name__ == '__main__':
    main()
