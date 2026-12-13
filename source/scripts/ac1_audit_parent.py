"""Check the immutable A archive before its focused opponent continuation."""
from pathlib import Path
import time

from ac1_prepare import AUTONOMY, BASE, PARENT_RUN, ROOT, ref
from ptcg_lab.framework_v2_training import semantic_digest
from ptcg_lab.io import atomic_json, read_json, utcnow
from ptcg_lab.pb2_parent import original_object


def main():
    began = time.monotonic()
    state_path = AUTONOMY / 'state.json'
    state = read_json(state_path)
    if state['active_run_id'] or state['active_job'] or (AUTONOMY / 'job.lock').exists():
        raise RuntimeError('Parent audit must run under the idle sole controller')
    phase = state['forward_phases']['AC1']
    protocol = read_json(ROOT / phase['protocol']['path'])
    parent = ROOT / 'runs' / PARENT_RUN
    seal_path = ROOT / protocol['parent_full_state']['path']
    assert ref(seal_path) == protocol['parent_full_state']
    seal = read_json(seal_path)
    audit_path = ROOT / seal['full_CPU_archive_proof']['path']
    assert ref(audit_path) == seal['full_CPU_archive_proof']
    audit = read_json(audit_path)
    catalog_path = audit_path.with_name('verified-archive-catalog.json')
    catalog = read_json(catalog_path)
    assert catalog['all_full_raw_and_encoded_SHA256_verified']
    point = seal['latest_point']
    assert point == audit['latest_point']
    index = parent / 'remote-results/recovery-v2.json'
    assert ref(index)['sha256'] == audit['source_v2_index_sha256']
    assert read_json(index)['points'][-1] == point
    assert audit['all_full_original_hashes_verified'] and audit['two_recovery_points_retained']
    indexed = {row['sha256']: row for row in catalog['objects']}
    model = original_object(ROOT, indexed[point['model']['object']['sha256']])
    tail = original_object(ROOT, indexed[point['tail']['sha256']])
    full = {**model, **tail}
    expected = full.pop('state_semantic_sha256')
    full.pop('v2_reference_map', None)
    assert semantic_digest(full) == expected == audit['full_state_semantic_sha256']
    assert full['version'] == 4 and full['model_state_revision'] == 217
    assert full['unique_PPO_trained_decisions'] == protocol['parent_stage_unique']
    assert full['next_series_id'] == point['cursor']['next_series_id'] == 154
    assert not full.get('partial_ppo') and not full['archive_state']['live_expected']
    assert full['optimizer']['state'] and full['rng']['cuda'] and full['cpu_sampler_rng'].numel()
    receipt = BASE / 'PARENT_RESTORE_AUDIT.json'
    if receipt.exists():
        raise FileExistsError(receipt)
    seconds = time.monotonic() - began
    atomic_json(receipt, {'at': utcnow(), 'source': protocol['parent_full_state'], 'source_index': ref(index),
                          'archive_catalog': ref(catalog_path), 'latest_commit': point['commit_id'],
                          'actor_critic_Adam_all_rng_and_cursor_digest': expected,
                          'model_version': 4, 'model_revision': 217, 'parent_stage_unique': 32810,
                          'source_cursor': 154, 'pending_decisions': 0, 'local_CPU_seconds': seconds,
                          'new_optimizer_steps': 0})
    state['budget_used']['cpu_job_wall_hours'] += seconds / 3600
    phase['parent_restore_audit'] = ref(receipt)
    atomic_json(state_path, state)
    print(f'Original A v4/rev217 complete restored state verified in {seconds:.1f}s.')


if __name__ == '__main__':
    main()
