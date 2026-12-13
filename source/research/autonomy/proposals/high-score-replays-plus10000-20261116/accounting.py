"""Terminal accounting only; frozen science and controller ownership are preserved."""
import copy
import json
import os
from pathlib import Path
import shutil
import sys
import expand as e
import acquire as a

def ref(path):
    return e.reference(path)

def reconcile(report, charge):
    applied = a.TASK / 'ACCOUNTING_APPLIED.json'
    if applied.exists():
        return a.read(applied)
    lock = a.ROOT / 'research/autonomy/job.lock'
    identity = {'run_id': 'high-score-replays-plus10000-20261116-accounting-only', 'pid': os.getpid(),
                'created_at': a.now(), 'job_kind': 'terminal_data_accounting_only',
                'no_scientific_controller_claim': True}
    # This short critical section uses the existing common job lock. It never
    # occupies or changes active_run_id, active_job, owner, science or next_action.
    if lock.exists():
        import psutil
        prior = a.read(lock)
        assert prior['run_id'] == 'high-score-replays-plus10000-20261116-data-parse'
        if psutil.pid_exists(prior['pid']):
            assert abs(psutil.Process(prior['pid']).create_time()-prior['process_created']) >= 1, 'Owned data parser still active'
        a.save(a.TASK / 'TERMINAL_SLOT_TRANSFER.json', {'at': a.now(), 'from': prior, 'to': identity,
            'completed_owned_data_job_to_its_terminal_accounting_only': True})
        a.save(lock, identity)
    else:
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
        assert used['raw_replay_download_gib']+raw/2**30 <= policy['budget']['raw_replay_download_gib_max'] == report['cumulative_download_limit_GiB']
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
            'phase': 'PUBLIC_HIGH_SCORE_REPLAYS_PLUS10000_20261116', 'artifact_id': 'high-score-replays-plus10000-20261116',
            'raw_bytes_charged': raw, 'receipt': record,
            'basis': 'All seven official packages charged at full uncompressed source sizes, including existing duplicate IDs and all failed attempts',
            'direct_only': True, 'new_scientific_raw': 0})
        state.setdefault('external_data_preparation_accounting', []).append({
            'at': a.now(), 'artifact_id': 'high-score-replays-plus10000-20261116', 'CPU_seconds': cpu,
            'GPU_seconds': 0, 'cost': report['cost'], 'receipt': record,
            'workspace_observed_bytes': observed, 'workspace_receipt_reserve_bytes': 2*2**20})
        state.setdefault('public_replay_data_deliveries', {})['high-score-replays-plus10000-20261116'] = record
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


