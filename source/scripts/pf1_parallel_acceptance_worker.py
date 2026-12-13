"""One bounded, zero-credit PF1 replay through the fixed-pool background service."""
import gzip
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'scripts'))

import numpy as np
import torch

from ptcg_lab.fixed_cuda import FixedCUDA, gpu_plan
from ptcg_lab.framework_v2_training import semantic_digest
from ptcg_lab.io import read_json, sha256
from ptcg_lab.parallel_ppo import ParallelPPO
from ptcg_lab.pf1_background import BackgroundPublications, SERVER_SCHEMA, durable_json, invocation, sync_path, verify_bundle, verify_rollout
from ptcg_lab.pf1_checkpoint import capture_rng, restore_rng
from ptcg_lab.pf1_cpu_quota import PER_GPU_QUOTA, check_cpu_headroom, worker_cpu_receipt
from ptcg_lab.pf1_policy import fresh_head, optimizer_for
from ptcg_lab.server_workspace import inside, owned_root
from ptcg_lab.tensor_io import atomic_torch_save
from ptcg_lab.tr17_rl_core import audit_recurrent_rollout, ppo_step
from ptcg_lab.tr17_policy_extensions import complete_sequences
from ptcg_lab.tr17_sampling import CPUActorRNG


def need(condition, reason):
    if not condition:
        raise RuntimeError(reason)


def load(path):
    return torch.load(path, map_location='cpu', weights_only=False)


def maximum_difference(a, b):
    if torch.is_tensor(a):
        need(torch.is_tensor(b) and a.shape == b.shape and a.dtype == b.dtype, 'Tensor schema differs')
        return float((a.detach().cpu().double() - b.detach().cpu().double()).abs().max()) if a.numel() else 0.
    if isinstance(a, dict):
        need(a.keys() == b.keys(), 'Dictionary schema differs')
        return max((maximum_difference(a[k], b[k]) for k in a), default=0.)
    if isinstance(a, (tuple, list)):
        need(len(a) == len(b), 'Sequence size differs')
        return max((maximum_difference(x, y) for x, y in zip(a, b)), default=0.)
    need(a == b, 'Non-tensor state differs')
    return 0.


def segment(parameters, stage):
    job = Path(parameters['job'])
    identity = invocation(job)
    cards = gpu_plan(parameters)
    check_quota = parameters.get('parallel_cpu_profile') == PER_GPU_QUOTA
    cpu_receipt = None
    if check_quota:
        check_cpu_headroom(parameters)
        cpu_receipt = worker_cpu_receipt(parameters, identity)
        durable_json(job / f'cpu-quota-segment-{stage}.json', cpu_receipt)
    # Job-private hard links bind the sources used by each process.
    inputs = ROOT / 'acceptance-input'
    fixture_path = inputs / 'fixture.pt'
    need(sha256(fixture_path) == parameters['fixture_sha256'], 'Frozen fixture SHA differs')
    initial = load(fixture_path)
    rows = initial['rollouts']
    binding = {'arm': 'S4', 'engineering_only': True, 'fixture_sha256': parameters['fixture_sha256'],
               'comparison_mode': parameters['comparison_mode'], 'parallel_gpu_plan': cards}
    if check_quota:
        binding['CPU_cores'] = parameters['CPU_cores']
        binding['parallel_cpu_profile'] = PER_GPU_QUOTA
    durable = []
    old = initial
    if stage:
        for generation in range(1, stage + 2):
            path = job / 'prediction-server-receipts' / f'{generation:06}.json'
            receipt = read_json(path)
            need(receipt['schema'] == SERVER_SCHEMA and receipt['identity'] == identity and
                 receipt['bundle']['descriptor']['binding'] == binding, 'Cold receipt identity differs')
            durable.append(receipt)
        bundle = durable[-1]['bundle']
        package = inside(job, job / bundle['relative_path'])
        verify_bundle(package, bundle, package.with_suffix('.pt'))
        old = load(package.with_suffix('.pt'))
    torch.set_num_threads(1)
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.use_deterministic_algorithms(True)
    samples = []
    library = ROOT / 'fixed_cuda_arena.so'
    need(sha256(library) == parameters['arena_sha256'], 'Fixed CUDA library SHA differs')

    def record(event):
        with (job / f'arena-segment-{stage}.jsonl').open('a', encoding='utf-8') as stream:
            stream.write(json.dumps(event) + '\n')
            stream.flush()
            os.fsync(stream.fileno())

    smoke = parameters.get('smoke_only', False)
    fixed = FixedCUDA(cards, library, lambda stamp, obs: samples.append({'monotonic': stamp, 'cards': obs}), record)
    if smoke or (check_quota and stage == 0):
        fixed.verify_probe_tensors()
    models = []
    for rank in range(len(cards)):
        with fixed.scope(rank):
            models.append(fresh_head('S4', initial['prediction_width']).to(f'cuda:{rank}'))
    model = models[0]
    with fixed.scope(0):
        model.load_state_dict(old['model'], strict=True)
        optimizer = optimizer_for(model)
        optimizer.load_state_dict(old['optimizer'])
    torch.cuda.manual_seed_all(20261120)
    restore_rng(old['RNG'])
    stream = CPUActorRNG(old['CPU_sampler_RNG'])
    need(semantic_digest(model.state_dict()) == semantic_digest(old['model']) and
         semantic_digest(optimizer.state_dict()) == semantic_digest(old['optimizer']) and
         semantic_digest(stream.state()) == semantic_digest(old['CPU_sampler_RNG']), 'Restore is not exact')
    if stage:
        need(semantic_digest(capture_rng()) == semantic_digest(old['RNG']), 'Restored full RNG differs')
    state = old['state']
    pub = BackgroundPublications(job, job, binding, model, optimizer, stream, parameters, identity)
    if durable:
        pub.last_ack = durable[-1]['server_committed_monotonic']
        pub.latest = pub.durable_bundle = durable[-1]['bundle']
        pub.generation = pub.last_acked = pub.latest['generation']
        pub.timeline = [{'generation': i['bundle']['generation'], 'SERVER_DURABLE_monotonic': i['server_committed_monotonic'],
                         'local_archive_pending': True} for i in durable]

    last_cpu_check = time.monotonic()

    def health():
        nonlocal last_cpu_check
        pub.check()
        fixed.verify()
        if check_quota and time.monotonic() - last_cpu_check >= 10:
            check_cpu_headroom(parameters)
            worker_cpu_receipt(parameters, identity)
            last_cpu_check = time.monotonic()
        need(time.time() < parameters['work_deadline_unix'], 'Engineering work deadline reached')

    fixed.verify(force=True, phase='after_model_adam_load')
    if stage == 0 and not smoke:
        archive = job / 'replay-originals'
        archive.mkdir(mode=0o700)
        for row in rows:
            name = f"{row['series_id']:06}.pt"
            compressed = archive / (name + '.gz')
            original = archive / name
            os.link(inputs / (name + '.gz'), compressed)
            with gzip.open(compressed, 'rb') as source, original.open('xb') as target:
                shutil.copyfileobj(source, target, 262144)
                target.flush()
                os.fsync(target.fileno())
            pub.keep_rollout({**row, 'relative_path': compressed.relative_to(job).as_posix(),
                              'original_source_relative_path': original.relative_to(job).as_posix()})
        begin = time.monotonic()
        model._checkpoint_safe_point = health
        with fixed.scope(0):
            parity = audit_recurrent_rollout(model, state['pending'], 63, 1e-4)
        model._checkpoint_safe_point = None
        durable_json(job / 'input-parity.json', {**parity, 'seconds': time.monotonic() - begin})
        pub.publish(state, force=True)
        ready = time.monotonic()
        durable_json(job / 'disconnect-ready.json', {'identity': identity, 'monotonic': ready, 'pid': os.getpid()})
        while time.monotonic() < ready + 20:
            health()
            time.sleep(.2)
    learner = ParallelPPO(models, optimizer, fixed.scope) if len(cards) > 1 else None

    def step(index):
        health()
        ids = initial['batches'][index]
        batch = [state['pending'][i] for i in ids]
        adv, ret = initial['advantages'][ids], initial['returns'][ids]
        params = [p for group in optimizer.param_groups for p in group['params']]
        before_steps = [optimizer.state[p]['step'].item() for p in params]
        before = time.monotonic()
        if learner:
            metrics = learner.step(batch, adv, ret, 63, health, fixed.verify_allocations)
        else:
            with fixed.scope(0), torch.autograd.set_multithreading_enabled(False):
                model._checkpoint_safe_point = health
                try:
                    metrics = ppo_step(model, optimizer, batch, adv, ret, 63, target_kl=.02)
                finally:
                    model._checkpoint_safe_point = None
                torch.cuda.synchronize(0)
        fixed.verify_allocations(phase=f'after_PPO_batch_{index}')
        need(not metrics['skipped_for_kl'], 'Frozen minibatch hit the KL gate')
        if learner:
            per_card = metrics['parallel_decisions_per_card']
            need(len(per_card) == min(len(cards), len(complete_sequences(batch))) and
                 min(per_card) > 0 and sum(per_card) == len(ids), 'Full games did not cover the eligible GPU ranks')
        increments = [optimizer.state[p]['step'].item() - old for p, old in zip(params, before_steps)]
        need(set(increments) == {1}, 'A minibatch must advance each Adam counter exactly once')
        return {**metrics, 'batch': index, 'decisions': len(ids), 'began': before, 'ended': time.monotonic(),
                'adam_increment': 1}

    begin, end = ((0, 2), (2, 4), (4, 5))[stage]
    need(state['replay_offset'] == begin, 'Cold PPO cursor differs')
    result = {'stage': stage, 'pid': os.getpid(), 'identity': identity, 'cold_exact': bool(stage), 'steps': []}
    try:
        if smoke:
            before = semantic_digest(model.state_dict())
            metrics = step(0)
            need(before != semantic_digest(model.state_dict()), 'PPO step left model unchanged')
            fixed.verify(force=True, phase='after_smoke_PPO')
            durable_json(job / 'metrics.json', {'service_identity': identity, 'fixture_sha256': parameters['fixture_sha256'],
                         'kernel_quota': cpu_receipt, 'small_tensors_and_pools_verified': True, 'model_adam_and_cpu_rng_restored': True,
                         'positive_PPO': metrics, 'arena_observations': samples, 'science_credit': 0, 'complete': True})
            return
        for index in range(begin, end):
            metrics = step(index)
            result['steps'].append(metrics)
            if index == begin and stage:
                warm = load(job / f'warm-next-{stage - 1}.pt')
                diff_model = maximum_difference(model.state_dict(), warm['model'])
                diff_adam = maximum_difference(optimizer.state_dict(), warm['optimizer'])
                need(max(diff_model, diff_adam) <= 5e-6 and
                     semantic_digest(capture_rng()) == warm['RNG_digest'], 'Cold next-step parity exceeds gate')
                result['cold_next'] = {'model_max_abs': diff_model, 'Adam_max_abs': diff_adam, 'all_RNG_exact': True}
            state['optimizer_steps'] += 1
            state['replay_offset'] += 1
        pub.publish(state, force=True)
        if stage < 2:
            result['warm_shadow_step'] = step(end)
            atomic_torch_save(job / f'warm-next-{stage}.pt', {'model': model.state_dict(), 'optimizer': optimizer.state_dict(),
                              'RNG_digest': semantic_digest(capture_rng())}, replace=False)
        fixed.verify(force=True, phase='segment_end')
        durable_json(job / f'segment-{stage}.json', {**result, 'arena_observations': samples,
                     'kernel_quota': cpu_receipt, 'checkpoint_bundle': pub.latest, 'science_credit': 0})
    finally:
        if learner:
            learner.close()


def run(path):
    parameters = read_json(path)
    project = owned_root(parameters['project_root'], parameters['project_id'])
    job = inside(project, parameters['job'])
    need(ROOT == job / 'control' and Path(path) == job / 'parameters.json', 'Replay entry path differs')
    smoke = parameters.get('smoke_only', False)
    limit = parameters['job_seconds_max']
    mode = parameters['comparison_mode']
    allowed = {'single': (720, 900), 'dual': (720, 900), 'triple': (600,)}
    need(parameters['engineering_only'] is True and
         (limit == 180 and mode == 'dual' if smoke else limit in allowed.get(mode, ())),
         'Only the frozen engineering probe or comparison is permitted')
    identity = invocation(job)
    durable_json(job / 'parallel-worker-identity.json', identity)
    for stage in range(1 if smoke else 3):
        remaining = parameters['work_deadline_unix'] - time.time()
        need(remaining > 15, 'No remaining segment allowance')
        subprocess.run([sys.executable, '-B', __file__, path, str(stage)], check=True, timeout=remaining)
    if smoke:
        return
    segments = [read_json(job / f'segment-{stage}.json') for stage in range(3)]
    need(len({item['pid'] for item in segments}) == 3, 'Cold restore did not use fresh processes')
    durable_json(job / 'metrics.json', {'segments': segments, 'checkpoint_bundle': segments[-1]['checkpoint_bundle'],
                  'service_identity': identity, 'complete': True, 'science_credit': 0, 'local_archive_pending': True,
                  'comparison_mode': parameters['comparison_mode'], 'fixture_sha256': parameters['fixture_sha256']})


if __name__ == '__main__':
    if len(sys.argv) == 3:
        segment(read_json(sys.argv[1]), int(sys.argv[2]))
    else:
        run(sys.argv[1])
