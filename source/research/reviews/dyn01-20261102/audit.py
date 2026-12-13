"""DYN01 independent review: streaming corpus checks and pure candidate-loop replay.
No model loading, training, optimizer updates or producer-file writes.
"""
import ast
import collections
from datetime import datetime
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
P = ROOT / "experiments/dyn01_action_dynamics_20261101"


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(4*1024*1024), b""):
            h.update(block)
    return h.hexdigest()


def transitions(path):
    decoder = json.JSONDecoder()
    with path.open(encoding="utf-8-sig") as f:
        buf = f.read(1048576)
        pos = buf.index("[", buf.index('"transitions"'))+1
        while True:
            while pos < len(buf) and buf[pos] in " \t\r\n,":
                pos += 1
            if pos < len(buf) and buf[pos] == "]":
                return
            try:
                item, end = decoder.raw_decode(buf, pos)
            except json.JSONDecodeError:
                more = f.read(1048576)
                if not more:
                    raise
                buf, pos = buf[pos:]+more, 0
                continue
            yield item
            pos = end
            if pos > 1048576:
                buf, pos = buf[pos:], 0


counts = collections.Counter()
splits = collections.Counter()
action_keys = collections.Counter()
groups = collections.defaultdict(set)
test_buckets = collections.Counter()
for row in transitions(P / "candidate/corpus.json"):
    counts["transitions"] += 1
    splits[row["split"]] += 1
    groups[row["group_id"]].add(row["split"])
    options = row["pre_obs"]["select"]["option"]
    index = row["action"][0]
    selected = options[index]
    key = lambda opt: (opt.get("type", 0) % 16, opt.get("cardId"))
    counts["single_option"] += len(options) == 1
    counts["multi_option"] += len(options) > 1
    counts["selected_without_cardId"] += "cardId" not in selected
    counts["selected_vector_collides_with_another_option"] += any(
        j != index and key(opt) == key(selected) for j, opt in enumerate(options))
    action_keys[str(key(selected))] += 1
    if row["split"] == "test":
        test_buckets[(tuple(sorted(row["own_deck"])), row["round"]//3)] += 1

# Exact test candidate-selection loop, isolated from all tensor/model code.
tree = ast.parse((P / "dyn01_pretrain.py").read_text(encoding="utf-8-sig"))
top1 = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "top1")
loop = next(n for n in ast.walk(top1) if isinstance(n, ast.For)
            and isinstance(n.target, ast.Name) and n.target.id == "j")
ns = {"idx": list(range(70)), "test": [(i, {"succ_fp": str(i)}) for i in range(70)],
      "bt_buckets": {(): list(range(70))}, "bucket_key": lambda _: (),
      "K": 64, "cand": [], "global_idx": list(range(70))}
exec(compile(ast.Module(body=[loop], type_ignores=[]), "<exact candidate-selection loop>", "exec"), ns)
candidates = ns["cand"]
candidate_check = {
    "queries": len(candidates),
    "true_successor_included_count": sum(i in row for i, row in enumerate(candidates)),
    "target_zero_is_true_successor_count": sum(row[0] == i for i, row in enumerate(candidates)),
    "all_candidate_sets_have_64_items": all(len(row) == 64 for row in candidates),
    "reason": "Both main pool and fallback explicitly exclude query j and its successor fingerprint. cand is never prefixed with j; tgt is nevertheless all zeros.",
}

gate = read(P / "candidate/GATE_RESULT.json")
gate1 = read(P / "candidate/GATE_RESULT.v1.json")
frozen = read(P / "GATE_FROZEN.json")
ledger = read(P / "ledger/LEDGER.json")
cpu_sum = sum(e.get("cpu_seconds", 0) for e in ledger["entries"])
gpu_sum = sum(e.get("gpu_seconds", 0) for e in ledger["entries"])
findings = [
    {"severity": "blocking", "topic": "no_positive_candidate_in_test_gate",
     "source": "dyn01_pretrain.py:top1",
     "finding": "Every candidate is a negative: the true successor and same-fingerprint successors are excluded, but target index is set to0. The output measures selection of an arbitrary first negative, not true-successor retrieval. Exact isolated candidate-loop execution includes the positive in0/70 queries.",
     "consequence": "Both recorded top1 values and the full-minus-shuffled gate comparison are invalid as successor-retrieval evidence. Equality of these values cannot establish no action information or generalization failure.",
     "required_for_any_future_use": "Include exactly one true successor plus63 valid negatives, explicitly bind labels, and add an oracle retrieval fixture and randomized-position check before any model evaluation."},
    {"severity": "blocking", "topic": "action_representation_aliasing",
     "source": "dyn01_pretrain.py:action_vec; candidate/corpus.json",
     "finding": "Action encoding retains type modulo16 and optional option.cardId only, ignoring target/index/area/energy/attack identity. All20000 selected options lack cardId, so all64 card-embedding dimensions are zero. The dataset contains only6 distinct resulting vectors.14058 of14067 multi-option transitions have another available action with exactly the same encoded input.",
     "consequence": "This input cannot distinguish most actual within-state choices. Failure of this representation does not establish unpredictability given the full public state and full action. The six-vector encoding is also not the claimed rich action-card representation.",
     "required_for_any_future_use": "Resolve candidate references using the same visible observation and preserve relevant target/action semantics; test collisions and contrastive controls on valid choices."},
    {"severity": "major", "topic": "frozen_metric_and_training_mismatch",
     "source": "GATE_FROZEN.json; dyn01_pretrain.py training/top1",
     "finding": "Frozen metric calls for cosine retrieval; implemented logits are unnormalized dot products. Training selects the first63 bucket entries deterministically, while test fallback admits other buckets. Same own_deck and BO3-round bucket do not match fine-grained board position. These choices permit norm and candidate-selection shortcuts.",
     "consequence": "Low training InfoNCE alone is not proof of useful dynamics learning or of literal transition memorization; it is not sufficient to explain the observed result as a clean overfitting finding."},
    {"severity": "major", "topic": "engineering_acceptance_not_implemented",
     "source": "dyn01_pretrain.py:spot_ok, checkpoint save/load, result gate.pass",
     "finding": "E1 checks only that episode_file strings are nonempty, not transition alignment. E3 loads head weights and checks a finite loss without comparing before/after values; optimizer/RNG states are not saved. Final gate.pass includes G1-G4 only, not E1-E3 as frozen.",
     "consequence": "Reported engineering booleans do not establish the documented alignment or resume acceptance. This review does not claim actual episode leakage: the corpus has zero observed group overlap across splits."},
    {"severity": "moderate", "topic": "G4_amendment_not_applied",
     "source": "GATE_FROZEN.json; candidate/GATE_RESULT.json",
     "finding": "The amendment records5000->1500, but action_information.thresholds still contains5000 and runtime reads that field. Latest test count1591 should meet the amended floor, yet recorded G4 remains false against5000.",
     "consequence": "The amendment is documentary, not effective configuration. Correcting G4 alone cannot repair the invalid retrieval gate."},
    {"severity": "moderate", "topic": "ledger_total_mismatch",
     "source": "ledger/LEDGER.json",
     "finding": "CPU entries sum2667 seconds, whereas header totals2267 seconds:400 diagnosis/report seconds are omitted. GPU entries sum5700. Item-summed total is8367 seconds =2.32417 job-hours, still below14-hour cap.",
     "required": "Append a reconciliation receipt preserving original bytes. This verifies arithmetic only; no per-attempt measured timestamps are supplied by the aggregate ledger."},
    {"severity": "moderate", "topic": "archive_claim_not_supported_by_visible_inventory",
     "source": "reports/DYN01_DECISION.json; candidate/",
     "finding": "The report says both corpus variants and encoded cache are archived. Visible candidate inventory contains one corpus.json, one encoded.pt, one checkpoint, and two gate-result JSON files. Old corpus/cache variants and a hash-bound run manifest are not present in that directory.",
     "required": "Identify actual preserved paths/hashes or qualify the archive statement; do not reconstruct old results as originals."},
]

small_paths = [f for f in P.rglob("*") if f.is_file() and f.suffix in (".json", ".py", ".md") and f.stat().st_size < 1024*1024]
result = {
    "created_at": datetime.now().astimezone().isoformat(),
    "reviewed_decision_time": read(P / "reports/DYN01_DECISION.json")["closed_at"],
    "verdict": "Invalid successor-retrieval evaluation, with materially lossy action input. Stopping and not entering PPO remains prudent, but current evidence cannot establish absence of dynamics information or model benefit.",
    "scope": "Read-only code/report review, streaming corpus aggregation and pure Python candidate-loop check. No GPU, model loading, optimizer updates, evaluation rerun or new training.",
    "recorded_gate_results_not_valid_retrieval_accuracy": {"original": gate1["gate"], "latest": gate["gate"]},
    "candidate_loop_check": candidate_check,
    "corpus_checks": {"counts": dict(counts), "splits": dict(splits), "episode_groups": len(groups),
                      "groups_in_multiple_splits": sum(len(v)>1 for v in groups.values()),
                      "action_encoding_counts": dict(action_keys), "test_bucket_sizes": sorted(test_buckets.values())},
    "G4": {"configured": frozen["action_information"]["thresholds"]["G4_min_test_transitions"], "documented_amendment": frozen["amendments"], "evaluated": gate["thresholds"]["G4_min_test_transitions"], "test_n": gate["encoding"]["test"]},
    "ledger_arithmetic": {"cpu_header_seconds": ledger["cpu_job_seconds"], "cpu_entry_seconds": cpu_sum, "gpu_entry_seconds": gpu_sum, "total_seconds": cpu_sum+gpu_sum, "total_job_hours": (cpu_sum+gpu_sum)/3600},
    "findings": findings,
    "candidate_inventory": [{"name": f.name, "bytes": f.stat().st_size} for f in sorted((P/"candidate").iterdir()) if f.is_file()],
    "review_input_hashes": {str(f.relative_to(P)): sha(f) for f in small_paths},
    "corpus_sha256": sha(P / "candidate/corpus.json"),
    "preservation": "Producer artifacts, old experiments and cost entries remain unchanged. Only this independent review directory written. Active TR15 untouched.",
}
out = Path(__file__).with_name("CHECKS.json")
if out.exists():
    raise RuntimeError("Refusing to overwrite previous review")
out.write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
print(json.dumps({"review": str(out), "candidate_check": candidate_check, "corpus": result["corpus_checks"], "ledger": result["ledger_arithmetic"]}, ensure_ascii=False, indent=2))
