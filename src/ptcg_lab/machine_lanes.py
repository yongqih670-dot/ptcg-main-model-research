"""State transitions for one serial owner controlling two different machines.

Supports:
- one_per_machine_v1: server=training, local=evaluation (legacy compatibility).
- one_per_machine_v2: server=training, local=evaluation|training (enables local RTX GPU
  training while strictly keeping max_per_machine=1 and forbidding cross-machine split
  of a single strict A/B cohort).

These functions do not start jobs, authorize research, or replace host preflight.
The stage controller persists each returned snapshot under its existing lock.
"""
from copy import deepcopy
from math import isfinite
import re
from .usage_accounting import account, review

ROLES = {"server": "training", "local": "evaluation"}
ALLOWED_ROLES = {"server": ("training",), "local": ("evaluation", "training")}
VERSION_V1 = "one_per_machine_v1"
VERSION = "one_per_machine_v2"


def _check(ok, reason):
    if not ok:
        raise ValueError(reason)


def _digest(value):
    return isinstance(value, str) and bool(re.fullmatch("[0-9a-f]{64}", value))


def snapshot(state):
    result = deepcopy(state)
    result.setdefault("machine_jobs", {})
    result.setdefault("machine_receipts", {})
    jobs = result["machine_jobs"]
    _check(set(jobs) <= set(ALLOWED_ROLES), "Unexpected machine")
    if jobs:
        mode = result.get("active_job", {}).get("mode") if isinstance(result.get("active_job"), dict) else None
        _check(mode in (VERSION_V1, VERSION)
               and result["active_job"] == {"mode": mode, "machines": jobs}
               and result["active_run_id"] == "+".join(jobs[k]["run_id"] for k in sorted(jobs)),
               "Active job mismatch")
    else:
        _check(not result.get("active_job") and not result.get("active_run_id"), "Legacy job active")
    return result


def _publish(state, mode=VERSION):
    jobs = state["machine_jobs"]
    state["active_job"] = {"mode": mode, "machines": deepcopy(jobs)} if jobs else None
    state["active_run_id"] = "+".join(jobs[k]["run_id"] for k in sorted(jobs)) or None
    return state


def start(state, policy, owner, ticket, *, workspace, now, check_authority, check_stop):
    """Call with a verified stage-specific ticket before starting its own bounded worker."""
    result = snapshot(state)
    check_stop()
    jobs = result["machine_jobs"]
    ex = policy["execution"]
    limits = ex["machine_overlap"]
    _check(owner and owner == result["controller_thread_id"] == ticket["owner"], "Different controller")

    mode = limits["mode"]
    _check(mode in (VERSION_V1, VERSION) and limits["max_per_machine"] == 1
           and ex["max_concurrent_heavy_jobs"] == 2,
           "Concurrent work is not enabled")
    if mode == VERSION_V1:
        _check(limits["roles"] == ROLES, "Unexpected v1 roles")
        allowed = {k: (v,) for k, v in ROLES.items()}
    else:
        allowed = {k: tuple(v) for k, v in limits["allowed_roles"].items()}
        _check(allowed == ALLOWED_ROLES, "Unexpected v2 allowed_roles")

    machine, rid, role = ticket["machine"], ticket["run_id"], ticket["role"]
    _check(machine in allowed and role in allowed[machine] and machine not in jobs,
           "Unexpected role or machine already occupied")
    _check(isinstance(rid, str) and re.fullmatch("[a-zA-Z0-9_.-]+", rid)
           and rid not in result["machine_receipts"]
           and all(t["run_id"] != rid for t in jobs.values()), "Duplicate run")
    _check(not result.get("current_user_pause") and all(t["deadline"] > now for t in jobs.values()),
           "Pause or prior job awaiting terminal verification")
    _check(_digest(ticket["authority"]) and _digest(ticket["protocol"]) and check_authority(ticket),
           "Missing or mismatched stage approval")
    _check(all(not ticket.get(k) for k in ("paid", "final_pool", "submission")), "Out of scope")
    _check(0 < ticket["deadline"] - now <= ticket["seconds"], "Ticket deadline")
    _check(isinstance(ticket["workspace_bytes"], int) and ticket["workspace_bytes"] >= 0, "Storage")

    if machine == "local" and role == "evaluation":
        _check(_digest(ticket["sealed_input"]) and ticket.get("source_run")
               and 1 <= ticket["workers"] <= ex["cpu_workers_max"], "Evaluation requires a frozen input")
        _check(ticket["source_run"] != rid and ticket["source_run"] != jobs.get("server", {}).get("run_id"),
               "Cannot evaluate unsealed training")
    elif machine == "local" and role == "training":
        gpu_cfg = limits.get("local_gpu", {})
        _check(ticket.get("local_gpu_preflight") is True, "Local GPU preflight missing")
        _check(1 <= ticket["workers"] <= ex["cpu_workers_max"], "Local worker ceiling")
        _check(0 < ticket.get("max_vram_mib", 0) <= gpu_cfg.get("max_vram_mib", 8192), "Local VRAM cap exceeded")
        _check(0 < ticket.get("pause_temp_c", 0) <= gpu_cfg.get("pause_temp_c", 85), "Local thermal pause cap exceeded")
        server_job = jobs.get("server")
        if server_job and ticket.get("cohort_id") and server_job.get("cohort_id") == ticket.get("cohort_id"):
            raise ValueError("Cannot split one strict A/B cohort across local and server GPUs")
    else:
        _check(rid != jobs.get("local", {}).get("source_run"), "Cannot train the live evaluation source")
        _check(ticket["host_preflight"] is True, "Server resource check missing")
        local_job = jobs.get("local")
        if (local_job and local_job.get("role") == "training"
                and ticket.get("cohort_id") and local_job.get("cohort_id") == ticket.get("cohort_id")):
            raise ValueError("Cannot split one strict A/B cohort across server and local GPUs")

    # The local archive and evaluation/training share the same physical disk.
    demand = ticket["workspace_bytes"] + sum(t["workspace_bytes"] for t in jobs.values())
    warnings = review(policy, result["budget_used"], seconds=ticket["seconds"],
                      workspace=workspace, extra_bytes=demand)
    jobs[machine] = {**deepcopy(ticket), "warnings": warnings, "start": now}
    result["budget_used"] = account(result["budget_used"], jobs=1)
    return _publish(result, mode=mode)


def finish(state, owner, receipt, *, verify_terminal):
    """Terminal failures are recorded too. An expired timer cannot release a machine."""
    result = snapshot(state)
    machine = receipt["machine"]
    ticket = result["machine_jobs"].get(machine)
    _check(ticket and owner == result["controller_thread_id"] == ticket["owner"], "No owned job")
    _check(receipt["run_id"] == ticket["run_id"] and receipt["protocol"] == ticket["protocol"]
           and receipt["status"] in ("complete", "failed", "stopped")
           and _digest(receipt["proof"]) and verify_terminal(ticket, receipt),
           "Terminal or archive identity not verified")
    if machine == "server":
        _check(receipt["empty_cgroup"] is True, "GPU/CPU service still active")
    elif ticket["role"] == "evaluation":
        _check(receipt["children_exited"] is True and receipt["gpu"] == 0, "Local process still active or GPU billed")
    else:
        guard = receipt.get("gpu_guard") or {}
        _check(receipt["children_exited"] is True and receipt["gpu"] >= 0, "Local GPU process still active")
        _check(isinstance(guard, dict) and guard.get("samples", 0) >= 1, "Local GPU guard telemetry missing")
    cost = {k: receipt[k] for k in ("cpu", "gpu", "download", "artifact")}
    _check(all(isfinite(v) and v >= 0 for v in cost.values()), "Invalid accounting")
    result["budget_used"] = account(result["budget_used"], **cost)
    result["machine_receipts"][receipt["run_id"]] = deepcopy(receipt)
    del result["machine_jobs"][machine]
    mode = result["active_job"]["mode"] if result.get("active_job") else VERSION
    return _publish(result, mode=mode)
