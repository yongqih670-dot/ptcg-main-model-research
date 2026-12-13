"""Durable official CABT evaluation and independent whole-BO3 DH1 statistics."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, FIRST_COMPLETED, wait
import gzip
import hashlib
import io
import multiprocessing
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ptcg_lab.evaluate import load_official, play_series
from ptcg_lab.io import atomic_json, read_json, sha256, utcnow
from scripts.direct_hand_setup import MODES, STUDY
from scripts.hs4_register import ref, verify


_BOUND = _RUNTIME = _MAKE = None


def initialize(bound, logs):
    global _BOUND, _RUNTIME, _MAKE
    import torch
    from ptcg_lab.direct_hand_agent import DirectHandRuntime

    torch.set_num_threads(1)
    _BOUND = read_json(verify(bound))
    _RUNTIME = DirectHandRuntime(ROOT, _BOUND)
    _MAKE = load_official(logs, f'-worker-{os.getpid()}')


def valid_result(row, task, bound):
    seat = task['seat']
    agent = row['identities'][seat]
    if (row['candidate_seat'], row['cell_id'], row['series_id']) != (seat, task['opponent'], 2*task['matched_slot']+seat):
        raise ValueError('Official row does not identify its frozen task')
    if agent['head'] != bound['endpoint'] or agent['information_mode'] != task['mode'] or not agent['no_search']:
        raise ValueError('The evaluation model, information mode or action selector changed')
    if not row['identities'][1-seat]['separate_policy_process']:
        raise ValueError('The opponent left the normal public observation IPC')
    if row['statuses'] != ['DONE', 'DONE'] or row['result'] == 'error' or row['error'] or row['policy_invalid_count']:
        return False
    rewards = {'win':[1,-1], 'draw':[0,0], 'loss':[-1,1]}
    if row['result'] not in rewards or [row['rewards'][seat],row['rewards'][1-seat]] != rewards[row['result']]:
        raise ValueError('The recorded BO3 outcome differs from its official seat rewards')
    diag, = row['policy_diagnostics'][seat]
    calls = diag['actor_prompts']
    if not diag['DH1_no_search'] or not calls or len(diag['actor_trace_sha256']) != 64:
        raise ValueError('Missing complete no-search provenance')
    if diag.get('true_reads', 0) != (calls if task['mode'] == 'truth' else 0):
        raise ValueError('The audit found missing or unexpected private observations')
    return True


def evaluate_task(task, directory, deadline):
    from ptcg_lab.direct_hand_agent import DirectHandAgent, DirectHandOpponent

    directory = Path(directory)
    folder = directory/'slots'/f'{task["schedule_slot"]:05d}'
    folder.mkdir(parents=True, exist_ok=True)
    binding = folder/'TASK.json'
    request = {'task':task, 'endpoint':_BOUND['endpoint'], 'qualified_namespace':_BOUND['schedule_namespace']}
    if binding.exists():
        if read_json(binding) != request:
            raise ValueError('A complete source slot cannot be reused for another experiment')
    else:
        atomic_json(binding, request)
    series_id = 2*task['matched_slot']+task['seat']
    result = folder/'ACCEPTED.json'
    if result.exists():
        found = read_json(result)
        if found['task'] != task or not valid_result(read_json(verify(found['native_result'])), task, _BOUND):
            raise ValueError('Existing accepted result failed identity validation')
        return True
    attempts = sorted(folder.glob('attempt-*'))
    for attempt in attempts:
        native = attempt/'results'/f'{series_id:05d}.json'
        if native.exists() and valid_result(read_json(native), task, _BOUND):
            atomic_json(result, {**request, 'native_result':ref(native), 'attempt':attempt.name})
            return True
    # A retry retains the previous attempt, even if native play was interrupted.
    for index in range(len(attempts)+1, 4):
        if time.time() + 150 >= deadline:
            return False
        attempt = folder/f'attempt-{index:03d}'
        attempt.mkdir()
        atomic_json(attempt/'START.json', {**request, 'at':utcnow()})
        config = {'candidate':{'id':'DH1'}, 'reference':_BOUND['opponents'][task['opponent']],
                  'cell_id':task['opponent'], 'policy_seed':task['policy_seed']-2*series_id,
                  'PF1_stream_replay':True, 'save_replays_first':0,
                  'save_all_replays':_BOUND['schedule_namespace']=='formal' and task['replicate']==0}
        row = play_series(_MAKE, config, series_id, attempt,
                          candidate_factory=lambda spec, deck, seat, seed: DirectHandAgent(_RUNTIME, seat, task),
                          reference_factory=DirectHandOpponent)
        native = attempt/'results'/f'{series_id:05d}.json'
        if valid_result(row, task, _BOUND):
            atomic_json(result, {**request, 'native_result':ref(native), 'attempt':attempt.name})
            return True
    raise RuntimeError(f'Fixed slot {task["schedule_slot"]} exhausted three technical attempts')


def launch(parameters):
    import psutil

    begin = time.monotonic()
    p = read_json(parameters)
    bound = read_json(verify(p['bound']))
    for item in bound['runtime']:
        verify(item)
    manifest = read_json(verify(bound['engine']))
    for item in manifest['files'].values():
        verify(item)
    tasks = read_json(verify(bound['schedule']))['tasks'][p['start']:p['end']]
    directory = ROOT/p['directory']
    audit = parameters.parent
    workers = p['workers']
    remaining = iter(tasks)
    results = 0
    process = psutil.Process()
    peak_children_rss = 0
    with ProcessPoolExecutor(max_workers=workers, mp_context=multiprocessing.get_context('spawn'),
                             initializer=initialize, initargs=(p['bound'], audit)) as pool:
        def submit():
            if time.time()+150 >= p['deadline_unix']:
                return None
            item = next(remaining, None)
            if item is not None:
                return pool.submit(evaluate_task, item, directory, p['deadline_unix'])
            return None

        pending = {future for _ in range(workers) if (future:=submit()) is not None}
        while pending:
            done, pending = wait(pending, timeout=5, return_when=FIRST_COMPLETED)
            rss = 0
            for child in process.children(recursive=True):
                try:
                    rss += child.memory_info().rss
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    pass
            peak_children_rss = max(peak_children_rss, rss)
            for future in done:
                results += future.result()
                replacement = submit()
                if replacement is not None:
                    pending.add(replacement)
            atomic_json(audit/'PROGRESS.json', {'at':utcnow(), 'durably_accepted':results, 'target':len(tasks),
                                               'workers':workers, 'peak_children_rss_bytes':peak_children_rss})
    atomic_json(audit/'EVALUATION_CHUNK.json', {'at':utcnow(), 'accepted':results, 'slot_start':p['start'], 'slot_end':p['end'],
                'seconds':time.monotonic()-begin, 'workers':workers, 'peak_children_rss_bytes':peak_children_rss,
                'schedule':bound['schedule'], 'endpoint':bound['endpoint']})


def trace_digests(source):
    import torch
    from ptcg_lab.direct_hand_agent import append_prompt

    paths = read_json(source)['objects']
    for row in paths:
        encoded = ROOT/row['canonical_path']
        if sha256(encoded) != row['encoded_sha256']:
            raise ValueError('Missing original compressed complete BO3')
        with gzip.open(encoded, 'rb') as stream:
            raw = stream.read()
        if len(raw) != row['original_bytes'] or hashlib.sha256(raw).hexdigest() != row['original_sha256']:
            raise ValueError('The original training archive failed restoration identity')
        value = torch.load(io.BytesIO(raw), map_location='cpu', weights_only=False)
        observations = value['public_learner_observations']
        if not observations:
            raise ValueError('Original complete BO3 is missing its learner prompt trace')
        digest = hashlib.sha256()
        for observation in observations:
            append_prompt(digest, observation)
        yield {'series_id':row['series_id'], 'actor_trace_sha256':digest.hexdigest(), 'object_sha256':row['original_sha256']}


def analyze(bound_path, directory, sources, development):
    """Verify completed slots and bootstrap arm/8-opponent/2-seat strata."""
    import numpy as np

    bound = read_json(bound_path)
    schedule = read_json(verify(bound['schedule']))
    excluded = set()
    excluded_sizes = {}
    for source in sources:
        rows = read_json(verify(source))['sources']
        new = {row['actor_trace_sha256'] for row in rows}
        if len(new) != len(rows) or excluded.intersection(new):
            raise ValueError('A complete engine source was repeated across research datasets')
        excluded.update(new)
        excluded_sizes[source['path']] = len(rows)
    for path in development:
        row = read_json(verify(read_json(path)['native_result']))
        identity = row['policy_diagnostics'][row['candidate_seat']][0]['actor_trace_sha256']
        if identity in excluded:
            raise ValueError('A completed development game duplicates a known source')
        excluded.add(identity)
    counts = {mode:Counter() for mode in MODES}
    cells = {}
    latency = {mode:[] for mode in MODES}
    audit = {mode:Counter() for mode in MODES}
    sources_seen = set()
    kept = []
    for task in schedule['tasks']:
        folder=directory/'slots'/f'{task["schedule_slot"]:05d}'
        accepted=read_json(folder/'ACCEPTED.json')
        if task!=accepted['task'] or accepted['endpoint']!=bound['endpoint']:
            raise ValueError('Completed task metadata differs from the frozen schedule')
        row=read_json(verify(accepted['native_result']))
        if not valid_result(row,task,bound):
            raise ValueError('An incomplete native result reached formal analysis')
        mode,seat=task['mode'],task['seat']
        diag=row['policy_diagnostics'][seat][0]
        identity=diag['actor_trace_sha256']
        if identity in sources_seen or identity in excluded:
            raise ValueError('A formal source duplicates another complete series')
        sources_seen.add(identity)
        cells.setdefault((mode,task['opponent'],seat),Counter())[row['result']]+=1
        counts[mode][row['result']]+=1
        latency[mode].append(row['policy_latency_p99_seconds'][seat])
        audit[mode].update({key:value for key,value in diag.items() if type(value) is int})
        audit[mode]['technical_attempts']+=len(list(folder.glob('attempt-*')))
        kept.append({**task,'result':row['result'],'seat_rewards':row['rewards'],'round_results':row['round_results'],
                     'native_result':accepted['native_result'],'actor_trace_sha256':identity})
    game_counts=Counter((x['mode'],x['opponent'],x['seat']) for x in schedule['tasks'])
    if len(cells)!=48 or set(game_counts.values())!={350} or any(sum(cell.values())!=350 for cell in cells.values()):
        raise ValueError('Formal panel incomplete or weights changed')
    specification=read_json(verify(bound['protocol']))['analysis']
    rng=np.random.default_rng(specification['bootstrap_seed'])
    n=specification['bootstrap_replicates']
    draws={mode:np.zeros((n,2)) for mode in MODES}
    for (mode,_,_), cell in sorted(cells.items()):
        # Categorical bootstrap of whole series with replacement inside each stratum.
        sample=rng.multinomial(350,[cell[r]/350 for r in ('win','draw','loss')],size=n)
        draws[mode]+=np.column_stack((sample[:,0],sample[:,0]+.5*sample[:,1]))/(350*16)
    arm={mode:{'wins':counts[mode]['win'],'draws':counts[mode]['draw'],'losses':counts[mode]['loss'],
               'win_rate':counts[mode]['win']/5600,'half_draw_score':(counts[mode]['win']+.5*counts[mode]['draw'])/5600,
               'p99_per_series_median_seconds':float(np.median(latency[mode])),'audit':dict(audit[mode])} for mode in MODES}
    differences=[]
    for a,b in (('truth','off'),('prediction','off'),('truth','prediction')):
        sims=draws[a]-draws[b]
        error=specification['simultaneous_familywise_error']/6
        differences.append({'comparison':f'{a} minus {b}','strict_win_difference':arm[a]['win_rate']-arm[b]['win_rate'],
                            'strict_95':np.quantile(sims[:,0],[.025,.975]).tolist(),
                            'strict_family_95':np.quantile(sims[:,0],[error,1-error]).tolist(),
                            'half_draw_difference':arm[a]['half_draw_score']-arm[b]['half_draw_score'],
                            'half_draw_95':np.quantile(sims[:,1],[.025,.975]).tolist()})
    return {'at':utcnow(),'arm':arm,'comparisons':differences,'whole_BO3_strata':16,'bootstrap_replicates':n,
            'cell_WDL':[{'mode':m,'opponent':o,'seat':s,**dict(c)} for (m,o,s),c in sorted(cells.items())],
            'formal_unique_traces':len(sources_seen),'training_engineering_verified_unique':excluded_sizes,
            'development_unique_traces':len(development),'platform':sys.platform,'matched_schedule_not_native_RNG_pairing':True},kept


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('parameters', type=Path)
    launch(parser.parse_args().parameters)
