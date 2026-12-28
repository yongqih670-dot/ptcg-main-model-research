"""Validate closed experiments and render their public index. Python 3.12+."""
import argparse
import json
import re
from collections import Counter

from public_sync import ROOT, digest, regular

DIRECTORY = ROOT / "experiments"
SHA = re.compile("[0-9a-f]{64}")
KEY = re.compile("[A-Za-z0-9_-]+")
FIELDS = set("""id status code_sha256 config_sha256 environment parents models dataset opponents
                seeds unit n decision result evidence evidence_sha256 receipt_sha256 evidence_commit runtime_commit""".split())
DECISIONS = {"not_promoted", "deck_selected", "candidate", "retained", "stopped",
             "opponent_only", "keep_baseline"}


def require(condition, label):
    if not condition:
        raise ValueError("Invalid registry: " + label)


def unique(pairs):
    require(len(dict(pairs)) == len(pairs), "repeated JSON key")
    return dict(pairs)


def load(path):
    return json.loads(path.read_bytes(), object_pairs_hook=unique)


STAGE = r"(?:[A-Z]+[0-9]+|OP1AB|V6-verify|V6-generalization)"


def validate(row):
    require(set(row) == FIELDS, "schema")
    key = row["id"]
    require(re.fullmatch(STAGE, key) and row["status"] == "closed", "identity")
    require(row["decision"] in DECISIONS, key + " decision")
    require(type(row["n"]) is int and row["n"] > 0 and KEY.fullmatch(row["unit"]), key + " units")
    for field in ["result", "dataset", "opponents", "environment"]:
        value = row[field]
        if field == "environment" and value is None:
            continue
        require(isinstance(value, str) and value.strip() and not set(value) & set("|\r\n<>"), field)
    for field in ["models", "parents", "code_sha256", "seeds"]:
        items = row[field]
        require(isinstance(items, dict), field)
        for label, value in items.items():
            require(KEY.fullmatch(label), label)
            if field == "seeds":
                require(type(value) is int and value >= 0, label)
            else:
                require(isinstance(value, str) and SHA.fullmatch(value), label)
    for field in ["config_sha256", "receipt_sha256"]:
        require(row[field] is None or SHA.fullmatch(row[field]), field)
    for field in ["evidence_commit", "runtime_commit"]:
        require(row[field] is None or re.fullmatch("[0-9a-f]{40}", row[field]), field)
    path = row["evidence"]
    require(path in {f"reports/{key}/STAGE_REPORT.md", f"experiments/{key}.json",
                     f"research/autonomy/{key}-result.json"}, key + " evidence path")
    file = regular(ROOT, path)
    require(digest(file.read_bytes()) == row["evidence_sha256"], key + " evidence hash")
    if path.startswith("experiments/"):
        summary = load(file)
        require(summary["id"] == key and summary["decision"] == row["decision"]
                and row["receipt_sha256"], key + " closure")
        return summary


def check(rows):
    by_id = {r["id"]: r for r in rows}
    require(len(by_id) == len(rows), "duplicate stage")
    summaries = {r["id"]: validate(r) for r in rows}
    # Keep previously reviewed metadata stable, including private-receipt fingerprints.
    # Append new records after the historical rows. Revisions require explicit review.
    frozen = json.dumps(rows[:12], sort_keys=True, separators=(",", ":")).encode()
    require(digest(frozen) == "125e01b0d02911151e1712ed1c8a47e01971b04e45151eccf88e9129e9b9129f",
            "initial closed records changed")
    recent = json.dumps(rows[12:20], sort_keys=True, separators=(",", ":")).encode()
    require(digest(recent) == "4c9f7110e19d8280625616a90abefe51e3276a6ea582d1f23ef23cbe2374e0d9",
            "December closed records changed")
    followups = json.dumps(rows[20:25], sort_keys=True, separators=(",", ":")).encode()
    require(digest(followups) == "d1c5c06a41374b1df1934755147d651ac6fca2ed5947187d387132aaa194ba94",
            "December follow-ups changed")
    check_recent(by_id, summaries)
    check_followups(by_id, summaries)
    tr = by_id["TR16"]
    require(tr["models"]["v107"] == load(ROOT / "research/autonomy/TR16_REGISTERED_ENDPOINT.json")
            ["model_sha256"], "TR16 endpoint")
    require(tr["config_sha256"] == digest((ROOT / "research/autonomy/TR16_EVALUATION_PUBLIC.json")
                                         .read_bytes()), "TR16 config")
    for phase, wins in [("TR15", 970), ("TR16", 997)]:
        path = ROOT / "evidence" / phase / "primary-outcomes.jsonl"
        counts = Counter(json.loads(line)["result"] for line in path.read_bytes().splitlines())
        require(counts.total() == 1600 and counts["win"] == wins, phase + " WDL")
    require(sum(by_id[f"DM{i}"]["n"] for i in range(1, 8)) == 55080, "DM1-7 total")
    for child, parent in [("DM3", "DM2"), ("DM4", "DM3"), ("DM5", "DM4"), ("KD1", "DM4")]:
        require(by_id[child]["parents"][parent] == by_id[parent]["models"]["D1"], child + " lineage")
    d = summaries["DM8"]
    require(sum(d[x] for x in ["formal", "baseline", "confirmation"]) == by_id["DM8"]["n"], "DM8 total")
    for arm in ("D1A", "F1D"):
        require(sum(d["vs_DM4_WDL"][arm]) == 400 and sum(d["confirmation_WDL"][arm]) == 4000,
                arm + " panel")
    d = summaries["DM9"]
    require(d["calibration"] == by_id["DM9"]["n"] and not d["ppo_decisions"]
            and not all(d["gates"].values()), "DM9 stop")
    d = summaries["OP1"]
    require(d["counts"]["calibration"] == by_id["OP1"]["n"] and
            all(d["V6"][k] == dict(wins=87, BO3=100, draws=0) for k in ["focus", "old"]), "OP1")
    d = summaries["KD1"]
    lo, hi = d["primary"]["ci95"]
    require(d["strata"] * d["per_stratum"] == by_id["KD1"]["n"] and not d["formal_admission"]
            and lo <= 0 <= hi and lo <= d["primary"]["delta"] <= hi, "KD1")


def check_recent(rows, summaries):
    dm4 = rows["DM4"]["models"]["D1"]
    swa = rows["V6-verify"]["models"]["SWA"]
    for key in ("V6-verify", "V6-generalization", "KD2", "KD3", "OP1AB", "SP1", "DK1", "DK2"):
        row, data = rows[key], summaries[key]
        require(data["n"] == row["n"] and SHA.fullmatch(data["report_sha256"]), key)
        require(row["parents"] == ({"V6_SWA": swa} if key.startswith("DK") else {"DM4": dm4}),
                key + " parent")
        if key.startswith("V6") or key == "KD3":
            require(all(sum(cell) * 3 == row["n"] for cell in data["WDL"]), key + " cells")
            if key.startswith("V6"):
                require(row["models"] == rows["V6-verify"]["models"], "V6 identity")
        elif key == "KD2":
            require(sum(data["sample_sizes"]) == row["n"] and row["unit"] == "sampled_series",
                    "KD2 samples")
        elif key == "OP1AB":
            require(sum(data["all_BO3"].values()) == row["n"] and len(row["models"]) == 6
                    and all(sum(cell) == 800 for cell in data["heldout_WDL"].values()), key)
        else:
            for name, size in (("target", 4), ("guard", 6)):
                group = data[name]
                scores = []
                for arm in ("A", "B"):
                    w, d, loss = group["WDL"][arm]
                    require(w + d + loss == 1200 and row["n"] == 4800, key + " confirmation")
                    scores.append((w + .5 * d) / 12)
                delta = round(scores[1] - scores[0], 4)
                lo, hi = group["ci95_pp"]
                require(lo <= delta <= hi and delta == group["delta_pp"]
                        and len(group["opponent_pp"]) == size, key + " score")
            require(data["target"]["delta_pp"] < 5, key + " gate")
            if key.startswith("DK"):
                require(set(row["models"].values()) == {swa}, key + " fixed weights")


def check_score(group, size, seats):
    scores = []
    for arm in ("A", "B"):
        w, d, loss = group["WDL"][arm]
        require(w + d + loss == size and min(w, d, loss) >= 0, "BO3 total")
        scores.append((w + .5 * d) * 100 / size)
    delta = round(scores[1] - scores[0], 4)
    lo, hi = group["ci95_pp"]
    opponents = group["opponent_pp"].values()
    require(delta == group["delta_pp"] and lo <= delta <= hi, "BO3 score")
    require(len(opponents) == seats and abs(sum(opponents) / seats - delta) <= .0001,
            "equal opponent weights")


def check_followups(rows, summaries):
    swa = rows["V6-verify"]["models"]["SWA"]
    for key in ("DK3", "FT1", "GT1", "GT2", "GT3"):
        row, data = rows[key], summaries[key]
        require(data["n"] == row["n"] and row["unit"] == "BO3", key + " scope")
        require(SHA.fullmatch(data["report_sha256"]) and SHA.fullmatch(data["evaluation_sha256"]),
                key + " evidence")
        require(list(row["parents"].values()) == [row["models"]["A"]], key + " control")
        if key in ("DK3", "FT1"):
            require(row["models"]["A"] == swa, key + " parent")
        if key == "GT1":
            require(row["n"] == 480 and row["receipt_sha256"] == rows["FT1"]["receipt_sha256"],
                    "GT1 diagnostic scope")
            check_score(data["diagnostic"], 240, 2)
            continue
        require(row["n"] == 4800 and data["screen_BO3"] == 1000, key + " confirmation")
        target, guard = data["target"], data["guard"]
        check_score(target, 1200, 4)
        check_score(guard, 1200, 6)
        passed = (target["delta_pp"] >= 5 and target["ci95_pp"][0] > 0
                  and sum(v > 0 for v in target["opponent_pp"].values()) >= 3
                  and guard["one_sided_lower_pp"] > -3 and min(guard["opponent_pp"].values()) >= -8)
        require(passed == data["score_gate_passed"], key + " score gate")
        if key in ("GT2", "GT3"):
            v6 = data["vs_V6"]
            units = v6["BO3_per_arm"] * v6["units_per_BO3"]
            require(units == 1800 and passed and not v6["original_eligible"], key + " pressure")
            require(2 * v6["reply_two_units"] < units and
                    (10 * v6["consecutive_units"] >= 7 * units) == (key == "GT3"),
                    key + " pressure thresholds")
    require(rows["GT2"]["models"]["B"] == rows["GT3"]["parents"]["GT2"], "GT3 parent")
    require(rows["GT3"]["decision"] == "opponent_only" and
            summaries["GT3"]["later_exception"]["replaces"] == "Metal", "GT3 scope")
    require(rows["DK3"]["models"]["B"] == swa and
            set(summaries["DK3"]["deck_sha256"].values()) == {summaries["DK2"]["deck_sha256"]["B"]},
            "DK3 frozen inputs")


def render(rows):
    lines = ["# Closed experiments", "",
             "[Scope, missing values and verification](../CONTRIBUTING.md) · [Registry](registry.json)",
             "", "Stage | Scope | Decision | Selected result", "---|---|---|---"]
    for r in rows:
        link = f"[{r['id']}](../{r['evidence']})"
        lines.append(f"{link} | {r['n']:,} {r['unit']} | {r['decision']} | {r['result']}")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--write-index", action="store_true")
    args = parser.parse_args()
    records = load(DIRECTORY / "registry.json")
    check(records)
    index = DIRECTORY / "README.md"
    if args.write_index:
        index.write_bytes(render(records).encode())
    require(index.read_bytes() == render(records).encode(), "stale index")
    print(f"{len(records)} closed stages. TR16 997/1600 vs TR15 970/1600.")
