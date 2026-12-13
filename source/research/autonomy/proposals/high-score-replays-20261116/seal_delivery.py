"""Seal the requested acquisition and reconcile only its resource accounting."""
import copy
import datetime
import json
import os
from pathlib import Path
import shutil
import time

import acquire as a


def ref(path):
    return {'path': path.relative_to(a.ROOT).as_posix(), 'sha256': a.digest(path)}


def prepare():
    quality = a.read(a.TASK / 'QUALITY_AUDIT.json')
    assert quality['complete']
    bulk = a.read(a.TASK / 'BULK_DOWNLOAD_ACCOUNTING.json')
    plan = a.read(a.TASK / 'BULK_FROZEN_MANIFEST.json')
    priority = a.read(a.TASK / 'BULK_SOURCE_INDEX.json')
    singles = a.read(a.TASK / 'DOWNLOAD_ACCOUNTING.json')
    assert bulk['complete'] and priority['complete']
    sources = {**singles['completed'], **priority['sources']}
    assert quality['audited_sources'] == len(sources)
    candidates = []
    for row in quality['rows']:
        if row['future_training_candidate']:
            candidates.append({**sources[row['episode_id']], 'quality': row})
    candidate_path = a.TASK / 'FUTURE_TRAINING_CANDIDATES.json'
    a.save(candidate_path, {'at': a.now(), 'sources': candidates, 'count': len(candidates),
        'scientific_training_admitted': False,
        'fresh_frozen_train_validation_test_split_required_before_retraining': True,
        'existing_frozen_models_and_current_search_inputs_unchanged': True,
        'quality_audit': ref(a.TASK / 'QUALITY_AUDIT.json'),
        'ranking_snapshot': ref(a.TASK / 'PUBLIC_TOP100.json')})
    old_ids = set()
    for folder in ('research/public_sources/PB1/replays',
                   'research/autonomy/proposals/PB2-coverage-expansion-20261111/replays'):
        old_ids.update(p.name.split('.')[0] for p in (a.ROOT / folder).glob('[0-9]*.json.gz'))
    downloaded_ids = {r['episode_id'] for p in plan['packages'] for r in p['episodes']}
    downloaded_ids.update(singles['completed'])
    assert not old_ids & downloaded_ids
    http_rows = [json.loads(line) for line in (a.TASK / 'direct-http.jsonl').read_text(encoding='utf-8').splitlines()]
    assert http_rows and all(r['explicit_proxy_used'] is False and r['trust_env'] is False for r in http_rows)
    costs = sorted(a.TASK.glob('PROCESS_COST_*.json')) + sorted(a.TASK.glob('BULK_COST_*.json'))
    measured_job_wall = sum(a.read(p)['CPU_job_wall_seconds'] for p in costs)
    # Early connectivity probes were performed before this acquisition worker
    # existed. Retain an explicit conservative charge, not an observed metric.
    preparation_charge = 600.
    charge = {'at': a.now(), 'measured_CPU_job_wall_seconds': measured_job_wall,
              'unmetered_preregistration_preparation_upper_bound_charged_seconds': preparation_charge,
              'preparation_charge_is_conservative_estimate_not_observed_execution': True,
              'total_CPU_seconds_to_charge': measured_job_wall + preparation_charge,
              'GPU_seconds': 0, 'new_scientific_raw': 0, 'source_receipts': [ref(p) for p in costs]}
    a.save(a.TASK / 'COST_TO_RECONCILE.json', charge)
    report = {'at': a.now(), 'complete': True, 'downloaded_new_unique_BO3_source_files': len(downloaded_ids),
        'official_three_day_package_sources': plan['downloaded_source_target'],
        'additional_earlier_pilot_sources_outside_packages': len(downloaded_ids)-plan['downloaded_source_target'],
        'previous_formal_unique_sources': len(old_ids), 'total_formal_downloaded_unique_sources': len(old_ids | downloaded_ids),
        'selected_sources_audited': quality['audited_sources'], 'future_training_candidates': len(candidates),
        'quality_summary': {k: v for k, v in quality.items() if k not in ('rows', 'teacher_source_appearances')},
        'raw_original_bytes_charged_including_repeated_pilot_downloads': bulk['raw_bytes_charged']+singles['raw_bytes_charged'],
        'actual_download_payload_bytes': sum(r['bytes'] for r in bulk['completed'].values()) +
            sum(r.get('actual_payload_bytes', r['received_raw_bytes']) for r in singles['attempts']),
        'cumulative_download_limit_GiB': 128, 'limit_is_user_project_budget_not_official_Kaggle_quota': True,
        'direct_only': True, 'application_proxy_fallback_used': False,
        'actual_peer_IPs': sorted({r['peer'][0] for r in http_rows if r.get('peer')}),
        'new_scientific_training_started': False,
        'current_frozen_scientific_models_search_and_old_partitions_unchanged': True,
        'requires_new_frozen_holdout_before_retraining': True,
        'authority': ref(a.ROOT / 'research/autonomy/authorizations/public-replay-raw128-20261116.json'),
        'training_candidates': ref(candidate_path), 'cost': ref(a.TASK / 'COST_TO_RECONCILE.json'),
        'bulk_download': ref(a.TASK / 'BULK_DOWNLOAD_ACCOUNTING.json'),
        'single_file_download': ref(a.TASK / 'DOWNLOAD_ACCOUNTING.json')}
    a.save(a.TASK / 'DELIVERY_REPORT.json', report)
    return report, charge


def reconcile(report, charge):
    applied = a.TASK / 'ACCOUNTING_APPLIED.json'
    if applied.exists():
        return a.read(applied)
    lock = a.ROOT / 'research/autonomy/job.lock'
    identity = {'run_id': 'high-score-replays-20261116-accounting-only', 'pid': os.getpid(),
                'created_at': a.now(), 'job_kind': 'terminal_data_accounting_only',
                'no_scientific_controller_claim': True}
    # This short critical section uses the existing common job lock. It never
    # occupies or changes active_run_id, active_job, owner, science or next_action.
    with lock.open('x', encoding='utf-8') as f:
        json.dump(identity, f)
    try:
        import psutil
        state_path = a.ROOT / 'research/autonomy/state.json'
        latest_path = a.ROOT / 'research/autonomy/latest-continuation.json'
        before_bytes, latest_bytes = state_path.read_bytes(), latest_path.read_bytes()
        state, latest = json.loads(before_bytes), json.loads(latest_bytes)
        assert state.get('active_job') is None and state.get('active_run_id') is None
        controller = state['controller_thread_id']
        finite = state.get('forward_phases', {}).get('HS1', {}).get('search_finite_sequence') or {}
        if finite.get('pid') and psutil.pid_exists(finite['pid']):
            p = psutil.Process(finite['pid'])
            assert abs(p.create_time()-finite['created']) >= 1, 'Main finite executor active; defer accounting'
        (a.TASK / 'STATE_BEFORE_ACCOUNTING.json').write_bytes(before_bytes)
        (a.TASK / 'LATEST_BEFORE_ACCOUNTING.json').write_bytes(latest_bytes)
        record = ref(a.TASK / 'DELIVERY_REPORT.json')
        assert not any(r.get('receipt') == record for r in state.get('external_download_accounting', []))
        raw = report['raw_original_bytes_charged_including_repeated_pilot_downloads']
        cpu = charge['total_CPU_seconds_to_charge']
        policy = a.read(a.ROOT / 'research/autonomy/policy.json')
        before_budget = copy.deepcopy(state['budget_used'])
        used = state['budget_used']
        assert used['raw_replay_download_gib']+raw/2**30 <= policy['budget']['raw_replay_download_gib_max'] == 128
        assert used['cpu_job_wall_hours']+cpu/3600 <= policy['budget']['cpu_job_wall_hours_max']-policy['budget']['cpu_job_wall_hours_reserved_final']
        assert shutil.disk_usage(a.ROOT).free > policy['budget']['disk_free_gib_min']*2**30
        observed = sum(p.stat().st_size for p in a.TASK.rglob('*') if p.is_file())
        # Reserve two MiB for this receipt and the small scoped accounting fields.
        growth_charge = observed+2*2**20
        assert used['new_workspace_artifacts_gib']+growth_charge/2**30 <= policy['budget']['new_workspace_artifacts_gib_max']
        used['raw_replay_download_gib'] += raw/2**30
        used['cpu_job_wall_hours'] += cpu/3600
        used['new_workspace_artifacts_gib'] += growth_charge/2**30
        state.setdefault('external_download_accounting', []).append({
            'phase': 'PUBLIC_HIGH_SCORE_REPLAYS_20261116', 'artifact_id': 'high-score-replays-20261116',
            'raw_bytes_charged': raw, 'receipt': record,
            'basis': 'All three package sources charged at full uncompressed source sizes; original pilot repeats retained',
            'direct_only': True, 'new_scientific_raw': 0})
        state.setdefault('external_data_preparation_accounting', []).append({
            'at': a.now(), 'artifact_id': 'high-score-replays-20261116', 'CPU_seconds': cpu,
            'GPU_seconds': 0, 'cost': report['cost'], 'receipt': record,
            'workspace_observed_bytes': observed, 'workspace_receipt_reserve_bytes': 2*2**20})
        state.setdefault('public_replay_data_deliveries', {})['high-score-replays-20261116'] = record
        state['last_external_data_accounting_at'] = a.now()
        assert state['controller_thread_id'] == controller
        latest['budget_snapshot'] = copy.deepcopy(used)
        latest['external_public_data_delivery'] = record
        latest['last_external_data_accounting_at'] = state['last_external_data_accounting_at']
        assert state_path.read_bytes() == before_bytes and latest_path.read_bytes() == latest_bytes
        a.save(latest_path, latest)
        a.save(state_path, state)
        receipt = {'at': a.now(), 'report': record, 'before_budget': before_budget,
                   'after_budget': copy.deepcopy(used), 'CPU_seconds_added': cpu,
                   'raw_bytes_added': raw, 'new_scientific_raw_added': 0,
                   'main_controller_owner_phase_active_job_next_action_and_all_scientific_fields_preserved': True,
                   'state_snapshot_sha256': a.digest(state_path), 'latest_snapshot_sha256': a.digest(latest_path),
                   'only_new_data_accounting_fields_changed': True}
        a.save(applied, receipt)
        return receipt
    finally:
        if lock.exists() and a.read(lock).get('run_id') == identity['run_id']:
            lock.unlink()


if __name__ == '__main__':
    applied = a.TASK / 'ACCOUNTING_APPLIED.json'
    if applied.exists():
        receipt = a.read(applied)
        assert ref(a.TASK / 'DELIVERY_REPORT.json') == receipt['report']
        report = a.read(a.TASK / 'DELIVERY_REPORT.json')
    else:
        report, charge = prepare()
        receipt = reconcile(report, charge)
    print(json.dumps({'downloaded_new_unique_sources': report['downloaded_new_unique_BO3_source_files'],
                      'total_unique_sources': report['total_formal_downloaded_unique_sources'],
                      'future_training_candidates': report['future_training_candidates'],
                      'download_original_GiB_added': receipt['raw_bytes_added']/2**30,
                      'cumulative_raw_GiB': receipt['after_budget']['raw_replay_download_gib'],
                      'CPU_seconds_added': receipt['CPU_seconds_added'],
                      'application_proxy_fallback_used': False}, ensure_ascii=False))
