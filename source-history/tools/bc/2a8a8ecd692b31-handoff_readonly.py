"""Read-only handoff checks. Python standard library only; no training or network."""
import argparse
import hashlib
import json
from pathlib import Path

def read(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("verify", help="Verify only files included in this handoff")
    status = sub.add_parser("status", help="Read local controller metadata; does not prove process liveness")
    status.add_argument("--project-root", type=Path, required=True)
    run = sub.add_parser("run", help="Print whitelisted fields from an existing run")
    run.add_argument("--run-dir", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "verify":
        root = Path(__file__).resolve().parents[1]
        records = read(root / "MANIFEST.json")["files"]
        failures = []
        for item in records:
            p = (root / item["path"]).resolve()
            if not p.is_relative_to(root.resolve()) or not p.is_file():
                failures.append(item["path"])
                continue
            if hashlib.sha256(p.read_bytes()).hexdigest() != item["sha256"]:
                failures.append(item["path"])
        print(json.dumps({"checked": len(records), "failures": failures, "scope": "package integrity only"}, ensure_ascii=False, indent=2))
        return 1 if failures else 0
    if args.command == "status":
        base = args.project_root / "research" / "autonomy"
        s = read(base / "state.json")
        c = read(base / "latest-continuation.json")
        active = s.get("active_job") or {}
        value = {"current_phase": s.get("current_phase"), "last_run_id": s.get("last_run_id"),
                 "recorded_active_run_id": active.get("run_id"), "continuation_snapshot_at": c.get("at"),
                 "continuation_phase": c.get("current_phase"),
                 "TR12_verified_lineage_decisions_snapshot": c.get("TR12_verified_lineage_actual_unique_decisions"),
                 "note": "Metadata only. Main controller must verify current process/service identity before starting or stopping."}
    else:
        m = read(args.run_dir / "metrics.json")
        keys = ["complete", "training_only", "scientific_training", "model_sha256", "unique_PPO_trained_decisions",
                "new_actual_unique_PPO_decisions", "new_PPO_updates", "new_complete_BO3", "new_sampled_decisions",
                "collect_seconds_this_attempt", "update_seconds_this_attempt", "series_count", "wins", "draws", "losses",
                "score_with_errors_counted_as_losses", "errors", "invalid_actions", "timeouts"]
        value = {"run_id": args.run_dir.name, "metrics": {k: m[k] for k in keys if k in m},
                 "note": "Missing fields mean not reported in this file; metrics.complete alone is not a terminal identity proof."}
    print(json.dumps(value, ensure_ascii=False, indent=2))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
