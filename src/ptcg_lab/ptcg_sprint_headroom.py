"""Read-only difficulty check with a frozen pre-training baseline, before screening candidates."""
from collections import defaultdict
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path


def inspect_baseline(rows, actor, targets, gain=Fraction(1, 20)):
    """Use full series and equal weights per opponent and physical seat, ignoring all other panels."""
    if len(targets) != 4 or len(set(targets)) != 4 or not actor or not 0 < gain <= 1:
        raise ValueError("Expected one baseline, four named opponents and a positive gain")
    seen = set()
    cells = defaultdict(list)
    for row in rows:
        task = row["task"]
        if task["arm"] != actor:
            raise ValueError("Do not use candidate data to calibrate the baseline")
        if task["opponent"] not in targets:
            continue
        uid, seat = task["id"], task["seat"]
        if uid in seen or uid % 2 != seat or row["outcome"] not in ("win","draw","loss"):
            raise ValueError("Inconsistent BO3 identity, seat or result")
        seen.add(uid)
        cells[task["opponent"], seat].append({"win":2, "draw":1, "loss":0}[row["outcome"]])
    if len(cells) != 8 or len({len(v) for v in cells.values()}) != 1:
        raise ValueError("Incomplete or unbalanced baseline")
    scores = {k: Fraction(sum(v), 2*len(v)) for k,v in cells.items()}
    score = sum(scores.values()) / 8
    return dict(baseline=actor, BO3=len(seen), score=float(score),
                opponents={op:float((scores[op,0]+scores[op,1])/2) for op in targets},
                requested_gain=float(gain), observed_headroom=float(1-score),
                warning="insufficient_observed_headroom" if 1-score < gain else None,
                scope="Descriptive baseline only. Recalibrate on separate data before freezing a new study. No regrading or automated selection.")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("index", type=Path, help="One pre-training baseline RESULT_INDEX.json")
    parser.add_argument("--actor", required=True)
    parser.add_argument("--sha256", required=True, help="Digest from the sealed baseline receipt")
    parser.add_argument("--targets", nargs=4, required=True)
    args = parser.parse_args()
    data = args.index.read_bytes()
    if sha256(data).hexdigest() != args.sha256:
        parser.error("Changed baseline")
    print(json.dumps(inspect_baseline(json.loads(data), args.actor, args.targets), indent=2))
