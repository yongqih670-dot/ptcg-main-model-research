"""Check three already-viewed case anchors. No fresh outcomes are accessed."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ptcg_lab.io import atomic_json, read_json, utcnow
from scripts.damage_counter_mechanics import components
from scripts.hs4_register import AUTONOMY, ref, verify
from scripts.ko_guard_worker import proof

STUDY = AUTONOMY / 'activations/DH6-ko-target-guard-20261205'


def run():
    path = AUTONOMY / 'activations/DH6-split-ko-retrospective-20261205/ORIGINAL_WORLD_ROSTER.json'
    roster = read_json(path)
    runtime, engine, prior = components(read_json(verify(roster['calibration_protocol'])))
    result = STUDY / 'LEGACY_NATIVE_FIXTURE.json'
    if result.exists():
        raise FileExistsError(result)
    rows = {}
    for item in roster['cases']:
        case = item['case']
        source = case['task']['id']
        if source in (174, 245, 236):
            rows[source] = proof(case, runtime, engine, prior, lambda: None)
            print(source, rows[source], flush=True)
    assert all(r['status'] == 'covered' for r in rows.values())
    assert rows[245]['critical_removed_by_original_left_by_prize_only'] == [21]
    assert rows[174]['gust_exposed_front_retained_by_prize_only'] == [26]
    assert not rows[174]['programs'].get('guarded') and not rows[245]['programs'].get('guarded')
    assert rows[236]['arms']['guarded']['result'] == 1
    atomic_json(result, {'at': utcnow(), 'source_roster': ref(path), 'runtime': [ref(ROOT / name) for name in (
        'scripts/ko_guard_fixture.py', 'scripts/ko_guard_worker.py', 'ptcg_lab/damage_counter_ko_guard.py')],
        'proofs': rows, 'new_BO3': 0})
    print(ref(result), flush=True)


if __name__ == '__main__':
    run()
