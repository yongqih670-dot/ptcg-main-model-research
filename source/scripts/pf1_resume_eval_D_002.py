"""Apply the bounded evaluation memory repair and continue at the first missing BO3."""
from datetime import datetime
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'scripts')]
from ptcg_lab.io import atomic_json, read_json, sha256, utcnow
from scripts.pf1_sequence import LP, SP, main as sequence, ref, save, state
from pf1_recover_eval_D_002 import OUTPUT, RUN, SUPPORT

CHANGED = {
    'ptcg_lab/evaluate.py',
    'scripts/pf1_evaluation_worker.py',
    'scripts/pb2_hdd4_artifact_job.py',
}


def main():
    s, h = state()
    assert not s['active_run_id'] and not s['active_job'] and not h['finite_executor']
    assert not (ROOT/'research/autonomy/job.lock').exists()
    archive = read_json(SUPPORT/'ORIGINAL_ARCHIVE_RECOVERED.json')
    observation = read_json(SUPPORT/'ORIGINAL_TERMINAL_AND_DELTA_MANIFEST.json')
    assert archive['source_run_id'] == RUN and archive['original_complete_BO3'] == 816
    assert observation['service']['Result'] == 'oom-kill' and not observation['service']['ControlGroup']
    assert h['evaluation_progress']['D']['series_returned'] == 816 and archive['schedule'] == h['evaluation_schedule']
    assert sha256(ROOT/archive['canonical_journal']['path']) == archive['canonical_journal']['sha256']
    assert sha256(ROOT/archive['preserved_original_failed_attempt']['path']) == archive['preserved_original_failed_attempt']['sha256']

    # The transfer started before the archive filter was written. Preserve the
    # incomplete file in the original evidence, and remove only its stage link.
    incomplete = 'episode-00816.json.tmp'
    assert observation['files'][incomplete]['bytes'] == 0
    evidence = SUPPORT/'original-output-delta'/incomplete
    staged_link = OUTPUT/incomplete
    assert evidence.is_file() and sha256(evidence) == observation['files'][incomplete]['sha256']
    if staged_link.exists():
        assert not staged_link.is_symlink() and staged_link.samefile(evidence)
        staged_link.unlink()

    regression = SUPPORT/'CPU_MEMORY_REPAIR_REGRESSION.json'
    checks = read_json(regression)
    assert checks['replay_fixture']['unchanged_serialization_byte_for_byte']
    assert checks['fixture_completed_BO3_IDs_in_three_batches'] == list(range(65))
    server_replay = SUPPORT/'ACTUAL_SERVER_REPLAY_EXPORT_CODE_MATCH.json'
    assert read_json(server_replay)['original_server_toJSON_matches_local_exact_fixture_method_AST']
    delta_archive = SUPPORT/'LOCAL_DELTA_ARCHIVE_FIXTURE.json'
    assert read_json(delta_archive)['passed']
    old = {row['path']: row for row in h['source_hashes']}
    new = {path: ref(ROOT/path) for path in old.keys() | CHANGED}
    assert {path for path in new if old.get(path) != new[path]} == CHANGED
    for path in CHANGED:
        compile((ROOT/path).read_bytes(), path, 'exec')

    before = SUPPORT/'before-resume'
    before.mkdir(exist_ok=False)
    for path in (SP, LP):
        (before/path.name).write_bytes(path.read_bytes())
    receipt = SUPPORT/'FORWARD_MEMORY_REPAIR_ACCEPTED.json'
    already = sum(row['seconds'] for row in h['support_costs'] if row['kind']=='D_002_same_original_raw_delta_archive_recovery')
    elapsed = max(0, time.time() - datetime.fromisoformat('2026-11-19T10:09:25+00:00').timestamp() - already)
    atomic_json(receipt, {
        'at': utcnow(), 'original_archive': ref(SUPPORT/'ORIGINAL_ARCHIVE_RECOVERED.json'),
        'original_terminal_observation': ref(SUPPORT/'ORIGINAL_TERMINAL_AND_DELTA_MANIFEST.json'),
        'CPU_regression': ref(regression), 'incomplete_replay_only_in_original_evidence': ref(evidence),
        'server_replay_serializer_binding': ref(server_replay),
        'delta_return_regression': ref(delta_archive),
        'memory_repair': 'Serialize the finished official replay without copying its state tree. Run up to 32 complete BO3 per child.',
        'original_service_peak_bytes': int(observation['service']['MemoryPeak']),
        'original_service_memory_max_bytes': int(observation['service']['MemoryMax']),
        'new_PF1_evaluation_job_memory_max_bytes': 12*2**30, 'same_CPU_cores': 2,
        'host_MemAvailable_rechecked_at_job_launch': True,
        'return_only_new_result_and_replay_bytes_plus_complete_journal': True,
        'start_at_first_missing_series_id':816, 'old_failure_and_cost_retained':True,
        'unchanged_frozen_schedule': h['evaluation_schedule'],
        'previous_source_hashes': [old[path] for path in sorted(CHANGED) if path in old],
        'forward_source_hashes': [new[path] for path in sorted(CHANGED)],
        'additional_CPU_preparation_seconds_excluding_recovery':elapsed,
    })
    h['source_hashes'] = [new[path] for path in old] + [new[path] for path in sorted(new.keys()-old.keys())]
    h['D_002_oom_forward_repair'] = ref(receipt)
    h['CPU_seconds_charged'] += elapsed
    s['budget_used']['cpu_job_wall_hours'] += elapsed/3600
    h['support_costs'].append({'at':utcnow(),'kind':'D_002_OOM_diagnosis_and_forward_repair','seconds':elapsed,'new_raw':0,'new_science':0})
    save(s)
    sequence()


if __name__ == '__main__':
    main()
