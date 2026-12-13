"""Offline verification of the public framework candidate, without imports/experiments."""
from pathlib import Path
import ast, hashlib, json

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / 'manifests/framework-candidate-20261109-publication.json'

def main():
    m = json.loads(MANIFEST.read_text(encoding='utf-8'))
    assert m['formal_enablement'] is False
    assert m['B4_15pct_gate'] == 'UNMEASURED'
    prefix = ROOT / m['candidate_root']
    latest = prefix / 'revisions/v24_20261109_final_bounded_CPU_delivery'
    result = json.loads((latest / 'RESULT.json').read_text(encoding='utf-8'))
    assert result['status'] == 'NOT_READY_FINAL_BOUNDED_DELIVERY'
    assert result['formal_outcome'] == 'FAIL_NO_SECOND_ATTEMPT'
    assert result['formal_enablement'] is False
    assert not (latest / 'SOURCE_FREEZE.json').exists()
    count = 0
    for row in m['files']:
        path = (ROOT / row['path']).resolve()
        assert path.is_relative_to(ROOT.resolve())
        data = path.read_bytes()
        assert len(data) == row['bytes'], row['path']
        assert hashlib.sha256(data).hexdigest() == row['sha256'], row['path']
        if path.suffix == '.py':
            ast.parse(data.decode('utf-8-sig'), filename=row['path'])
        count += 1
    cost = json.loads((prefix / 'COST_SUMMARY.json').read_text(encoding='utf-8'))
    consumed = sum(cost[k]['CPU'] for k in ['v22_seconds', 'v23_seconds', 'v24_seconds'])
    assert abs(consumed - cost['same_approved_9480_CPU_seconds_consumed']) < 1e-6
    assert abs(consumed + cost['same_approved_9480_CPU_seconds_remaining'] - 9480) < 1e-6
    assert cost['v24_seconds']['GPU'] == 0
    print(f'PASS: {count} public file hashes, Python syntax, NOT_READY and cost arithmetic; no experiments run.')

if __name__ == '__main__':
    main()
