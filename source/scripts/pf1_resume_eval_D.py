"""Bind the D setup repair and continue the original frozen evaluation."""
from datetime import datetime
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ptcg_lab.io import atomic_json, read_json, sha256, utcnow
from scripts.pf1_sequence import BASE, LP, SP, main as sequence, ref, save

SUPPORT = BASE / 'D-001-staging-recovery-20261119'
SOURCE = '20261119T074044Z_pf1-eval_D_001_d039ac'
CHANGED = {
    'scripts/pf1_hdd4.py',
    'scripts/pf1_sequence.py',
    'scripts/pb2_hdd4_artifact_job.py',
}


def main():
    state = read_json(SP)
    phase = state['forward_phases']['PF1']
    assert all(phase['arms'][arm]['complete'] for arm in ('S3', 'S4'))
    assert not state['active_run_id'] and not state['active_job'] and not phase['finite_executor']
    assert not (ROOT / 'research/autonomy/job.lock').exists()
    assert phase['last_evaluation_run_id'] == SOURCE
    assert phase['evaluation_progress']['D']['series_returned'] == 410
    evidence_path = SUPPORT / 'ACTUAL_FAILED_SETUP_AND_REMOTE_INPUTS.json'
    evidence = read_json(evidence_path)
    assert evidence['run_id'] == SOURCE and evidence['new_original_BO3'] == 0
    assert not evidence['active_project_services'] and not evidence['matching_project_workers']
    assert not evidence['missing_or_different_files']
    attempt_path = ROOT / 'runs' / SOURCE / 'attempts.json'
    attempt = read_json(attempt_path)[0]
    assert sha256(attempt_path) == evidence['failed_attempt_sha256'] and attempt['result'] == 'failed'

    prior = evidence['original_series']
    journal = BASE / 'eval-D/series.jsonl'
    assert sha256(journal) == prior['sha256']
    with journal.open('rb') as stream:
        assert sum(1 for _ in stream) == 410
    original_root = Path(prior['path']).parent
    verified = {row['path']: row for row in evidence['verified_original_remote_files']}
    original_files = {}
    for path in journal.parent.rglob('*'):
        if path.is_file() and path != journal:
            rel = (original_root / path.relative_to(journal.parent)).as_posix()
            original_files[rel] = {'path': rel, 'bytes': path.stat().st_size, 'sha256': sha256(path)}
    assert original_files == verified and len(verified) == 1231

    schedule_ref = ref(BASE / 'EVAL_SCHEDULE_FROZEN.json')
    assert phase['evaluation_schedule'] == schedule_ref
    schedule = read_json(ROOT / schedule_ref['path'])
    for arm in ('S3', 'S4'):
        endpoint = phase['arms'][arm]['endpoint']
        assert endpoint == ref(ROOT / endpoint['path']) == schedule['policies'][arm]['head']
    old = phase['source_hashes']
    new = [ref(ROOT / row['path']) for row in old]
    actual = {a['path'] for a, b in zip(old, new) if a != b}
    assert actual == CHANGED
    for path in CHANGED:
        compile((ROOT / path).read_bytes(), path, 'exec')

    before = SUPPORT / 'before'
    before.mkdir(exist_ok=False)
    for path in (SP, LP, attempt_path):
        (before / path.name).write_bytes(path.read_bytes())
    prep_seconds = time.time() - datetime.fromisoformat('2026-11-19T08:05:40+00:00').timestamp()
    repair = SUPPORT / 'STAGING_REPAIR_ACCEPTED.json'
    atomic_json(repair, {
        'at': utcnow(), 'source': ref(evidence_path), 'failed_attempt': ref(attempt_path),
        'original_failed_CPU_seconds_retained': attempt['counted_execution_seconds'],
        'original_BO3_reused': 410, 'new_BO3_in_failed_setup': 0,
        'original_server_files_verified': len(verified), 'old_source_prefix': original_root.as_posix(),
        'renamed_destination': journal.parent.relative_to(ROOT).as_posix(),
        'mutable_journal_staged_from_local_bytes': True,
        'candidate_head_inputs_bound_to_frozen_schedule': True,
        'frozen_schedule': schedule_ref, 'new_engineering_raw': 0,
        'previous_source_hashes': [row for row in old if row['path'] in CHANGED],
        'forward_source_hashes': [row for row in new if row['path'] in CHANGED],
        'CPU_preparation_seconds': prep_seconds,
    })
    phase['source_hashes'] = new
    phase['D_001_staging_recovery'] = ref(repair)
    phase['CPU_seconds_charged'] += prep_seconds
    state['budget_used']['cpu_job_wall_hours'] += prep_seconds / 3600
    phase['support_costs'].append({'at': utcnow(), 'kind': 'D_001_setup_diagnosis_and_staging_repair', 'seconds': prep_seconds, 'new_raw': 0, 'new_science': 0})
    state['next_action'] = 'Continue the frozen D/S3/S4 evaluation from the original 410 archived D BO3, then report and stop.'
    save(state)
    sequence()


if __name__ == '__main__':
    main()
