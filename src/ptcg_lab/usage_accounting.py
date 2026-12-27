"""Prospective PTCG accounting. Historical counters and signed job limits remain immutable."""
from pathlib import Path
import math,shutil

GIB=2**30
MODE="automatic_usage_v1"
METERS=("cpu_job_wall_hours","gpu_job_wall_hours","raw_replay_download_gib","new_workspace_artifacts_gib")
def automatic(policy):
    return policy.get("usage_management",{}).get("mode")==MODE

def review(policy,used,*,seconds,workspace,extra_bytes=0,paid=False,final_pool=False):
    if not automatic(policy) or policy["status"]!="active":
        raise ValueError("Expected newly authorized active automatic usage policy")
    limits=policy["usage_management"]
    if paid or final_pool:
        raise PermissionError("No paid work or final pool through this path")
    if not (0 < seconds <= policy["execution"]["job_wall_hours_max"]*3600):
        raise ValueError("Missing or excessive job deadline")
    if extra_bytes<0 or not math.isfinite(extra_bytes):
        raise ValueError("Invalid storage reservation")
    minimum=max(20,policy["budget"]["disk_free_gib_min"])*GIB
    if shutil.disk_usage(Path(workspace)).free<minimum+extra_bytes:
        raise OSError("Physical free-space protection")
    if not all(math.isfinite(used[k]) and used[k]>=0 for k in (*METERS,"executed_research_experiments")):
        raise ValueError("Invalid counters")
    return [k for k in METERS if used[k]>=limits["warn_at"][k]]

def account(used,*,cpu=0,gpu=0,download=0,artifact=0,jobs=0):
    delta=dict(cpu_job_wall_hours=cpu/3600,gpu_job_wall_hours=gpu/3600,
               raw_replay_download_gib=download/GIB,new_workspace_artifacts_gib=artifact/GIB,
               executed_research_experiments=jobs)
    if not isinstance(jobs,int) or any(v<0 or not math.isfinite(v) for v in delta.values()):
        raise ValueError("Cannot reset or corrupt a cumulative meter")
    return {**used,**{k:used[k]+v for k,v in delta.items()}}
