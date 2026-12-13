"""Isolated controller checks; no real games, model updates, or network calls."""
import copy
import sys
import time
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[6]
sys.path[:0] = [str(ROOT), str(ROOT / 'scripts')]
import hs1_search_handover as handover
import hs1_search_sequence as sequence
from ptcg_lab.io import atomic_json, read_json, read_series, sha256, utcnow

here = Path(__file__).resolve().parent
base = here.parent
source = ROOT / 'runs/20261116T094352Z_hs1-search_native_1060b1'
original_rows = read_series(base / 'native-S0/series.jsonl')
assert len(original_rows) == 334
started = time.perf_counter()


class ExitedProcess:
    pid = 123

    def create_time(self):
        return 456.

    def is_running(self):
        return False


for complete in (False, True):
    # The complete branch uses clearly marked synthetic controller metadata;
    # this fixture is never admitted as scientific game evidence.
    root = ROOT / 'research/hs1-control-checks' / str(time.monotonic_ns()) / ('complete' if complete else 'partial')
    root.mkdir(parents=True, exist_ok=False)
    atomic_json(root / 'FIXTURE_ONLY.json', {'controller_check_only': True, 'scientific_BO3_credit': 0})
    output = root / 'output'
    output.mkdir()
    rows = [{'series_id': i, 'synthetic_controller_fixture_only': True} for i in range(410)] if complete else original_rows
    (output / 'series.jsonl').write_text(''.join(__import__('json').dumps(row) + '\n' for row in rows), encoding='utf-8')
    rid = source.name
    run = root / 'runs' / rid
    run.mkdir(parents=True)
    for name in ('attempts.json', 'remote-terminal.json'):
        (run / name).write_bytes((source / name).read_bytes())
    metrics = copy.deepcopy(read_json(source / 'metrics.json'))
    metrics.update(complete=complete, series_returned=len(rows))
    atomic_json(run / 'metrics.json', metrics)
    schedule_path = root / 'schedule.json'
    schedule_path.write_bytes((base / 'FROZEN_SEARCH_SCHEDULE.json').read_bytes())
    old = {'pid': 123, 'created': 456., 'deadline_unix': 2000000000.}
    config = {'controller_thread_id': 'controller-fixture', 'handover_from': old,
              'handover_wait_deadline_unix': 2000000000., 'deadline_unix': old['deadline_unix'],
              'handover_stop_receipt': 'STOPPED.json', 'handover_source_run': rid,
              'handover_previous_completed_BO3': 333, 'handover_source_completed_segments': 2,
              'settings': {'S0': {'output_folder': 'output'}}, 'sources': [],
              'schedule': {'path': 'schedule.json', 'sha256': sha256(schedule_path)}}
    metrics['schedule'] = config['schedule']
    atomic_json(run / 'metrics.json', metrics)
    state = {'controller_thread_id': 'controller-fixture', 'active_run_id': None, 'active_job': None,
             'forward_phases': {'HS1': {'search_finite_sequence': old, 'last_evaluation_run_id': rid}}}
    if complete:
        state['forward_phases']['HS1']['search_completed'] = {'S0': {'run_id': rid}}
    atomic_json(root / 'research/autonomy/state.json', state)
    atomic_json(root / 'STOPPED.json', {'type': 'AssertionError', 'reason': 'Frozen search source changed'})
    program = root / 'HANDOVER_PROGRAM.json'
    atomic_json(program, config)
    captured = []

    def next_sequence():
        frozen = read_json(sys.argv[1])
        captured.append(frozen)
        assert not read_json(root / 'research/autonomy/state.json')['forward_phases']['HS1']['search_finite_sequence']

    with patch.object(handover, 'ROOT', root), patch.object(handover.psutil, 'Process', return_value=ExitedProcess()), \
            patch.object(sequence, 'main', next_sequence), patch.object(sys, 'argv', ['handover', str(program)]):
        handover.main()
    assert len(captured) == 1
    if complete:
        assert captured[0]['partial_resume'] == {}
    else:
        assert captured[0]['partial_resume']['S0']['completed_BO3'] == 334
    assert read_json(root / 'HANDOVER_ACCEPTED.json')['actual_S0_BO3'] == len(rows)

atomic_json(here / 'HANDOVER_CHECKS_PASSED.json', {
    'at': utcnow(), 'passed': True,
    'cases': ['Actual334 partial segment without search_completed key resumes remaining76',
              'Synthetic completed-controller branch skips S0 and keeps S1/S2'],
    'no_real_games_optimizer_steps_or_network': True,
    'wall_seconds': time.perf_counter() - started,
})
print('PASS: partial and complete controller handovers, no real games rerun')
