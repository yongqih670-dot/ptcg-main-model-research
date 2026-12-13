import csv
import json
from collections import Counter
from pathlib import Path

root = Path(__file__).resolve().parents[1]
report = {}
for path in sorted((root / 'data/competition').glob('*.csv')):
    with path.open(encoding='utf-8-sig', newline='') as f:
        rows = list(csv.reader(f))
    ids = Counter(r[0] for r in rows[1:])
    report[path.name] = {'record_count_including_header': len(rows), 'row_width_counts': dict(Counter(map(len, rows))), 'unique_ids_including_blank': len(ids), 'blank_id_rows': ids.get('', 0), 'repeated_ids': sum(n > 1 for n in ids.values()), 'id_range': [min(int(x) for x in ids if x), max(int(x) for x in ids if x)], 'stage_type_counts': dict(Counter(r[4] for r in rows[1:])), 'first_three_records': rows[:3], 'representative_pokemon_records': rows[15:19]}
(root / 'research/csv-profile.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps(report, ensure_ascii=True, indent=2))
