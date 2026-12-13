"""Publish readiness only after the real, terminal, zero-update tail GPU check."""
import argparse
import io
from pathlib import Path
import shutil
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ptcg_lab.io import atomic_json, read_json, sha256, utcnow
from ptcg_lab.archive_prefix import canonical_hash
from ptcg_lab.archive_ack import validate_ack
from ptcg_lab.archive_compressed import verify_archive
from ptcg_lab.remote_lease import validate_no_unreconciled_remote


def ref(path):
    return {'path': path.relative_to(ROOT).as_posix(), 'sha256': sha256(path)}


def check(run_id):
    import torch
    from ptcg_lab.volume_interrupted_audit import equal, validate_rng
    from ptcg_lab.ppo_accounting import checkpoint_decisions
    started = time.monotonic()
    sp = ROOT / 'research/autonomy/state.json'
    state = read_json(sp)
    assert not state.get('active_run_id') and not state.get('active_job')
    assert not (ROOT / 'research/autonomy/job.lock').exists()
    validate_no_unreconciled_remote(ROOT, state)
    task = state['research_stage']['engineering_tasks']['TR12_RECOVERY_ACCEPTANCE_002']
    assert task['run_ids'] == [run_id]
    run = ROOT / 'runs' / run_id
    assert run.resolve().parent == ROOT / 'runs'
    cfg = read_json(run / 'config.json')
    assert cfg['hypothesis_id'] == 'TR12_RECOVERY_ACCEPTANCE_002'
    tail = cfg['complete_postcheckpoint_tail']
    source = cfg['source_point']
    m = read_json(run / 'metrics.json')
    attempts = read_json(run / 'attempts.json')
    assert len(attempts) == 1 and attempts[0]['status'] == 'completed'
    assert attempts[0]['exit_code'] == 0 and 0 < attempts[0]['seconds'] <= 1800
    assert m['complete'] and m['engineering_only'] and m['parent_acceptance_passed']
    assert m['optimizer_steps_executed'] == m['new_sampled_decisions'] == m['new_unique_PPO_trained_decisions'] == 0
    assert m['unique_PPO_trained_decisions'] == 73900 and m['full_parent_archive_ACKs_verified']
    assert m['pending_decisions_preserved'] == tail['pending_decisions'] == 104
    assert m['derived_inheritance']['source_point'] == source
    restored = m['derived_GPU_restore']
    assert restored['same_GPU_fresh_process_rng_and_outputs_exact']
    assert restored['sampling_rng_restored_after_probe'] and restored['optimizer_steps_executed'] == 0
    assert restored['model_tensors'] == 127 and restored['optimizer_states'] == 97
    assert restored['pending_decisions'] == 104 and restored['cursor'] == source['cursor']
    progress = m['last_training_progress']
    assert progress['next_series_id'] == 473 and progress['pending_decisions'] == 104
    assert m['gpu_index'] in (4, 5, 6, 7)
    assert m['kernel_final']['cpu.max'] == '300000 100000'
    assert m['kernel_final']['memory.max'] == '34359738368'
    lease = read_json(run / 'remote-job.json')
    validate_no_unreconciled_remote(ROOT, {'remote_job': lease})

    review_ref = state['shared_server_safety']['TR12_volume_entrypoint_review']
    assert sha256(ROOT / review_ref['path']) == review_ref['sha256']
    review = read_json(ROOT / review_ref['path'])
    frozen = read_json(run / 'source-manifest.json')
    for name, digest in review['sources'].items():
        assert sha256(ROOT / name) == digest, name
        assert frozen.get(name, frozen.get(name.replace('/', '\\'))) == digest, name

    archive = run / 'online-archive'
    acks = {}
    for path in sorted((archive / run_id / 'acks').glob('*.json')):
        ack = read_json(path)
        validate_ack(ack, run_id, lease['lease_epoch'], ack['object'], ack['sha256'], ack['bytes'])
        verify_archive(archive, ack)
        if ack['object'] in acks:
            assert acks[ack['object']]['sha256'] == ack['sha256']
        acks[ack['object']] = ack
    assert acks
    index_path = run / 'remote-results/checkpoint-commits/index.json'
    index = read_json(index_path)
    assert index['run_id'] == run_id and index['lease_epoch'] == lease['lease_epoch']
    assert [p['generation'] for p in index['commits']] == [1, 2]
    original = next(x for x in cfg['local_archive_sources'] if x['sha256'] == source['checkpoint']['sha256'])
    saved = torch.load(io.BytesIO(verify_archive(ROOT / original['archive_root'], original['ack'], collect=True)), map_location='cpu', weights_only=False)
    tail_ref = next(x for x in tail['references'] if x['path'].endswith('.pt'))
    tail_data = torch.load(io.BytesIO(verify_archive(archive, acks[tail_ref['path']], collect=True)), map_location='cpu', weights_only=False)
    for point in index['commits']:
        assert canonical_hash({k: v for k, v in point.items() if k != 'commit_id'}) == point['commit_id']
        assert point['cursor'] == {**source['cursor'], 'next_series_id': 473}
        assert sorted(point['pending'], key=lambda r: r['path']) == sorted(tail['references'], key=lambda r: r['path'])
        for item in [point['checkpoint'], point['prefix'], *point['pending']]:
            ack = acks[item['path']]
            assert ack['sha256'] == item['sha256'] and ack['bytes'] == item['bytes']
        data = torch.load(io.BytesIO(verify_archive(archive, acks[point['checkpoint']['path']], collect=True)), map_location='cpu', weights_only=False)
        assert checkpoint_decisions(data) == 73900 and data['version'] == 11 and data['next_series_id'] == 473
        for key in ('model', 'optimizer', 'updates'):
            assert equal(saved[key], data[key]), key
        assert equal(data['rng'], tail_data['rng_after'])
        assert equal(data['cpu_sampler_rng'], tail_data['cpu_sampler_rng_after'])
        validate_rng(data['rng'], data['cpu_sampler_rng'])
    for row in read_json(run / 'remote-results/league.json')['snapshots']:
        assert acks[row['path']]['sha256'] == row['sha256']
    for name in ('phase-timing-controller.json', 'remote-results/phase-timing-train.json'):
        timer = read_json(run / name)
        assert not timer['CUDA_kernel_timing_claimed']
        assert abs(timer['exclusive_partition_residual_seconds']) < .001
    from scripts.run_experiment import artifact_gib
    used = artifact_gib()
    free = shutil.disk_usage(ROOT).free / 2**30
    assert used < 100 and free > 20
    proof = {'at': utcnow(), 'complete': True, 'zero_update_acceptance': ref(run / 'metrics.json'),
             'terminal_receipt': ref(run / 'remote-terminal.json'), 'source_point': source,
             'two_reliable_recovery_points': ref(index_path), 'retained_generations': [1, 2],
             'all_local_ACKs_full_hash_verified': len(acks), 'pending_decisions': 104,
             'next_series_id': 473, 'model_optimizer_and_updates_unchanged': True,
             'complete_tail_RNG_and_CPU_sampler_exact': True,
             'reviewed_sources_equal_actual_run_snapshot': review_ref,
             'actual_wall_seconds': attempts[0]['seconds'], 'local_working_set_GiB': used,
             'local_physical_free_GiB': free, 'no_new_scientific_samples_or_updates': True,
             'earlier_capacity_scan_permission_failure_seconds': 9.0107027,
             'CPU_verification_seconds': time.monotonic() - started + 9.0107027}
    out = ROOT / 'research/autonomy/engineering/TR12-tail-GPU-training-ready.json'
    assert not out.exists(), 'Readiness already published; do not double charge'
    atomic_json(out, proof)
    state['shared_server_safety']['TR12_volume_actual_acceptance'] = ref(run / 'metrics.json')
    task.update(status='completed', completed_at=utcnow(), result_evidence=ref(run / 'metrics.json'))
    state['TR12_training_readiness'] = ref(out)
    recovery = state['forward_phases']['TR12']['interruption_recovery']
    recovery.update(GPU_difference_acceptance_pending=False, training_route_ready=True,
                    GPU_difference_acceptance=ref(out))
    state.update(updated_at=utcnow(), status='ready', current_phase='TR12_TIMED_SEGMENT_002_READY', blocker=None,
                 next_action='Launch only the next fixed TR12 segment with aggregate timing; review real phase costs after terminal/archive acceptance before another segment.')
    state['budget_used']['cpu_job_wall_hours'] += proof['CPU_verification_seconds'] / 3600
    state['budget_used']['new_workspace_artifacts_gib'] = used
    state.setdefault('engineering_events', []).append({'at': utcnow(), 'event': 'TR12_FULL_TAIL_GPU_ACCEPTED',
        'budget_hypothesis_id': 'TR12', 'CPU_seconds': proof['CPU_verification_seconds'], 'evidence': ref(out)})
    atomic_json(sp, state)
    cp = ROOT / 'research/autonomy/latest-continuation.json'
    continuation = read_json(cp)
    continuation.update(at=utcnow(), current_phase=state['current_phase'], active_run_id=None,
        budget_snapshot=state['budget_used'], TR12_training_readiness=ref(out),
        TR12_training_route_ready=True, TR12_archive_and_recovery=recovery, next_action=state['next_action'])
    atomic_json(cp, continuation)
    print({'ready': True, 'proof': ref(out), 'ACKs': len(acks)})


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--run', required=True)
    check(parser.parse_args().run)
