"""Read-only review of NV01 revision2; writes only this review's CHECKS.json."""
from pathlib import Path
from datetime import datetime
import hashlib
import json
import math

import numpy as np
from scipy.stats import nct, t
from scipy.optimize import brentq

ROOT = Path(__file__).resolve().parents[3]
SOURCE = ROOT / "experiments/nv01_m1_overnight_20261031"
REV = SOURCE / "revision2_20261031"
OUT = Path(__file__).with_name("CHECKS.json")


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


manifest = read(REV / "REVISION2_MANIFEST.json")
bindings = []
for name, expected in manifest["input_sha256"].items():
    actual = sha(SOURCE / name)
    bindings.append(dict(path=name, expected=expected, actual=actual, match=actual == expected))

details = []
for record in read(REV / "replay_details/INDEX.json")["runs"]:
    if "detail_file" not in record:
        continue
    path = Path(record["detail_file"])
    d = read(path)
    inst, batches, agg = d["instrumentation_per_batch"], d["batches"], d["aggregates"]
    errors = {
        k: abs(float(np.mean([b["update_rms"][k] for b in inst])) - v)
        for k, v in agg["mean_update_rms_within_replayed_last_update"].items()
    }
    c = record["comparison"]
    envelope = record["acceptance_markers"]["float_within_original_envelope"]["envelope"]
    fields = [("model_max_abs_diff", "model"), ("optimizer_max_abs_diff", "optimizer"),
              ("steps_float_max_abs_diff", "step_logs")]
    details.append({
        "run": path.stem, "hash_match": sha(path) == record["sha256"],
        "executed_batches": sum(not b["skipped_for_kl"] for b in batches),
        "executed_count_matches": sum(not b["skipped_for_kl"] for b in batches) == agg["executed_batches"],
        "all_recorded_weight_mean_updates_max_error": max(errors.values()),
        "discrete_recorded_checks_pass": all(d["state_comparison"]["discrete"].values()),
        "cuda_rng_length_and_content_pass": d["state_comparison"]["rng"]["cuda"]["pass"],
        "float_strict_original_envelope": all(c[k] <= envelope[v] for k, v in fields),
        "float_fourfold_original_envelope": all(c[k] <= 4 * envelope[v] for k, v in fields),
        "contains_validate_plain_comparison": "consistency_vs_plain_replay" in d,
        "instrumentation_fields": list(inst[0]),
    })

gradients = []
for g in read(REV / "GRADIENT_V2_all.json"):
    quantities = g["named_quantities"]
    pooled, batch = quantities["per_sample_grad_rms_pooled"], quantities["batch_loss_grad_rms"]
    gradients.append({
        "seed": g["seed_index"], "identity_checks": g["identity_checks"],
        "W2_over_score_head_same_pooled_metric": pooled["residual.2.weight"] / pooled["base.score_mlp.2.weight"],
        "W2_over_score_head_same_batch_metric": batch["residual.2.weight"] / batch["base.score_mlp.2.weight"],
        "value_parameter_tensors": sum(n.startswith("base.value_mlp.") for n in pooled),
        "residual_parameter_tensors": sum(n.startswith("residual.") for n in pooled),
        "total_parameter_tensors": len(pooled),
        "gate_attribution": g["cancellation"]["gate_attribution"],
    })

power = read(REV / "POWER_V2.json")
sd = power["analytic_baseline"]["basis"]["sd"]
se, critical = sd / math.sqrt(6), t.ppf(.975, 5)


def t_power(delta):
    return float(nct.sf(critical, 5, delta / se) + nct.cdf(-critical, 5, delta / se))


null = next(r for r in power["rows"] if r["n_seeds"] == 6 and r["delta_lr"] == 0 and r["rho"] == 0)
conditional_se = math.sqrt(null["H2_given_H1"] * (1-null["H2_given_H1"]) / null["h1_count"])
findings = [
    {
        "severity": "major", "topic": "power_rule_mismatch",
        "source": "power_v2.py:simulate_rule.gate; PROTOCOL_DRAFT_3ARM_v2.md section 4; original PROTOCOL.json analysis",
        "finding": "Power simulation bootstraps n seed-level differences with 2000 resamples. The draft inherits a corrected stratified BO3 bootstrap, originally seed/opponent/seat strata and 20000 resamples. The simulator also does not represent the three opponent and two seat strata. These are different analysis rules; reported probabilities are scenario estimates for the implemented approximation, not verified power of the drafted full rule.",
        "action": "Specify the intended bootstrap estimator and sampling units unambiguously; use the same analysis function in simulations and eventual results. Retain power estimates as conditional planning scenarios."
    },
    {
        "severity": "major", "topic": "mechanism_argmax_gate",
        "source": "PROTOCOL_DRAFT_3ARM_v2.md section 5",
        "finding": "Zero argmax flips on a finite fixed corpus does not imply zero or immaterial change in action probabilities, nor rule out flips on unseen states. Thus the categorical claim that zero flips answers the mechanism question negatively regardless of score/KL is stronger than its evidence.",
        "action": "Say no greedy-action changes were observed on this corpus; predefine separate distribution-shift and task-performance criteria."
    },
    {
        "severity": "moderate", "topic": "power_probability_labels",
        "source": "PROTOCOL_DRAFT_3ARM_v2.md section 4; POWER_V2.json",
        "finding": "The reported 0.142857 is P(H2 passes | H1 passes), not marginal H2 false-positive probability. In this null scenario H1 passed 91/4000; both passed 13/4000. Conditional Monte Carlo SE is about 0.03668, contradicting a blanket MC error <=0.008. A conditional rate above 0.05 is not itself evidence of failed fixed-sequence familywise error control.",
        "action": "Label H1, H2|H1, joint and standalone H2 separately; report each effective denominator and uncertainty."
    },
    {
        "severity": "moderate", "topic": "replay_session_separation",
        "source": "replay_details/INDEX.json; REVISION2_SUMMARY.md section 2",
        "finding": "Revision1 remains 3/12 strict and 11/12 fourfold. Newly serialized revision2 replays compared with the original envelopes pass 2/12 strict and 11/12 fourfold. Discrete recorded checks and CUDA RNG comparisons pass 12/12. These are partial reproducibility results, not full semantic correctness acceptance.",
        "action": "Report each session separately and retain the s3-B0 first-post-recovery missing-state limitation."
    },
    {
        "severity": "moderate", "topic": "serialized_evidence_inventory",
        "source": "replay_updates_v2.py:108,140-158; replay_details/",
        "finding": "There are 12 per-run detail files plus INDEX.json, not 13 separate replay detail files. validate serializes only its instrumented replay, then all overwrites that same run-named file; the validate plain-comparison record is absent from the final file. 14 replay segments/100 optimizer calls may have executed, but all 14 are not separately serialized. Instrumentation stores global pre-clip norm and per-parameter post-clip RMS, not direct per-parameter pre-clip RMS.",
        "action": "Use session-specific filenames, preserve validation receipt separately, and distinguish executed computations from retained artifacts. No need to discard the valid 12-run details."
    },
    {
        "severity": "minor", "topic": "manifest_self_hash",
        "source": "REVISION2_MANIFEST.json input_sha256",
        "finding": "All 12 non-self manifest input hashes and all 12 per-run detail hashes match. The manifest's own listed hash does not match its final bytes; self-referential ordinary file hashing is not a valid receipt scheme.",
        "action": "Exclude self from the manifest and store its final digest in a separate receipt; bind source scripts too."
    },
    {
        "severity": "minor", "topic": "parameter_count_prose",
        "source": "PROTOCOL_DRAFT_3ARM_v2.md section 7; GRADIENT_V2_all.json",
        "finding": "The draft still states 101=93+4+8. Actual named arrays contain 93 base actor, 4 residual and 4 value tensors, totaling101.",
        "action": "Generate prose counts from actual named parameters."
    },
]

result = {
    "created_at": datetime.now().astimezone().isoformat(),
    "reviewed_revision": str(REV),
    "scope": "Read-only producer files; independently recomputed serialized aggregates, hashes, counts and analytic power. No model update, new gameplay, GPU computation or producer modification by this audit.",
    "verdict": "Core gradient normalization repair accepted at code/output-review level; per-run replay details now auditable; no new strength evidence. Statistical draft still needs sampling-rule alignment and narrower mechanism language before execution.",
    "accepted_improvements": [
        "Uniform 1/n per-sample total-loss reduction, separate weight/bias metrics and six I1/I2 recorded identity passes; 608-vs-0.086 causal claim withdrawn",
        "Actual per-batch updates and post-clip gradients are serialized; all recorded per-weight means independently recompute exactly",
        "Correct noncentral-t planning benchmark and explicit variance/power sensitivity",
        "100x LR no longer claimed as quantitatively necessary; exploratory intent stated before new experiments",
        "GPU replay diagnostic costs disclosed separately and old result artifacts preserved in the reviewed bindings"
    ],
    "scientific_result_unchanged": {"mean_gain_pp": -0.1111111111111111, "bootstrap_ci95_pp": [-1.833333333333334, 1.5555555555555559], "new_scientific_games": 0},
    "manifest_checks": bindings,
    "replay_detail_checks": details,
    "replay_totals": {"detail_files": len(details), "executed_minibatches_in_retained_details": sum(d["executed_batches"] for d in details),
                      "strict_pass": sum(d["float_strict_original_envelope"] for d in details),
                      "fourfold_pass": sum(d["float_fourfold_original_envelope"] for d in details)},
    "gradient_checks": gradients,
    "power_independent": {"assumptions": "normal independent seed differences; same historical SD treated as planning input; two-sided t test, df5", "sd": sd,
                          "power_3_5pp": t_power(.035), "power_4pp": t_power(.04),
                          "mde_80power_t_only": brentq(lambda x: t_power(x)-.8, .02, .08),
                          "null_H2_conditional_MC_SE": conditional_se},
    "findings": findings,
    "reviewed_code_sha256": {f.name: sha(f) for f in REV.glob("*.py")},
    "mainline_state_observed": "latest-continuation.json: TR13_complete_training_stopped; active_run_id=null; TR12 stopped",
}
if OUT.exists():
    raise RuntimeError("Refusing to overwrite an existing review")
OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps({"output": str(OUT), "replay_totals": result["replay_totals"],
                  "manifest_mismatches": [b["path"] for b in bindings if not b["match"]],
                  "power": result["power_independent"]}, ensure_ascii=False, indent=2))
