"""Read-only, lightweight audit of the 23:17 NV02 protocol revision."""
import ast
from datetime import datetime
import hashlib
import json
from pathlib import Path
import sys

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]
P = ROOT / "experiments/nv02_lr_threearm_20261031"
sys.path.insert(0, str(P))
import nv02_stats as stats
import protocol_validation as validator


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def extract_function(file, name, namespace):
    tree = ast.parse((P / file).read_text(encoding="utf-8-sig"))
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
    exec(compile(ast.Module(body=[fn], type_ignores=[]), "<isolated audit function>", "exec"), namespace)
    return namespace[name]


proto = read(P / "PROTOCOL.json")
receipt = read(P / "PROTOCOL_RECEIPT.json")
paths = {
    "nv02_stats": "nv02_stats.py", "protocol_validation": "protocol_validation.py",
    "arm_check_v2": "arm_check_v2.py", "corpus_builder": "nv02_corpus.py",
    "arm_initial_check_result": "ARM_INITIAL_CHECK.json", "arm_check_v2_result": "ARM_CHECK_V2.json",
    "protocol_validation_selftest": "PROTOCOL_VALIDATION_SELFTEST.json",
    "replay_acceptance_rounds": "REPLAY_ACCEPTANCE_ROUNDS.json", "power_v3": "POWER_V3.json",
}
bindings = {k: sha(P / f) == proto["inputs_sha256"][k] for k, f in paths.items()}
bindings["external_protocol_receipt"] = sha(P / "PROTOCOL.json") == receipt["protocol_sha256"]
bindings["old_protocol_exact_bytes_preserved"] = sha(P / "PROTOCOL.v1.json") == "006513c072be90c1d201cbb46d8d7ba2b66e0aaf6ba8be17763071e457077eee"
bindings["stats_regression"] = sha(P / "NV02_STATS_REGRESSION.json") == proto["inputs_sha256"]["acceptance_rules"]["stats_regression"]

endpoints = {s: (f"model-{s}", f"sha-{s}") for s in validator.SEEDS}
good = [{"seed": s, "score": 1., "opponent": op, "seat": seat, "sample_index": seat*50+k,
         "endpoint": endpoints[s]}
        for s in validator.SEEDS for op in validator.OPPONENTS for seat in (0, 1) for k in range(50)]
cases = {
    "clean": good,
    "extra_opponent": good + [dict(good[0], opponent="unregistered")],
    "extra_seat": good + [dict(good[0], seat=2)],
    "same_sample_reused_across_seats": [dict(r, sample_index=r["sample_index"] % 50) for r in good],
    "explicit_failed_statuses": [dict(r, statuses=["ERROR", "ERROR"]) for r in good],
    "explicit_wrong_arm": [dict(r, arm="M1-LR") for r in good],
    "sample_index_outside_registered_range": [dict(r, sample_index=r["sample_index"]+1000) for r in good],
}
case_results = {k: validator.validate(rows, "B0", endpoints) for k, rows in cases.items()}


class EmptyOptimizer:
    def state_dict(self):
        return {"state": {}}


compare = extract_function("arm_check_v2.py", "per_tensor_state_compare", {})
per = compare(EmptyOptimizer(), {"state": {1: {"step": 1}}})
missing_state_passes = all(e.get("step_equal", True) and e.get("exp_avg_equal", True)
                           and e.get("exp_avg_sq_equal", True) for e in per)

rounds = read(P / "REPLAY_ACCEPTANCE_ROUNDS.json")


class InMemorySink:
    def __truediv__(self, name):
        return self

    def write_text(self, text, **kwargs):
        self.result = json.loads(text)


sink = InMemorySink()
ns = {"NV02": sink, "json": json,
      "round1": lambda: rounds["rounds"]["round1_revision_20261031"]["run_details"],
      "round2": lambda: rounds["rounds"]["round2_revision2_20261031"]["run_details"],
      "investigate_cee519": lambda: rounds["cee519_targeted_investigation"],
      "print": lambda *args, **kwargs: None}
extract_function("replay_acceptance_rounds.py", "main", ns)()
generated_r2 = sink.result["rounds"]["round2_revision2_20261031"]

findings = [
    {"priority": "high", "topic": "incomplete_sample_integrity_gate",
     "source": "protocol_validation.py:22-54",
     "finding": "Validator now rejects its original missing-seed/short-stratum/duplicate/invalid-score/endpoint mismatch examples. However it only counts expected strata without rejecting unexpected ones. Added opponent or seat2 rows are accepted; arm argument is unused; sample_index is not range-bound and duplicate identity includes seat. The row contract lacks required complete-BO3 status/trace evidence, and explicit ERROR statuses are ignored.",
     "required": "Validate exact registered assignment identities and arm, reject all extras, enforce sample index and seat assignment, bind completion/reliability evidence. Integrate the validator into the formal analysis entrypoint so it cannot be bypassed. Tests here are synthetic counterexamples, not claims that any real evaluated game was invalid."},
    {"priority": "high", "topic": "optimizer_comparison_missing_state_passes",
     "source": "arm_check_v2.py:38-56,80,113",
     "finding": "Mapping live Parameter identities and comparing tensor values improves the original check. But a missing state produces {'missing':True}; callers default absent equality flags to True and accept it. Missing moment fields are skipped similarly. The stated value/residual swap test actually uses [g2,g1,g0], swapping base actor and residual groups of different sizes, so torch rejects the load before testing the original equal-size value/residual case.",
     "required": "Treat missing states/fields and mismatched key sets as failures; test [g0,g2,g1] and full initial optimizer equivalence between M1-original/M1-LR with only the intended LR difference allowed. No evidence here that actual optimizer state is corrupt; the acceptance test is incomplete."},
    {"priority": "medium", "topic": "replay_report_generator_mismatch",
     "source": "replay_acceptance_rounds.py:main; freeze_protocol.py:replay_round2_split_consistent",
     "finding": "Current delivered JSON correctly contains round2 strict2/12 and fourfold11/12 plus failure list. Executing the delivered main summarizer against the exact delivered per-run records in an in-memory sink drops round2 strict_envelope_pass, within_4x_pass and round2_strict. Regeneration cannot produce the structure required by the new freeze gates. Old prose claiming all float differences are within envelopes remains in the JSON.",
     "required": "Fix the generator and regenerate/hash-bind the report so code, output and freeze checks agree; retain partial acceptance and missing first-post-recovery evidence."},
    {"priority": "medium", "topic": "corpus_rule_implementation",
     "source": "nv02_corpus.py:42-55",
     "finding": "Frozen rule says last four complete series, but code takes last four filenames then rejects incomplete ones instead of selecting last four complete series. It only examines the latest matching run, which can contain fewer than four complete series after a resume. Manifest records filenames/positions, not trajectory content hashes.",
     "required": "Define selection across recovery segments or explicitly fail incomplete diagnostics; implement the frozen complete-series rule and bind actual trajectory bytes in the instantiated manifest. This is a future diagnostic-corpus issue; no NV02 corpus has yet been delivered."},
]

result = {
    "created_at": datetime.now().astimezone().isoformat(),
    "protocol_frozen_at": proto["frozen_at"],
    "scope": "Lightweight CPU and in-memory negative controls; no torch/model import, optimizer step, training, gameplay or producer-file writes.",
    "status": "NV02 remains preparation/protocol freeze; no runs or trained endpoints delivered. Mainline latest-continuation shows active TR15 difference-preparation run; untouched.",
    "verdict": "Statistics correction accepted; original sample-counterexample checks now pass; current replay JSON correctly lists both rounds. Remaining data-integrity and optimizer fail-closed gaps prevent treating ALL_OK as complete execution acceptance.",
    "binding_checks": bindings,
    "statistics_regression_independent": stats.regression(),
    "validator_original_selftest_independent": validator.self_test(),
    "validator_extended_counterexamples": case_results,
    "optimizer_missing_state_counterexample": {"comparison_output": per, "accepted_by_caller": missing_state_passes},
    "delivered_replay_counts": {k: {f: v for f, v in r.items() if f in ("runs", "discrete_identical", "strict_envelope_pass", "within_4x_pass")}
                                for k, r in rounds["rounds"].items()},
    "in_memory_report_regeneration": {"round2_fields": list(generated_r2), "contains_round2_failure_list": "round2_strict" in sink.result["explicit_non_passing_items"]},
    "power_scenarios": [r for r in proto["power"]["rows"] if r["n_seeds"] == 6 and r["rho"] == 0 and r["delta_m1o"] == 0],
    "findings": findings,
    "code_hashes": {f.name: sha(f) for f in P.glob("*.py")},
    "preservation": "Only this separate review directory written; old results, model states, costs and TR15 untouched.",
}
out = Path(__file__).with_name("CHECKS.json")
if out.exists():
    raise RuntimeError("Refusing to overwrite a prior review")
out.write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
print(json.dumps({"output": str(out), "all_checked_hashes_match": all(bindings.values()),
                  "stats_ok": result["statistics_regression_independent"]["ALL_OK"],
                  "original_validator_selftest": result["validator_original_selftest_independent"]["ALL_OK"],
                  "extended_counterexamples_accepted": [k for k,v in case_results.items() if k != "clean" and v["accepted"]],
                  "optimizer_missing_state_accepted": missing_state_passes,
                  "generated_round2_fields": list(generated_r2)}, ensure_ascii=False, indent=2))
