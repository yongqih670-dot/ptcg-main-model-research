"""Single finite CPU supervisor, shared job interlock and attributable job receipts."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

import psutil

from dm1_common import AUTONOMY, BASELINE, GIB, OWNER, ROOT, STAGE, STAGE_ID, load, ref, save, verify
from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import utcnow
from ptcg_lab.processes import KillOnCloseJob

JOBS = STAGE / "jobs"
BOOK = STAGE / "STAGE_LEDGER.json"
LIMITS = {"meta": ("dm1_meta.py", 1200), "audit": ("dm1_endgame.py", 2400),
          "cleanup": ("dm1_cleanup.py", 1500), "panel": ("dm1_bo3.py", 5400),
          "pairs": ("dm1_pairs.py", 3600)}


def used():
    return [load(p) for p in sorted(JOBS.glob("*-terminal.json"))]


def preparation_seconds():
    path = STAGE / "PREPARATION_ACCOUNTING.json"
    return sum(row["cpu_job_wall_seconds"] for row in load(path)["work"]) if path.exists() else 0


def stage_bytes():
    size = 0
    for folder, _, files in os.walk(STAGE):
        for name in files:
            p = Path(folder, name)
            try:
                size += p.stat().st_size
            except FileNotFoundError:
                continue  # An atomic publish replaced a temporary name during the scan.
    return size


def initial():
    policy = load(AUTONOMY / "policy.json")
    state = load(AUTONOMY / "state.json")
    if state.get("active_job") or state.get("active_run_id"):
        raise ValueError("A previous project job is active")
    if state["current_phase"] != "PB2_D_TIGHT_KO_FORMAL_ARCHIVED":
        raise ValueError("The prior formal stage must independently be sealed")
    if (policy["budget"]["gpu_job_wall_hours_reserved_final"],
        policy["budget"]["cpu_job_wall_hours_reserved_final"],
        policy["stopping"]["new_raw_research_runs_reserved_final"],
        policy["budget"]["disk_free_gib_min"]) != (8, 12, 6, 20):
        raise ValueError("Protected project reserves have changed")
    if not BOOK.exists():
        originals = {p.relative_to(BASELINE).as_posix(): ref(p) for p in sorted(BASELINE.rglob("*")) if p.is_file()}
        save(BOOK, {"phase": STAGE_ID, "controller_chat": OWNER, "at": utcnow(),
                    "mode": "Windows local, CPU only, frozen inference",
                    "scope": ["meta", "audit", "cleanup", "panel", "pairs"],
                    "state_before": ref(AUTONOMY / "state.json"), "policy": ref(AUTONOMY / "policy.json"),
                    "continuation_before": ref(AUTONOMY / "latest-continuation.json"),
                    "budget_before": state["budget_used"], "phase_cpu_job_wall_seconds_cap": 9000,
                    "raw_caps": {"research": 3, "engineering": 5}, "artifact_growth_cap_GiB": 8,
                    "global_caps_amendment": None, "reserves": {"gpu_hours": 8, "cpu_hours": 12, "raw": 6},
                    "training": False, "kaggle_submission": False, "gpu": False,
                    "pb2_D_original_files": originals, "physical_free_GiB_before": shutil.disk_usage(ROOT).free/GIB})
    if shutil.disk_usage(ROOT).free < (20+8)*GIB:
        raise ValueError("Physical projected free disk is below the protected floor")
    if policy["budget"]["new_workspace_artifacts_gib_max"]-state["budget_used"]["new_workspace_artifacts_gib"] < 8:
        raise ValueError("The workspace logical cap cannot admit the stage reservation")


def run(mode, extra):
    script, requested = LIMITS[mode]
    JOBS.mkdir(exist_ok=True)
    prior = used()
    ledger = load(BOOK)
    classification = "research" if mode in ("panel", "pairs") else "engineering"
    cap = ledger["raw_caps"][classification]
    amendment = STAGE/"FORWARD_CLEANUP_RAW_AMENDMENT.json"
    if amendment.exists() and mode=="cleanup":
        change = load(amendment)
        prior_failure = load(verify(change["prior_failure"]))
        verify(change["repaired_scanner"])
        if (change["engineering_raw_cap_before"],change["engineering_raw_cap_after"])!=(cap,cap+1) or (
                prior_failure["mode"]!="cleanup" or prior_failure["status"]!="failed"):
            raise ValueError("Unbound or inconsistent cleanup repair allowance")
        cap += 1
    if sum(row["classification"]==classification for row in prior) >= cap:
        raise ValueError(f"DM1 {classification} raw limit reached")
    remaining = ledger["phase_cpu_job_wall_seconds_cap"] - preparation_seconds() - sum(r["cpu_job_wall_seconds"] for r in prior)
    if remaining <= 0:
        raise ValueError("DM1 CPU wall allowance is exhausted")
    limit = min(requested, remaining)
    apply = [p for p in JOBS.glob(f"{mode}-*-start.json")]
    key = f"{mode}-{len(apply)+1:02d}"
    start = JOBS / f"{key}-start.json"
    terminal = JOBS / f"{key}-terminal.json"
    deadline = time.time() + limit
    now = time.monotonic()
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUTF8": "1",
           "CUDA_VISIBLE_DEVICES": "", "OMP_NUM_THREADS": "1", "MKL_NUM_THREADS": "1",
           "OPENBLAS_NUM_THREADS": "1", "DM1_DEADLINE": str(deadline)}
    cmd = [sys.executable, "-B", "-u", str(STAGE / script), *extra]
    job_path = AUTONOMY / "job.lock"
    supervisor = {"id": STAGE_ID, "raw_id": key, "pid": os.getpid(), "at": utcnow()}
    with job_path.open("x", encoding="utf-8") as lock:
        import json
        json.dump(supervisor, lock)
    group = None
    process = None
    seen = set()
    reason = None
    min_free = shutil.disk_usage(ROOT).free
    next_capacity_check = time.monotonic()+30
    try:
        group = KillOnCloseJob()
        with (JOBS / f"{key}.log").open("wb") as stream:
            process = subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=stream, stderr=subprocess.STDOUT)
            group.assign(process.pid)
            save(start, {**supervisor, "child_pid": process.pid, "command": cmd,
                         "hard_wall_seconds": limit, "deadline_unix": deadline})
            while process.poll() is None:
                for p in psutil.Process(os.getpid()).children(recursive=True):
                    try:
                        seen.add((p.pid,p.create_time()))
                    except psutil.NoSuchProcess:
                        continue
                min_free = min(min_free, shutil.disk_usage(ROOT).free)
                if min_free < (20*GIB + 64*2**20):
                    reason = "physical_disk_guard"
                    break
                if time.time() >= deadline:
                    reason = "hard_wall_limit"
                    break
                if time.monotonic()>=next_capacity_check:
                    if stage_bytes() >= ledger["artifact_growth_cap_GiB"]*GIB:
                        reason = "phase_artifact_size_guard"
                        break
                    next_capacity_check = time.monotonic()+30
                time.sleep(1)
    finally:
        if group:
            group.close()
        if process:
            process.wait(timeout=15)
        alive = []
        for pid, birth in sorted(seen):
            try:
                p = psutil.Process(pid)
                if p.create_time() == birth and p.is_running():
                    p.wait(timeout=5)
            except (psutil.NoSuchProcess, psutil.ZombieProcess):
                pass
            except psutil.TimeoutExpired:
                alive.append(pid)
        if job_path.exists() and load(job_path) == supervisor:
            job_path.unlink()
        save(terminal, {"raw_id": key, "mode": mode, "at": utcnow(),
                        "classification": classification,
                        "status": "complete" if process and process.returncode == 0 and not reason and not alive else "failed",
                        "exit_code": process.returncode if process else None, "stop_reason": reason,
                        "cpu_job_wall_seconds": time.monotonic()-now, "gpu_job_wall_seconds": 0,
                        "minimum_physical_free_GiB": min_free/GIB, "observed_process_identities": sorted(seen),
                        "remaining_child_pids": alive, "start": ref(start) if start.exists() else None,
                        "log": ref(JOBS / f"{key}.log")})
    if load(terminal)["status"] != "complete":
        raise SystemExit(f"{key} failed; see {terminal.name} and the raw log")
    print(ref(terminal), flush=True)


if __name__ == "__main__":
    with exclusive(AUTONOMY / "hs4-controller.lock"):
        initial()
        run(sys.argv[1], sys.argv[2:])
