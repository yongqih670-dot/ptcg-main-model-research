"""Play the fixed local current-hand schedule with the unchanged CABT interpreter."""
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from functools import lru_cache
import gzip
import json
import multiprocessing
import os
from pathlib import Path
import shutil
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
for name in ('OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'OPENBLAS_NUM_THREADS'):
    os.environ[name] = '1'
os.environ['CUDA_VISIBLE_DEVICES'] = ''

from ptcg_lab import evaluate
from ptcg_lab.hs1_replay_labels import canonical_sha, extract_aligned
from ptcg_lab.hs2_examples import IndexedHandBelief
from ptcg_lab.hs2_predictor import load
from ptcg_lab.hs3_hand_reset import paired_native_engine
from ptcg_lab.hs4_open_hand import CurrentHandSearch, current_hand
from ptcg_lab.hs4_repaired_prior import PublicDeckPrior
from ptcg_lab.io import append_series, atomic_json, read_json, sha256, utcnow
from ptcg_lab.public_agent import create_agent
from scripts.hs4_register import ref, verify


@lru_cache(maxsize=1)
def load_bundle(inputs_path):
    import torch

    torch.set_num_threads(1)
    inputs = read_json(inputs_path)
    donors = read_json(verify(inputs['prior_donor_source']))['policies']['C']['opponent_deck_priors']
    repair = read_json(verify(inputs['repair_protocol']))['repair']
    cards = read_json(verify(inputs['card_metadata']))['cards']
    prior = PublicDeckPrior(cards, donors, repair['compatible_prior_completion_mass'], repair['catalog_mass'])
    return inputs, donors, prior, paired_native_engine(verify(inputs['windows_native'])), load(verify(inputs['predictor']))


_MAKE = None


def play(task, run, inputs_path, settings, fixture):
    global _MAKE
    if _MAKE is None:
        _MAKE = evaluate.load_official(run, f'-{os.getpid()}')
    inputs, donors, prior, engine, predictor = load_bundle(inputs_path)
    seat = task['seat']
    idx = task['index']
    if idx % 2 != seat:
        raise ValueError('Seat is inconsistent with the official runner')
    opponent = next(item for item in inputs['opponents'] if item['opponent_id'] == task['opponent'])
    folder = run / task['arm']
    open_hand = task['arm'] == 'open'

    def factory(spec, deck, physical_seat, seed):
        base = create_agent(spec, deck, physical_seat, seed)
        return CurrentHandSearch(base, seed, engine, prior, IndexedHandBelief(donors), predictor, settings,
                                 reveal=current_hand if open_hand else None, audit=fixture)

    row = evaluate.play_series(_MAKE, {'candidate': inputs['base'], 'reference': opponent['policy'],
        'policy_seed': task['policy_seed'], 'cell_id': task['opponent'], 'reference_process_isolation': True,
        'PF1_stream_replay': True, 'save_all_replays': True}, idx, folder, candidate_factory=factory)
    replay_path = folder / f'episode-{idx:05d}.json.gz'
    if (row['candidate_seat'] != seat or row['statuses'] != ['DONE', 'DONE'] or row['policy_invalid_count']
            or row['internal_random_fallback_count'] or row['result'] not in ('win', 'draw', 'loss')
            or len(row['games']) not in (2, 3)):
        raise ValueError(f'The official BO3 did not complete normally: {task}. See {folder / "results"}.')
    candidate = row['identities'][seat]
    if (candidate['model_sha256'] != inputs['base']['model_sha256'] or candidate['budget'] != settings
            or candidate['observes_current_opponent_hand'] is not open_hand
            or not row['identities'][1 - seat]['separate_policy_process']):
        raise ValueError('Frozen policy identity or separation failed')
    diagnostics = row['policy_diagnostics'][seat]
    stats = diagnostics[0]['hand_bo3']
    decisions = sum(n for key, n in row['seat_round_calls'][seat].items() if int(key) > 0)
    if decisions != stats['live_decisions'] or stats.get('hand_reads', 0) != decisions * open_hand:
        raise ValueError('Live reveal count differs from the number of actual decisions')
    replay_hash = sha256(replay_path)
    verified = 0
    if fixture:
        with gzip.open(replay_path, 'rt', encoding='utf-8') as file:
            replay = json.load(file)
        aligned, _ = extract_aligned(replay, replay_hash, native_archive=True)
        expected = [(a['round'], a['observation']['current']['turn'], t['public_sha256'],
                     canonical_sha(sorted(t['opponent_hand'])) if open_hand else None)
                    for a, t in aligned if a['seat'] == seat]
        observed = [(item['round'], item['turn'], item['public_sha256'], item['hand_sha256'])
                    for item in diagnostics[1]['preaction_audit']]
        if expected != observed or len(expected) != decisions:
            raise ValueError('All-decision live trace differs from the completed native replay')
        verified = len(expected)
    return {'series_id': task['slot'], 'task': task, 'result': row['result'], 'games': row['games'],
            'seconds': row['seconds'], 'latency_p99': row['policy_latency_p99_seconds'][seat],
            'latency_max': row['policy_latency_max_seconds'][seat], 'hand_read_seconds': diagnostics[0]['live_hand_read_seconds'],
            'stats': stats, 'fixture_aligned_decisions': verified,
            'framework_status': row['statuses'], 'replay': {'path': replay_path.relative_to(ROOT).as_posix(),
                                                           'sha256': replay_hash}}


def run_worker(params_path):
    parameters = read_json(params_path)
    contract = read_json(verify(parameters['protocol']))
    root = params_path.parent
    fixture = parameters['mode'] == 'fixture'
    for source in contract['runtime']:
        verify(source)
    inputs_path = verify(contract['inputs'])
    inputs = read_json(inputs_path)
    verify(inputs['official_native'])
    tasks = contract['tasks'] if fixture else contract['blocks'][parameters['block']]
    workers = contract['workers']
    for arm in ('normal', 'open'):
        (root / arm).mkdir(exist_ok=True)
    journal = root / 'SERIES.jsonl'
    seen = set()
    with ProcessPoolExecutor(max_workers=workers, mp_context=multiprocessing.get_context('spawn')) as pool:
        iterator = iter(tasks)
        active = {pool.submit(play, task, root, inputs_path, contract['search'], fixture)
                  for task in (next(iterator, None) for _ in range(workers)) if task is not None}
        while active:
            if time.time() > parameters['deadline_unix'] - 30:
                raise TimeoutError('Reached the job finishing reserve')
            if shutil.disk_usage(ROOT).free < contract['physical_free_floor_bytes']:
                raise OSError('Reached the physical storage reserve')
            finished, active = wait(active, timeout=20, return_when=FIRST_COMPLETED)
            for future in finished:
                row = future.result()
                if row['series_id'] in seen:
                    raise ValueError('A complete BO3 slot was repeated')
                seen.add(row['series_id'])
                append_series(journal, row)
                atomic_json(root / 'progress.json', {'at': utcnow(), 'completed': len(seen), 'target': len(tasks)})
                task = next(iterator, None)
                if task is not None:
                    active.add(pool.submit(play, task, root, inputs_path, contract['search'], fixture))
    if seen != {task['slot'] for task in tasks}:
        raise ValueError('Missing complete BO3 slots')
    atomic_json(root / 'METRICS_INDEX.json', {'at': utcnow(), 'protocol': parameters['protocol'],
        'mode': parameters['mode'], 'block': parameters.get('block'), 'complete_BO3': len(seen), 'journal': ref(journal)})


if __name__ == '__main__':
    run_worker(Path(sys.argv[1]).resolve())
