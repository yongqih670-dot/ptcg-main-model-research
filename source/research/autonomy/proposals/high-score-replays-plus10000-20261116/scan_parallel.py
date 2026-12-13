"""One bounded data job with four ordinary local CPU parsing workers."""
from concurrent.futures import ProcessPoolExecutor
import collections
import json
import os
from pathlib import Path
import time
import zipfile

import expand as e
import source_checks as checks


def main():
    import psutil
    parent = psutil.Process()
    cores = parent.cpu_affinity()[:4]
    assert len(cores) == 4
    parent.cpu_affinity(cores)
    if os.name == 'nt':
        parent.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    policy = e.read(e.ROOT / 'research/autonomy/policy.json')
    assert 4 <= policy['execution']['cpu_workers_initial'] <= policy['execution']['cpu_workers_max']
    transition = e.read(e.TASK / 'COST_scan_sequential_transition.json')
    state = e.read(e.ROOT / 'research/autonomy/state.json')
    assert transition['CPU_job_wall_seconds']+3600 <= policy['execution']['job_wall_hours_max']*3600
    assert state['budget_used']['cpu_job_wall_hours']+transition['accounted_CPU_seconds']/3600+4 <= policy['budget']['cpu_job_wall_hours_max']-policy['budget']['cpu_job_wall_hours_reserved_final']
    frozen = e.read(e.TASK / 'FROZEN_MANIFEST.json')
    ledger = e.read(e.TASK / 'DOWNLOAD_ACCOUNTING.json')
    target = e.TASK / 'SOURCE_QUALITY_INDEX.json'
    original = e.read(target)
    rows = original['rows']
    done = {r['episode_id'] for r in rows}
    seen = {r['step_payload_sha256']: r['episode_id'] for r in rows if r.get('step_payload_sha256')}
    ranks = {r['teamName']: r['snapshot_rank'] for r in e.read(e.TASK / 'PUBLIC_TOP100.json')['submissions']}
    protected = e.read(e.PREVIOUS / 'PROTECTED_PARTITIONS.json')['display_name_proxies']
    tasks = []
    for package in frozen['packages']:
        source = ledger['completed'][package['date']]
        path = e.ROOT / source['path']
        assert e.digest(path) == source['sha256']
        metadata = {r['episode_id']: r for r in package['episodes']}
        with zipfile.ZipFile(path) as z:
            members = {Path(v.filename).stem: v.filename for v in z.infolist()
                       if v.filename.endswith('.json') and Path(v.filename).stem.isdigit()}
        order = sorted(package['new_source_ids'], key=lambda eid: (-float(metadata[eid]['min_score']), eid))
        small_package = {k: package[k] for k in ('source', 'date', 'dataset_version')}
        tasks.extend((small_package, source, metadata[eid], members[eid]) for eid in order if eid not in done)
    began, worker_cpu = time.monotonic(), 0.
    snapshot = e.TASK / 'SEQUENTIAL_PREFIX_BEFORE_PARALLEL.json'
    assert snapshot.exists()
    start_receipt = {'at': e.now(), 'PID': parent.pid, 'created': parent.create_time(),
        'workers': 4, 'allowed_CPU_indices': cores, 'maximum_wall_seconds': 3600,
        'completed_prefix_reused': len(rows), 'remaining': len(tasks),
        'prefix_sha256': e.digest(snapshot), 'source_checks_sha256': e.digest(e.TASK / 'source_checks.py'),
        'new_scientific_raw': 0, 'GPU_seconds': 0,
        'one_data_job_no_additional_research_controller': True}
    e.save(e.TASK / 'PARALLEL_PROCESS.json', start_receipt)

    def publish():
        good = [r for r in rows if r.get('normal_complete_BO3') and not r.get('duplicate_of_episode_id')]
        result = {**{k: v for k, v in original.items() if k != 'rows'}, 'at': e.now(),
            'complete': len(rows) == frozen['selected_new_unique_sources'], 'processed': len(rows),
            'normal_unique_BO3': len(good), 'invalid_retained': sum(not r.get('normal_complete_BO3') for r in rows),
            'duplicate_step_payloads_retained': sum(bool(r.get('duplicate_of_episode_id')) for r in rows),
            'both_names_in_current_public_top100': sum(len(r.get('public_rank_matches', [])) == 2 for r in good),
            'at_least_one_name_in_current_public_top100': sum(bool(r.get('public_rank_matches')) for r in good),
            'ranked_training_candidates': sum(bool(r.get('public_rank_matches')) for r in good),
            'unique_public_teacher_names': len({n for r in good for n in r['public_teacher_names']}),
            'legal_actor_decisions': sum(r['legal_actor_decisions'] for r in good),
            'old_validation_or_test_teacher_name_overlap': sum(bool(r['old_protected_teacher_name_overlap']) for r in good),
            'source_versions': dict(collections.Counter(str(r.get('module_version')) for r in good)),
            'execution': 'Four CPU data workers; ordered parent performs identical cross-source deduplication',
            'sequential_prefix': e.reference(snapshot), 'rows': rows}
        e.save(target, result)
        return result

    executor = ProcessPoolExecutor(max_workers=4, initializer=checks.initialize,
                                   initargs=(ranks, protected, cores))
    try:
        # map preserves the original frozen package/rating order.
        for row in executor.map(checks.inspect_source, tasks, chunksize=2):
            worker_cpu += row.pop('_worker_CPU_seconds')
            if row.get('normal_complete_BO3'):
                fingerprint = row['step_payload_sha256']
                duplicate = seen.get(fingerprint)
                seen.setdefault(fingerprint, row['episode_id'])
                row['duplicate_of_episode_id'] = duplicate
                row['future_ranked_training_candidate'] = not duplicate and bool(row['public_rank_matches'])
            rows.append(row)
            if len(rows) % 100 == 0:
                result = publish()
                print(json.dumps({k: result[k] for k in ('processed', 'target_new_sources',
                    'normal_unique_BO3', 'invalid_retained', 'at_least_one_name_in_current_public_top100')}), flush=True)
            if time.monotonic()-began > 3500:
                break
    finally:
        executor.shutdown(wait=True, cancel_futures=True)
        result = publish()
        elapsed = time.monotonic()-began
        parent_cpu = sum(parent.cpu_times()[:2])
        e.save(e.TASK / ('COST_parallel_scan_'+time.strftime('%Y%m%dT%H%M%S')+'.json'), {
            'at': e.now(), 'CPU_job_wall_seconds': time.monotonic()-e.START,
            'worker_CPU_seconds': worker_cpu, 'parent_process_CPU_seconds': parent_cpu,
            'accounted_CPU_seconds': max(time.monotonic()-e.START, worker_cpu+parent_cpu),
            'accounting_basis': 'Conservatively charge maximum of job wall and measured aggregate process CPU',
            'workers': 4, 'new_scientific_raw': 0, 'GPU_seconds': 0,
            'accounting_status': 'pending_terminal_reconciliation'})
        print(json.dumps({k: v for k, v in result.items() if k != 'rows'}), flush=True)


if __name__ == '__main__':
    main()
