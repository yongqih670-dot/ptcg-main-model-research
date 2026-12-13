"""Instrument the native PF1 sampling, PPO and persistence path in a disposable capsule."""
import os
from pathlib import Path
import random
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'scripts')]

import numpy as np
import torch

from ptcg_lab import tr17_rl_core
from ptcg_lab import server_workspace
from ptcg_lab.pf1_capacity_scan import scan_logical_bytes
from ptcg_lab.fixed_cuda import FixedCUDA, gpu_plan
from ptcg_lab.framework_v2_training import semantic_digest
from ptcg_lab.io import read_json, sha256
from ptcg_lab.pf1_background import BackgroundPublications, SERVER_SCHEMA, durable_json, invocation, verify_bundle
from ptcg_lab.pf1_checkpoint import capture_rng, restore_rng
from ptcg_lab.pf1_features import PredictionFeatures
from ptcg_lab.pf1_parallel_service import representative_limits
from ptcg_lab.pf1_policy import cpu_replica, fresh_head, optimizer_for
from ptcg_lab.pf1_rollouts import store
from ptcg_lab.phase_timing import SPEC, base, configure, publish, span, timed
from ptcg_lab.public_agent import create_agent
from ptcg_lab.server_workspace import inside, owned_root
from ptcg_lab.tr17_collector import Engine, collect_series
from ptcg_lab.tr17_policy_extensions import sequence_batch_size, sequence_order
from ptcg_lab.tr17_sampling import CPUActorRNG


FIRST_SERIES = 767
REGULAR_UPDATE = 'regular_8192_one_update_v1'
REGULAR_MINIMUM = 8192
REGULAR_SERIES_LIMIT = 80


def workload(parameters):
    mode = parameters.get('workload', 'six_BO3_pilot')
    seconds = parameters['job_seconds_max']
    if (mode == 'six_BO3_pilot' and parameters.get('series_count') == 6 and seconds == 900):
        return mode, 6, None
    if (mode == REGULAR_UPDATE and 'series_count' not in parameters and type(seconds) is int
            and 305 < seconds <= 1800):
        return mode, REGULAR_SERIES_LIMIT, REGULAR_MINIMUM
    if mode == REGULAR_UPDATE and 'series_count' not in parameters:
        representative_limits(parameters)
        return mode, REGULAR_SERIES_LIMIT, REGULAR_MINIMUM
    raise ValueError('Unexpected native timing workload or service bound')


def coverage_report(rows, covered, minimum):
    counts = [row['complete_decisions'] for row in rows]
    if [row['series_id'] for row in rows] != list(range(FIRST_SERIES, FIRST_SERIES + len(rows))):
        raise ValueError('Missing or duplicated complete BO3')
    total = sum(counts)
    if any(type(n) is not int or n < 0 for n in counts) or not total or not covered or len(set(covered)) != len(covered) or len(covered) > total:
        raise ValueError('Invalid successful first-epoch coverage')
    if minimum is not None and not (total - counts[-1] < minimum <= total):
        raise ValueError('Collection did not stop at the first complete BO3 crossing the minimum')
    if minimum is None and len(covered) != total:
        raise ValueError('Pilot must cover all decisions')
    return {'complete_decisions': total, 'unique_first_epoch_decisions': len(covered),
            'natural_overshoot': None if minimum is None else total - minimum}


class ProfileFeatures(PredictionFeatures):
    @timed('frozen_predictor_forecast')
    def forecast(self, *args):
        return super().forecast(*args)

    @timed('frozen_D_and_feature_preparation')
    def make(self, *args):
        return super().make(*args)


def cpu_seconds():
    import resource
    usages = [resource.getrusage(kind) for kind in (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN)]
    return sum(x.ru_utime + x.ru_stime for x in usages)


def load_parameters(path):
    p = read_json(path)
    project = owned_root(p['project_root'], p['project_id'])
    job = inside(project, p['job'])
    if (ROOT != job / 'control' or Path(path) != job / 'parameters.json' or p.get('engineering_only') is not True
            or p['comparison_mode'] != 'native_e2e' or p['arm'] != 'S4' or p['CPU_cores'] != 2):
        raise ValueError('Unexpected native timing scope')
    return p, project, job


def run(path):
    p, project, job = load_parameters(path)
    mode, series_limit, minimum = workload(p)
    started_cpu = cpu_seconds()
    configure(job, SPEC, 'main')
    identity = invocation(job)
    durable_json(job / 'parallel-worker-identity.json', identity)
    os.environ.update(PTCG_JOB_DEADLINE_UNIX=str(p['deadline_unix']), PTCG_PROJECT_ROOT=str(project),
                      PTCG_PROJECT_ID=p['project_id'], PTCG_PF1_PARAMETERS=str(path),
                      PTCG_ENGINE_MANIFEST_PATH=str(ROOT / p['engine_manifest_binding']['path']))
    with span('inputs_hash_and_restore'):
        for ref in (p['protocol'], p['feature_schema'], p['initial_origin'], p['parallel_arena_library']):
            if sha256(inside(ROOT, ROOT / ref['path'])) != ref['sha256']:
                raise ValueError(f'Frozen input differs: {ref["path"]}')
        protocol = read_json(ROOT / p['protocol']['path'])
        schema = read_json(ROOT / p['feature_schema']['path'])
        old = torch.load(ROOT / p['initial_origin']['path'], map_location='cpu', weights_only=False)
        if old['state']['pending'] or old['state']['partial_PPO'] is not None or old['state']['cursor'] != FIRST_SERIES:
            raise ValueError('A complete S4 endpoint must be used as the disposable parent')
    scan_profile = p.get('capacity_census_profile', 'legacy')
    if scan_profile == 'one_stat_scandir_v1':
        source = p['capacity_census_source']
        if (source['path'] != 'ptcg_lab/pf1_capacity_scan.py'
                or sha256(inside(ROOT, ROOT / source['path'])) != source['sha256']):
            raise ValueError('Frozen census candidate differs')
        server_workspace.logical_bytes = timed('logical_census')(scan_logical_bytes)
    elif scan_profile == 'legacy':
        server_workspace.logical_bytes = timed('logical_census')(server_workspace.logical_bytes)
    else:
        raise ValueError('Unknown native timing census profile')
    torch.set_num_threads(1)
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.use_deterministic_algorithms(True)
    with span('GPU_admission_and_model_Adam_restore'):
        fixed = FixedCUDA(gpu_plan(p), ROOT / p['parallel_arena_library']['path'])
        with fixed.scope(0):
            learner = fresh_head('S4', schema['prediction_width']).to('cuda:0')
            learner.load_state_dict(old['model'], strict=True)
            opt = optimizer_for(learner)
            opt.load_state_dict(old['optimizer'])
        restore_rng(old['RNG'])
        stream = CPUActorRNG(old['CPU_sampler_RNG'])
        for actual, frozen in ((learner.state_dict(), old['model']), (opt.state_dict(), old['optimizer']),
                               (capture_rng(), old['RNG']), (stream.state(), old['CPU_sampler_RNG'])):
            if semantic_digest(actual) != semantic_digest(frozen):
                raise RuntimeError('Model, Adam or RNG did not restore exactly')
    with span('frozen_policy_initialization'):
        features = ProfileFeatures(ROOT, protocol, 'S4')
        sampler = cpu_replica(learner)
        model_hashes = (semantic_digest(features.parent.state_dict()), semantic_digest(features.predictor.model.state_dict()))
        panel = read_json(ROOT / protocol['training']['frozen_opponents']['path'])['opponents']
        deck = list(map(int, (ROOT / protocol['D_bundle'] / 'deck.csv').read_text(encoding='utf-8-sig').split()))
    state = {'version': old['state']['version'], 'model_revision': old['state']['model_revision'],
             'optimizer_steps': old['state']['optimizer_steps'], 'cursor': FIRST_SERIES, 'pending': [], 'partial_PPO': None,
             'minibatch_budget': old['state']['minibatch_budget'], 'rollouts_manifest': [], 'effective_unique': 0}
    output = ROOT / 'native-pilot-output'
    output.mkdir()
    binding = {'arm': 'S4', 'engineering_only': True,
               'scope': 'fixed_six_complete_native_BO3_timing_pilot' if minimum is None else mode,
               'initial_origin': p['initial_origin'], 'protocol': p['protocol'], 'feature_schema': p['feature_schema']}
    if minimum is not None:
        binding['capacity_census_profile'] = scan_profile
    points = BackgroundPublications(job, output, binding, learner, opt, stream, p, identity)

    def checkpoint(force=False):
        with span('checkpoint_publish_and_full_SHA'):
            points.publish(state, force=force)

    def health():
        with span('maintenance_safety_and_deadline'):
            if time.time() >= p['work_deadline_unix']:
                raise TimeoutError('Native timing pilot reached its work cutoff')
            points.check()
            checkpoint()
            with span('GPU_residency_and_foreign_compute_check'):
                fixed.verify()

    checkpoint(force=True)
    base('native_between_series')
    results = []
    with span('engine_startup'):
        engine = Engine(project, ROOT, job / 'engine.stderr.log', p['engine_manifest_binding']['sha256'])
    try:
        for sid in range(FIRST_SERIES, FIRST_SERIES + series_limit):
            health()
            series_rng = random.Random(2026111805 + sid * 1000003)
            spec = series_rng.choices(panel, weights=[x['weight'] for x in panel])[0]
            with span('opponent_hash_and_load'):
                for name, digest in spec['files'].items():
                    if sha256(ROOT / spec['path'] / name) != digest:
                        raise ValueError('Frozen opponent files differ')
                rng = capture_rng()
                try:
                    opponent = create_agent(spec, None, 1 - sid % 2, 2026111805 + sid * 2 + 1)
                finally:
                    restore_rng(rng)
            state['committed_rng'] = capture_rng()
            state['committed_cpu_sampler_rng'] = stream.state()
            points.phase = 'sampling'
            features.series_id = sid
            features.keep_public_trace = True
            features.public_trace = []
            try:
                trajectories, result = collect_series(engine, sampler, features, deck, opponent, sid % 2, sid,
                                                    state['version'], control=health, actor_chooser=stream.choose)
            finally:
                points.phase = 'boundary'
            for trajectory in trajectories:
                for ordinal, decision in enumerate(trajectory['decisions']):
                    decision['PF1_unique_identity'] = f'PF1-S4:{sid}:{trajectory["round"]}:{ordinal}'
                state['pending'].extend(trajectory['decisions'])
            with span('rollout_serialization_and_compression'):
                row = store(job, output, 'S4', sid, state['model_revision'], state['version'], trajectories,
                            capture_rng(), stream.state(), features.public_trace)
            with span('rollout_integrity_and_persistence'):
                points.keep_rollout(row)
            state['rollouts_manifest'].append(row)
            state['cursor'] += 1
            result.pop('sample_observations', None)
            results.append(result)
            durable_json(job / f'series-{sid}.json', result)
            publish(completed_BO3=len(results))
            if minimum is not None and len(state['pending']) >= minimum:
                break
    finally:
        with span('engine_close'):
            engine.close()
    base('learner_between_steps')
    if minimum is not None and len(state['pending']) < minimum:
        raise RuntimeError('Representative collection exhausted the bounded BO3 window before the minimum')
    learner._checkpoint_safe_point = health
    opt.step = timed('PPO_Adam_host')(opt.step)
    # These wrappers live in the disposable timing worker only.
    tr17_rl_core.evaluate_decisions = timed('PPO_policy_value_forward_host')(tr17_rl_core.evaluate_decisions)
    torch.Tensor.backward = timed('PPO_backward_host')(torch.Tensor.backward)
    torch.nn.utils.clip_grad_norm_ = timed('PPO_clip_host')(torch.nn.utils.clip_grad_norm_)
    with span('CPU_GPU_full_input_parity'), fixed.scope(0):
        parity = tr17_rl_core.audit_recurrent_rollout(learner, state['pending'], 63, 1e-4)
    checkpoint(force=True)
    pre_update_generation = points.generation
    advantage, returns = tr17_rl_core.gae(state['pending'], gamma=1., lam=1.)
    steps, covered = [], []
    kl_stop = False
    for epoch in range(2):
        offset = 0
        order = sequence_order(state['pending'], np.random)
        state['partial_PPO'] = {'epoch': epoch, 'offset': 0, 'order': order, 'advantages': advantage,
                                'returns': returns, 'covered': covered, 'logs': steps}
        while offset < len(order):
            health()
            count = sequence_batch_size(state['pending'], order[offset:], state['minibatch_budget'])
            ids = order[offset:offset + count]
            batch = [state['pending'][k] for k in ids]
            with span('PPO_step_complete_wall'), fixed.scope(0), torch.autograd.set_multithreading_enabled(False):
                metrics = tr17_rl_core.ppo_step(learner, opt, batch, advantage[ids], returns[ids], 63, target_kl=.02)
                with span('PPO_ordered_device_completion'):
                    torch.cuda.synchronize(0)
            steps.append({'epoch': epoch, 'offset': offset, 'decisions': count, **metrics})
            if metrics['skipped_for_kl']:
                if epoch == 0 and minimum is None:
                    raise RuntimeError('First-epoch KL stop prevents the frozen full-coverage pilot')
                kl_stop = True
                break
            if epoch == 0:
                covered.extend(ids)
            state['optimizer_steps'] += 1
            state['model_revision'] += 1
            offset += count
            state['partial_PPO']['offset'] = offset
        if kl_stop:
            break
    unique = [state['pending'][i]['PF1_unique_identity'] for i in covered]
    coverage = coverage_report(state['rollouts_manifest'], unique, minimum)
    if coverage['complete_decisions'] != len(state['pending']):
        raise RuntimeError('Pending decisions differ from the complete BO3 manifest')
    state['effective_unique'] = len(unique)
    state['partial_PPO'] = None
    state['version'] += 1
    state['pending'] = []
    if minimum is not None:
        state['updates'] = [{'first_epoch_successful_unique_identities': unique, 'logs': steps, 'early_KL_stop': kl_stop}]
    with span('updated_weights_CPU_sampler_sync'):
        sampler.load_state_dict({name: value.detach().cpu() for name, value in learner.state_dict().items()})
    state['committed_rng'] = capture_rng()
    state['committed_cpu_sampler_rng'] = stream.state()
    checkpoint(force=True)
    fixed.verify(force=True, phase='native_pilot_end')
    if model_hashes != (semantic_digest(features.parent.state_dict()), semantic_digest(features.predictor.model.state_dict())):
        raise RuntimeError('A frozen model changed in the timing pilot')
    base('terminal_report')
    durable_json(job / 'metrics.json', {'service_identity': identity, 'complete': True, 'science_credit': 0,
          'capacity_census_profile': scan_profile,
          'scope': binding['scope'], 'completed_BO3': len(results), **coverage,
          'selected_GPU_count': 1, 'PPO_steps': steps, 'KL_stop': kl_stop,
          'cold_recovery_generations': [pre_update_generation, points.generation],
          'archive_rows': state['rollouts_manifest'], 'checkpoint_bundle': points.latest,
          'checkpoint_generations': points.generation, 'input_parity': parity,
          'CPU_process_and_native_child_seconds': cpu_seconds() - started_cpu,
          'extra_fault_or_disconnect_wait_seconds': 0,
          'native_seed_injection_available': False,
          'maintenance_IPC_windows': sum(row['timing_diagnostics']['maintenance_windows'] for row in results),
          'maintenance_IPC_child_seconds_nonadditive': sum(row['timing_diagnostics']['maintenance_seconds'] for row in results),
          'engine_action_callback_seconds_nonadditive': sum(sum(row['timing_diagnostics']['total_action_seconds']) for row in results)})
    publish(force=True, completed_BO3=len(results), successful_unique=len(unique))


def cold_restore(path, generation):
    p, _, job = load_parameters(path)
    if workload(p)[0] != REGULAR_UPDATE:
        raise ValueError('Cold lifecycle is registered only for the representative workload')
    metrics = read_json(job / 'metrics.json')
    identity = invocation(job)
    if metrics['service_identity'] != identity or generation not in metrics['cold_recovery_generations']:
        raise ValueError('Cold generation belongs to a different invocation')
    receipt = read_json(job / 'prediction-server-receipts' / f'{generation:06}.json')
    bundle = receipt['bundle']
    binding = bundle['descriptor']['binding']
    if (receipt['identity'] != identity or receipt['schema'] != SERVER_SCHEMA or
            bundle['generation'] != generation or binding['scope'] != REGULAR_UPDATE or
            binding['initial_origin'] != p['initial_origin'] or
            binding['capacity_census_profile'] != p['capacity_census_profile']):
        raise ValueError('Cold recovery receipt does not match the representative experiment')
    package = inside(job, job / bundle['relative_path'])
    full = inside(job, package.with_suffix('.pt'))
    started = time.monotonic()
    verify_bundle(package, bundle, full)
    checkpoint = torch.load(full, map_location='cpu', weights_only=False)
    state = checkpoint['state']
    is_pre_update = generation == metrics['cold_recovery_generations'][0]
    if (checkpoint['generation'] != generation or checkpoint['binding'] != binding or
            checkpoint['sampling_active_partial_BO3_not_adopted'] or state['partial_PPO'] is not None or
            state['cursor'] != FIRST_SERIES + metrics['completed_BO3'] or
            len(state['pending']) != (metrics['complete_decisions'] if is_pre_update else 0) or
            state['effective_unique'] != (0 if is_pre_update else metrics['unique_first_epoch_decisions'])):
        raise ValueError('Cold checkpoint is not the expected complete update boundary')
    torch.set_num_threads(1)
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.use_deterministic_algorithms(True)
    for ref in (p['feature_schema'], p['parallel_arena_library']):
        if sha256(inside(ROOT, ROOT / ref['path'])) != ref['sha256']:
            raise ValueError('Cold recovery runtime differs from the frozen hash')
    width = read_json(ROOT / p['feature_schema']['path'])['prediction_width']
    fixed = FixedCUDA(gpu_plan(p), ROOT / p['parallel_arena_library']['path'])
    with fixed.scope(0):
        model = fresh_head('S4', width).to('cuda:0')
        optimizer = optimizer_for(model)
        model.load_state_dict(checkpoint['model'], strict=True)
        optimizer.load_state_dict(checkpoint['optimizer'])
        restore_rng(checkpoint['RNG'])
        stream = CPUActorRNG(checkpoint['CPU_sampler_RNG'])
        pairs = ((model.state_dict(), 'model'), (optimizer.state_dict(), 'optimizer'),
                 (capture_rng(), 'RNG'), (stream.state(), 'CPU_sampler_RNG'))
        if any(semantic_digest(value) != semantic_digest(checkpoint[field]) for value, field in pairs):
            raise RuntimeError('Cold model, Adam, or RNG differs')
        parity = None
        if is_pre_update:
            model._checkpoint_safe_point = fixed.verify
            parity = tr17_rl_core.audit_recurrent_rollout(model, state['pending'], 63, 1e-4)
            if parity != metrics['input_parity']:
                raise RuntimeError('Cold full-input parity gate differs')
    fixed.verify(force=True, phase='representative_cold_restore')
    durable_json(job / f'cold-restore-{generation:06}.json', {
        'identity': identity, 'pid': os.getpid(), 'generation': generation, 'model_Adam_all_RNG_exact': True,
        'state_sha256': bundle['descriptor']['checkpoint_sha256'], 'pending_complete_decisions': len(state['pending']),
        'full_input_parity': parity, 'elapsed_seconds': time.monotonic() - started})


def run_regular_lifecycle(path):
    p, _, job = load_parameters(path)
    if workload(p)[0] != REGULAR_UPDATE:
        raise ValueError('Wrong workload for the representative supervisor')
    identity = invocation(job)
    started = time.monotonic()
    started_cpu = cpu_seconds()

    def worker(args, cutoff):
        remaining = cutoff - time.time()
        if remaining <= 0:
            raise TimeoutError('Original representative service deadline reached')
        subprocess.run([sys.executable, '-B', __file__, *args, str(path)], check=True, timeout=remaining)

    worker(['--native'], p['work_deadline_unix'])
    metrics = read_json(job / 'metrics.json')
    timing = read_json(job / 'phase-timing-main.json')
    generations = metrics['cold_recovery_generations']
    if metrics['service_identity'] != identity or len(generations) != 2 or generations[0] >= generations[1]:
        raise ValueError('Representative update did not yield two distinct complete recovery points')
    cold = []
    for generation in generations:
        worker(['--cold', str(generation)], p['deadline_unix'] - 65)
        cold.append(read_json(job / f'cold-restore-{generation:06}.json'))
    if len({timing['pid'], cold[0]['pid'], cold[1]['pid']}) != 3:
        raise RuntimeError('Expected distinct native and cold processes')
    durable_json(job / 'REGULAR_LIFECYCLE.json', {
        'identity': identity, 'native_pid': timing['pid'], 'cold_restores': cold, 'complete': True,
        'GPU_workload_has_scientific_credit': False, 'wall_seconds_before_archive': time.monotonic()-started,
        'CPU_process_and_child_seconds': cpu_seconds()-started_cpu})


if __name__ == '__main__':
    path = Path(sys.argv[-1])
    if len(sys.argv) == 4 and sys.argv[1] == '--cold':
        cold_restore(path, int(sys.argv[2]))
    elif len(sys.argv) == 2 and workload(read_json(path))[0] == REGULAR_UPDATE:
        run_regular_lifecycle(path)
    else:
        run(path)
