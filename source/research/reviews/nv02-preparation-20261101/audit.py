"""Independent, CPU-only review of NV02 preparation. No producer file writes."""
import ast
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path
import sys

from scipy.stats import t, chi2

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]
NV02 = ROOT / "experiments/nv02_lr_threearm_20261031"
NV01 = ROOT / "experiments/nv01_m1_overnight_20261031"
sys.path.insert(0, str(NV02))
import nv02_stats as stats


def read(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))


def sha(p):
    h = hashlib.sha256()
    with p.open("rb") as f:
        for block in iter(lambda: f.read(4*1024*1024), b""):
            h.update(block)
    return h.hexdigest()


protocol = read(NV02 / "PROTOCOL.json")
receipt = read(NV02 / "PROTOCOL_RECEIPT.json")
inputs = {
    "nv02_stats": NV02 / "nv02_stats.py",
    "arm_initial_check_result": NV02 / "ARM_INITIAL_CHECK.json",
    "replay_acceptance_rounds": NV02 / "REPLAY_ACCEPTANCE_ROUNDS.json",
    "power_v3": NV02 / "POWER_V3.json",
    "opponents": NV01 / "configs/opponents.json",
}
binding_checks = {k: sha(p) == protocol["inputs_sha256"][k] for k, p in inputs.items()}
binding_checks["protocol_external_receipt"] = sha(NV02 / "PROTOCOL.json") == receipt["protocol_sha256"]
binding_checks["parent_checkpoint"] = sha(Path(protocol["parent"]["path"])) == protocol["parent"]["sha256"]
binding_checks["embedded_power_equals_file"] = protocol["power"] == read(NV02 / "POWER_V3.json")

t_checks = []
for df in (5, 7, 11):
    lo = max(1e-12, df * (1-1/(9*df)-3*math.sqrt(2/(9*df)))**3)
    t_checks.append({"df": df, "implementation": stats.t_crit_two_sided(df),
                     "scipy_reference": float(t.ppf(.975, df)),
                     "implementation_cdf_zero": stats._nct_cdf(0, df),
                     "omitted_lower_chi2_mass": float(chi2.cdf(lo, df))})

incomplete_cases = []
for n, count in ((6, 1), (5, 50)):
    a = [{"score": 1., "replicate": si, "opponent": opponent, "learner_seat": seat}
         for si in range(1, n+1) for opponent in stats.OPPONENTS
         for seat in (0, 1) for _ in range(count)]
    b = [dict(x, score=0.) for x in a]
    c = stats.compare_arm(a, b, resamples=200)
    incomplete_cases.append({"seeds": n, "BO3_per_stratum": count, "BO3_per_arm": len(a),
                             "complete_returned": c["complete"], "gate_pass": stats.evaluate_gate(c)[0]})

# Exercise the exact pure helper without importing model-loading code.
tree = ast.parse((NV02 / "arm_initial_check.py").read_text(encoding="utf-8-sig"))
group_names = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "group_names")
ns = {"expected": [[f"base{i}" for i in range(93)], [f"value{i}" for i in range(4)],
                   [f"residual{i}" for i in range(4)]]}
exec(compile(ast.Module(body=[group_names], type_ignores=[]), "<group_names audit>", "exec"), ns)
opt1 = {"param_groups": [{"params": list(range(93))}, {"params": list(range(93,97))}, {"params": list(range(97,101))}]}
opt2 = {"param_groups": [{"params": list(range(93))}, {"params": list(range(97,101))}, {"params": list(range(93,97))}]}
swapped_groups_undetected = ns["group_names"](opt1) == ns["group_names"](opt2)

replay = []
for r in read(NV01 / "revision2_20261031/replay_details/INDEX.json")["runs"]:
    if "detail_file" not in r:
        continue
    c = r["comparison"]
    e = r["acceptance_markers"]["float_within_original_envelope"]["envelope"]
    pairs = [("model_max_abs_diff", "model"), ("optimizer_max_abs_diff", "optimizer"),
             ("steps_float_max_abs_diff", "step_logs")]
    replay.append({"run": Path(r["detail_file"]).stem,
                   "strict": all(c[k] <= e[v] for k, v in pairs),
                   "fourfold": all(c[k] <= 4*e[v] for k, v in pairs)})

power_rows = []
for r in protocol["power"]["rows"]:
    row = dict(r)
    pj, pc = r["joint_pass"], r["H2_given_H1"]
    row["independent_mc_se_joint"] = math.sqrt(pj*(1-pj)/r["n_sim"])
    row["independent_mc_se_H2_given_H1"] = math.sqrt(pc*(1-pc)/r["h1_count"]) if r["h1_count"] else None
    power_rows.append(row)

findings = [
    {"severity": "major", "topic": "incorrect_t_quantile",
     "source": "nv02_stats.py:41-69",
     "finding": "The chi-square mixture integral starts above zero and omits non-negligible probability. CDF(0) is about0.4995246 instead of0.5 for df5; t(.975,5) becomes2.5918288 instead of2.5705818. It widens intervals slightly and affects power simulation thresholds. Current regression checks do not validate t intervals, despite ALL_OK.",
     "impact": "Conservative bias in this critical value; does not change the old NV01 inconclusive result, but is not the frozen standard t test.",
     "action": "Use a validated t quantile implementation, independently regress df5/7/11, and update bound statistics/power artifacts before final freeze."},
    {"severity": "major", "topic": "missing_formal_completeness_gate",
     "source": "nv02_stats.py:compare_arm/evaluate_gate; NV02 delivery has no formal results runner",
     "finding": "The generic statistics functions infer available seeds and only require nonempty strata. Both six seeds with one BO3 per stratum (36 BO3/arm) and five seeds with50 per stratum (1500 BO3/arm) return complete=True and pass on synthetic all-win data. No delivered formal validation layer binds the expected six seeds/50 per stratum/unique BO3 identities to this result.",
     "impact": "Generic small-sample support is not itself forbidden, but these functions cannot serve as the formal completion gate; missing formal samples could otherwise be accepted.",
     "action": "Add an explicit protocol-aware fail-closed validator before inference: exact seed set,36 strata/arm,50 unique full BO3 each, score domain, failures and duplicates, endpoint identities. Keep generic synthetic fixtures separate."},
    {"severity": "major", "topic": "optimizer_membership_test_not_effective",
     "source": "arm_initial_check.py:73-83",
     "finding": "group_names builds expected names from group lengths, ignoring actual parameter IDs. Swapping the four value parameters with the four residual parameters in a synthetic optimizer goes undetected by the exact helper. Optimizer states are compared by str(tensor), which can truncate values, rather than full tensor equality.",
     "impact": "The report's ALL_OK does not establish actual optimizer membership/state equivalence. This is a validation weakness, not evidence that the current models are in fact incorrectly wired.",
     "action": "Map live optimizer Parameter object identities to model names; recursively compare all optimizer tensors and metadata; add a swapped-group negative control."},
    {"severity": "major", "topic": "replay_nonpasses_omitted_again",
     "source": "replay_acceptance_rounds.py:round2/main; freeze_protocol.py:26-27",
     "finding": "Round2 output omits strict/fourfold counts and states floats remain within absolute envelopes. Retained source data still yields2/12 strict and11/12 fourfold. freeze_protocol checks only12 rows and sets replay_no_false_full_pass=True unconditionally. Existing artifacts do not justify numerical full acceptance.",
     "action": "Carry actual per-round pass/fail counts and explicit unresolved items into freeze gates; distinguish accepted reproducibility scope from missing semantic/recovery evidence."},
    {"severity": "moderate", "topic": "restore_and_input_binding_incomplete",
     "source": "PROTOCOL.json restore_and_tolerance/mechanism_monitoring/inputs_sha256",
     "finding": "The protocol binds two restore output tolerances but references approximate replay envelopes rather than a complete numeric rule for parameters, moments, counts and RNG. Corpus is described by rule without a specific manifest hash; source is referenced narratively rather than by its manifest digest. Initial-check and simulation source scripts are not bound by this receipt.",
     "action": "Bind exact corpus/source manifests and explicit recovery criteria before execution. Existing source checks can be reused; no new scientific samples are needed."},
    {"severity": "minor", "topic": "power_uncertainty",
     "source": "POWER_V3.json",
     "finding": "Conditional H2 labeling is corrected, but only H1 Monte Carlo SE is saved. At the null, H1 passes27/1500; H2|H1=3/27 has SE about0.06048. Power scenarios assume homogeneous opponent/seat outcome probabilities and assumed latent variance; they are planning scenarios, not measured model improvement or guaranteed power.",
     "action": "Include joint and conditional uncertainty and denominators; retain exploratory interpretation."},
]

result = {
    "created_at": datetime.now().astimezone().isoformat(),
    "reviewed_protocol_frozen_at": protocol["frozen_at"],
    "status_observed": "NV02 preparation and protocol freeze only: no NV02 runs directory, model endpoints or formal outcome artifacts in delivered directory at review time. Process query was denied, so no claim about all OS processes.",
    "verdict": "Design and bootstrap alignment improved; candidate exploratory protocol is not yet implementation-validated for launch. No new scientific strength result.",
    "accepted_improvements": ["Same stratified complete-BO3 bootstrap function and20000 resamples used by power and planned analysis", "H2 conditional-probability label corrected", "Zero argmax flips no longer equated with absent mechanism", "External protocol receipt avoids self-hash", "100x LR framed as a candidate intervention, not established necessary/optimal"],
    "binding_checks": binding_checks,
    "t_quantile_checks": t_checks,
    "nv01_regression_recomputed": stats.regression(),
    "incomplete_sample_counterexamples": incomplete_cases,
    "swapped_optimizer_groups_undetected": swapped_groups_undetected,
    "revision2_replay_recomputed": {"strict": sum(r["strict"] for r in replay), "fourfold": sum(r["fourfold"] for r in replay), "runs": len(replay), "per_run": replay},
    "power_with_independent_uncertainty": power_rows,
    "findings": findings,
    "source_hashes": {f.name: sha(f) for f in NV02.glob("*.py")},
    "preservation": "Only this review script and CHECKS.json written. No producer files, models, old results, costs, mainline state or TR14 modified. No training or GPU work; no full power simulation rerun.",
    "mainline_observed": "latest-continuation.json: TR14_complete_training_stopped; active_run_id=null",
}
out = Path(__file__).with_name("CHECKS.json")
if out.exists():
    raise RuntimeError("Refusing to overwrite previous review")
out.write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
print(json.dumps({"output": str(out), "bindings": binding_checks, "t_critical_df5": t_checks[0],
                  "incomplete_cases": incomplete_cases, "optimizer_negative_control_failed": swapped_groups_undetected}, ensure_ascii=False, indent=2))
