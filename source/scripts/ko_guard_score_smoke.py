"""Smoke-test the terminal branch code against one already-opened root."""
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ptcg_lab.io import atomic_json, read_json, utcnow
from scripts.damage_counter_mechanics import components
from scripts.hs4_register import AUTONOMY, ref, verify
from scripts.ko_guard_fixture import STUDY
from scripts.ko_guard_terminal import score
from scripts.ko_guard_visible_proof import VisibleSeedPrior
from scripts.ko_guard_worker import proof


def smoke():
    started = time.monotonic()
    file = STUDY / 'TERMINAL_CODE_FIXTURE.json'
    if file.exists():
        raise FileExistsError(file)
    roster = read_json(AUTONOMY / 'activations/DH6-split-ko-retrospective-20261205/ORIGINAL_WORLD_ROSTER.json')
    cfg = read_json(verify(roster['calibration_protocol']))
    runtime, engine, prior = components(cfg)
    panel = read_json(verify(cfg['official_formal_binding']))
    rows = []

    def check():
        if time.monotonic() - started >= 150:
            raise TimeoutError('Technical fixture consumed its wall quota')

    case = next(x['case'] for x in roster['cases'] if x['case']['task']['id'] == 236)
    case['proof'] = proof(case, runtime, engine, VisibleSeedPrior(prior, case['task']['policy_seed']), check)
    summary = score(case, runtime, engine, prior, panel, 1, check, rows.append)
    if summary['worlds'] != 2 or len(rows) != 2:
        raise ValueError('One test pair is required per bank')
    for bank in rows:
        arms = bank['pairs'][0]['arms']
        if any(v['terminal'] is None for v in arms.values()) or arms['guarded'] != arms['prize_only'] or arms['guarded']['immediate']['result'] != 1:
            raise ValueError(f'Unexpected terminal code fixture {arms}')
    atomic_json(file, {'at': utcnow(), 'old_source': case['source'], 'terminal': ref(ROOT / 'scripts/ko_guard_terminal.py'),
                       'visible_proof': ref(ROOT / 'scripts/ko_guard_visible_proof.py'), 'elapsed_seconds': time.monotonic() - started,
                       'short_proof': case['proof'], 'pairs': rows, 'new_BO3': 0})
    print(ref(file), flush=True)


if __name__ == '__main__':
    smoke()
