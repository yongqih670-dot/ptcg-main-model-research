"""Train and retain a compact opponent responder from disjoint source BO3s."""
from collections import defaultdict
from contextlib import ExitStack
import json
import os
from pathlib import Path
import random
import sys
import time
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ptcg_lab.agents import validate_action
from ptcg_lab.hs1_replay_labels import canonical_sha
from ptcg_lab.hs1_search_agent import public_branch
from ptcg_lab.hs4_response_policy import SCHEMA, ResponseModel, ResponsePolicy, append_stop, features, loss_and_accuracy
from ptcg_lab.io import atomic_json, read_json, utcnow
from ptcg_lab.replay_data import actor_observation
from ptcg_lab.server_workspace import inside, owned_root
from scripts.hs4_diagnostic import source_episode
from scripts.hs4_diagnostic_worker import verified_source
from scripts.hs4_register import priority, ref, verify


def replay_examples(replay, seat, cards, attacks, pressure_only=False):
    if replay['statuses'] != ['DONE', 'DONE'] or replay['configuration']['version'] != 2 or replay['configuration']['bo'] != 3:
        raise ValueError('Expected a complete official BO3 archive member')
    trajectory, examples, pressure_turns = [], [], {}
    for step, pair in enumerate(replay['steps'][:-1]):
        for acting, item in enumerate(pair):
            if item['status'] != 'ACTIVE':
                continue
            observation = item['observation']
            select = observation.get('select')
            if select is None:
                continue
            action = replay['steps'][step+1][acting]['action']
            action = action['action'] if isinstance(action, dict) else action
            validate_action(observation, action)
            public = actor_observation(observation)
            pos = public['current']
            if pos['yourIndex'] != acting or any(pos['players'][1-acting].get('hand') or ()):
                raise ValueError('Training observation is not the acting seat’s own view')
            trajectory.append((acting, pos['round'], canonical_sha(public), canonical_sha(action)))
            if acting != seat or pos['turn'] <= 0:
                continue
            if pressure_only:
                own = len(pos['players'][seat]['prize'])
                other = len(pos['players'][1-seat]['prize'])
                if not pressure_turns.setdefault((pos['round'], pos['turn']), 1 <= own <= 2 and own < other):
                    continue
            if (len(select['option']) <= 1 and select['minCount'] == select['maxCount']) or not select['maxCount']:
                continue
            # Use the same prize masking as the native branch. No visualization,
            # opponent deck, future action or final payoff is part of a feature.
            clean = public_branch(public, pos['round'])
            state, options = features(clean, cards, attacks)
            sequence = append_stop(select, action)
            if sequence:
                examples.append((state.astype(np.float16), options.astype(np.float16), sequence, select['minCount']))
    return canonical_sha(trajectory), examples


def save_point(path, model, optimizer, epoch, cursor, steps, corpus, protocol):
    value = {'schema': SCHEMA, 'model': model.state_dict(), 'optimizer': optimizer.state_dict(), 'epoch': epoch,
             'batch_cursor': cursor, 'steps': steps, 'torch_rng': torch.get_rng_state(),
             'python_rng': random.getstate(), 'corpus': corpus, 'protocol': protocol}
    tmp = path.with_suffix('.partial')
    with tmp.open('xb') as stream:
        torch.save(value, stream)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(tmp, path)
    fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
    return ref(path)


@torch.no_grad()
def score_tune(model, rows, batch_size):
    total, hits, tokens = 0., 0, 0
    for offset in range(0, len(rows), batch_size):
        loss, correct, seen = loss_and_accuracy(model, rows[offset:offset+batch_size])
        total += float(loss) * seen
        hits += correct
        tokens += seen
    return {'NLL': total / tokens, 'token_accuracy': hits / tokens, 'tokens': tokens}


def fit(protocol, roster, sources, output, progress, deadline):
    source_split = read_json(verify(protocol['component_sources']))
    exclusions = set(read_json(verify(protocol['exclusion_index']))['keys'])
    meta = read_json(verify(protocol['card_metadata']))
    cards = {c['cardId']: c for c in meta['cards']}
    attacks = {a['attackId']: a for a in meta['attacks']}
    groups = defaultdict(list)
    for row in source_split['train']:
        groups[row['opponent_id'], row['candidate_seat']].append(row)
    subjects = []
    for key, rows in sorted(groups.items()):
        ordered = sorted(rows, key=lambda row: priority(f'HS4-RESP:2026112325:{row["series_id"]}'))
        tune_count = round(len(ordered) * protocol['training']['tune_fraction'])
        subjects.extend((dict(row, fit_partition='tune' if i < tune_count else 'fit')) for i, row in enumerate(ordered))
    processed, data, counts = [], {}, defaultdict(int)
    with ExitStack() as stack:
        archives = [stack.enter_context(ZipFile(path)) for path in sources]
        for subject in subjects:
            if time.time() >= deadline:
                raise TimeoutError('Response corpus ticket expired')
            digest, replay = source_episode(archives, subject)
            trajectory, examples = replay_examples(replay, 1-subject['candidate_seat'], cards, attacks,
                                                  pressure_only=protocol['training'].get('pressure_only', False))
            entry = {**subject, 'source_SHA256': digest, 'public_trajectory_SHA256': trajectory,
                     'sequenced_decisions': len(examples), 'sequence_tokens': sum(len(row[2]) for row in examples)}
            processed.append(entry)
            if digest not in exclusions and trajectory not in exclusions:
                data[subject['series_id']] = examples
            counts[subject['fit_partition']] += len(examples)
            if len(processed) == 1 or len(processed) % 8 == 0:
                progress({'stage': 'actor_visible_training_corpus', 'sources_read': len(processed), 'sources_target': len(subjects),
                          'decisions_seen': sum(counts.values()), 'optimizer_steps': 0, 'holdout_opened': False})
    from collections import Counter
    multiplicity = Counter(row[k] for row in processed for k in ('source_SHA256', 'public_trajectory_SHA256'))
    for entry in processed:
        sid = entry['series_id']
        entry['accepted'] = sid in data and all(multiplicity[entry[k]] == 1 for k in ('source_SHA256', 'public_trajectory_SHA256'))
    corpus_path = output / 'CORPUS.json'
    atomic_json(corpus_path, {'sources': processed, 'trial_keys': ['source_SHA256', 'public_trajectory_SHA256'],
                             'dedup_excludes_both_copies': True, 'component_holdout_reads': 0})
    corpus = ref(corpus_path)
    train_groups = [data[row['series_id']] for row in processed if row['accepted'] and row['fit_partition'] == 'fit'
                    and data[row['series_id']]]
    tune_rows = [item for row in processed if row['accepted'] and row['fit_partition'] == 'tune'
                 for item in data[row['series_id']]]
    train_rows = sum(map(len, train_groups))
    if not train_groups or not tune_rows or train_rows < protocol['training']['minimum_fit_decisions']:
        raise ValueError('No adequate isolated response fit and tuning set')
    initial_choice = train_groups[0][0]
    torch.manual_seed(protocol['training']['seed'])
    model = ResponseModel()
    if protocol['training'].get('initialize_from'):
        checkpoint = torch.load(verify(protocol['training']['initialize_from']), map_location='cpu', weights_only=True)
        if checkpoint['schema'] != SCHEMA or not checkpoint['steps']:
            raise ValueError('Pressure response initialization is not an accepted positive endpoint')
        model.load_state_dict(checkpoint['model'], strict=True)
    optimizer = torch.optim.AdamW(model.parameters(), lr=protocol['training']['learning_rate'])
    batch = protocol['training']['batch']
    random.seed(protocol['training']['seed'])
    steps = 0
    checkpoints = output / 'checkpoints'
    checkpoints.mkdir()
    stats, best = [], None
    initial = score_tune(model, tune_rows, batch)
    last_commit = time.monotonic()
    for epoch in range(protocol['training']['epochs']):
        order = list(range(len(train_groups)))
        random.Random(protocol['training']['seed'] + epoch).shuffle(order)
        whole_sequences = [item for i in order for item in train_groups[i]]
        for cursor in range(0, len(whole_sequences), batch):
            if time.time() >= deadline or time.monotonic() - last_commit > 740:
                raise TimeoutError('Bounded response optimization or checkpoint reserve expired')
            optimizer.zero_grad(set_to_none=True)
            loss, _, _ = loss_and_accuracy(model, whole_sequences[cursor:cursor+batch])
            if not bool(torch.isfinite(loss)):
                raise ValueError('Nonfinite supervised response loss')
            before_step = model.score.weight.detach().clone() if not steps else None
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1., error_if_nonfinite=True)
            optimizer.step()
            steps += 1
            if before_step is not None and torch.equal(before_step, model.score.weight.detach()):
                raise ValueError('First supervised optimizer step did not change the response weights')
            if steps in (1, 2) or steps % 200 == 0 or time.monotonic() - last_commit >= 240:
                name = checkpoints / f'step-{steps:06}.pt'
                point = save_point(name, model, optimizer, epoch, min(cursor + batch, len(whole_sequences)), steps, corpus,
                                   protocol['self_ref'])
                last_commit = time.monotonic()
                progress({'stage': 'supervised_response_fit', 'sources_read': len(processed), 'fit_decisions': train_rows,
                          'tune_decisions': len(tune_rows), 'optimizer_steps': steps, 'epoch': epoch + 1,
                          'batch_loss': float(loss.detach()), 'full_recovery_point': point, 'holdout_opened': False})
        tuning = score_tune(model, tune_rows, batch)
        endpoint = checkpoints / f'epoch-{epoch+1:02}.pt'
        check = save_point(endpoint, model, optimizer, epoch + 1, 0, steps, corpus, protocol['self_ref'])
        last_commit = time.monotonic()
        stats.append({'epoch': epoch+1, 'steps': steps, 'tune': tuning, 'checkpoint': check})
        if best is None or tuning['NLL'] < best['tune']['NLL']:
            best = stats[-1]
        atomic_json(output / 'TUNING.json', {'initial': initial, 'epochs': stats, 'selected': best, 'component_holdout_reads': 0})
    saved = torch.load(verify(best['checkpoint']), map_location='cpu', weights_only=True)
    reloaded = ResponseModel()
    restored_optimizer = torch.optim.AdamW(reloaded.parameters(), lr=protocol['training']['learning_rate'])
    reloaded.load_state_dict(saved['model'], strict=True)
    restored_optimizer.load_state_dict(saved['optimizer'])
    reloaded_tune = score_tune(reloaded, tune_rows, batch)
    if reloaded_tune != best['tune'] or not restored_optimizer.state or not len(initial_choice[2]):
        raise ValueError('Independent cold checkpoint load differs from selected fit endpoint')
    result = {'complete': True, 'optimizer_steps': steps, 'fit_decisions': train_rows, 'tune_decisions': len(tune_rows),
              'fit_sources': sum(row['accepted'] and row['fit_partition']=='fit' for row in processed),
              'tune_sources': sum(row['accepted'] and row['fit_partition']=='tune' for row in processed),
              'initial_tune': initial, 'selected': best, 'corpus': corpus, 'cold_reload_exact_tuning': True,
              'component_holdout_reads': 0}
    result['pressure_only'] = protocol['training'].get('pressure_only', False)
    result['fit_sources_with_decisions'] = len(train_groups)
    result['tune_sources_with_decisions'] = sum(row['accepted'] and row['fit_partition']=='tune' and bool(data[row['series_id']]) for row in processed)
    return result


def worker_inputs(case):
    parameters = read_json(Path(sys.argv[1]))
    root = owned_root(parameters['project_root'], parameters['project_id'])
    job = inside(root, Path(parameters['job']))
    if (parameters['case'] != case or job.parent != root / 'jobs' or job != ROOT.parent
            or os.environ.get('CUDA_VISIBLE_DEVICES') != '' or parameters['CPU_cores'] != 1):
        raise ValueError('Invalid response CPU worker route')
    cap = read_json(job / 'capacity-admission.json')
    if cap['forward_phase'] != 'HS4' or cap['forecast_growth_bytes'] != parameters['reserved_future_bytes']:
        raise ValueError('Response storage admission differs')
    output = inside(ROOT, ROOT / parameters['output'])
    output.mkdir(parents=True)
    binding = parameters.get('worker_contract', parameters['response_protocol'])
    protocol = read_json(verify(binding))
    protocol['self_ref'] = binding
    roster = read_json(verify(protocol['source_roster']))
    deadline = parameters['work_deadline_unix']
    atomic_json(job / 'progress.json', {'at': utcnow(), 'stage': 'resident_source_hashes', 'optimizer_steps': 0})
    archives = [verified_source(job, root, item, deadline) for item in parameters.get('archive_references', roster['source_archives'])]
    return parameters, job, output, protocol, roster, archives, deadline


def finalize(job, output, result):
    atomic_json(output / 'metrics.json', result)
    with ZipFile(job / 'artifacts.zip', 'x', compression=ZIP_DEFLATED, compresslevel=1) as archive:
        for path in sorted(output.rglob('*')):
            if path.is_file():
                archive.write(path, path.relative_to(ROOT).as_posix())
    atomic_json(job / 'metrics.json', result)


def main(case='HS4_response_fit'):
    torch.set_num_threads(1)
    parameters, job, output, protocol, roster, archives, deadline = worker_inputs(case)
    def progress(row):
        atomic_json(job / 'progress.json', {'at': utcnow(), **row})
    result = fit(protocol, roster, archives, output, progress, deadline)
    finalize(job, output, result)


if __name__ == '__main__':
    main()
