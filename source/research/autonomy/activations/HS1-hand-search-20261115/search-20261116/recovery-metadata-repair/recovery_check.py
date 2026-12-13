"""Bookkeeping checks using the first actual S0 native row, no games rerun."""
import copy
import sys
import time
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[6]
sys.path.insert(0, str(ROOT))
from ptcg_lab.evaluate import recover_rows
from ptcg_lab.io import append_series, atomic_json, read_json, sha256, utcnow

started = time.perf_counter()
cpu_started = time.process_time()
here = Path(__file__).resolve().parent
pair = read_json(here.parent / 'FIRST_ACTUAL_NATIVE_ROW_PAIR.json')
checks = []


def fixture(name, raw, committed, scoped=True):
    parent = here / 'fixtures' / name
    if scoped:
        parent /= 'HS1-hand-search-20261115/search-20261116'
    folder = parent / 'native-S0'
    folder.mkdir(parents=True, exist_ok=False)
    atomic_json(folder / 'results/00000.json', raw)
    if committed is not None:
        append_series(folder / 'series.jsonl', committed)
    return folder


folder = fixture('actual-pair', pair['raw_result'], pair['committed_result'])
original = sha256(folder / 'results/00000.json')
assert recover_rows(folder) == [pair['committed_result']]
assert sha256(folder / 'results/00000.json') == original
checks.append('Actual raw and journal reconcile only identity metadata; raw bytes preserved')

folder = fixture('orphan', pair['raw_result'], None)
original = sha256(folder / 'results/00000.json')
with patch('sys.platform', 'linux'):
    assert recover_rows(folder) == [pair['committed_result']]
    assert recover_rows(folder) == [pair['committed_result']]
assert sha256(folder / 'results/00000.json') == original
checks.append('Durable orphan is appended once, preserving raw bytes and exact game evidence')

for field, value in [('result', 'loss'), ('rewards', [-1, 1]), ('steps', 281),
                     ('opponent_id', 'different-opponent')]:
    raw = copy.deepcopy(pair['raw_result'])
    raw[field] = value
    folder = fixture('reject-' + field, raw, pair['committed_result'])
    try:
        recover_rows(folder)
    except ValueError:
        pass
    else:
        raise AssertionError('Accepted changed original evidence: ' + field)
checks.append('Changed score, rewards, steps, or opponent identity are rejected')

folder = fixture('other-stage', pair['raw_result'], pair['committed_result'], False)
try:
    recover_rows(folder)
except ValueError:
    pass
else:
    raise AssertionError('Strict behavior changed for an unrelated path')
checks.append('Unrelated evaluation paths retain their original strict comparison')

atomic_json(here / 'CHECKS_PASSED.json', {
    'at': utcnow(), 'passed': True, 'checks': checks,
    'actual_source_pair_sha256': sha256(here.parent / 'FIRST_ACTUAL_NATIVE_ROW_PAIR.json'),
    'evaluate_sha256': sha256(ROOT / 'ptcg_lab/evaluate.py'),
    'wall_seconds': time.perf_counter() - started,
    'CPU_seconds': time.process_time() - cpu_started,
    'new_games_or_optimizer_steps': 0,
})
print('PASS: four recovery checks; all original game evidence preserved')
