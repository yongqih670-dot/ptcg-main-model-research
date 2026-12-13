"""One CPU evaluation/release job at a time, with finite local supervision."""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time

import psutil

from dm2_common import AUTONOMY, GIB, KEY, ROOT, STAGE
from dm2_common import exclusive, idle, load, publish, ref, save, utcnow
from ptcg_lab.processes import KillOnCloseJob

JOBS=STAGE/"CPU_JOBS"
LIMITS={"A":8600,"B_common":4200,"B":7100,"C":2500,"package":2000}


def main(mode,workers):
    state=idle()
    phase=state["forward_phases"][KEY]
    if not phase["arms"]["D"]["training_finished"]:
        raise ValueError("The fixed DM2 PPO terminal archive is incomplete")
    prerequisite={"B_common":"PANEL_A.json","B":"PANEL_A.json","C":"PANEL_B.json","package":"PANEL_C.json"}.get(mode)
    if prerequisite and not (STAGE/prerequisite).exists():
        raise ValueError("A preceding frozen evaluation sequence is incomplete")
    if mode=="B_common" and (not phase.get("frozen_B_common") or phase.get("holdout_resolution")
                             or (STAGE/"PANEL_B_COMMON_COMPLETION.json").exists()):
        raise ValueError("The unchanged Panel B slots require a frozen unresolved plan and one execution")
    b=load(AUTONOMY/"policy.json")["budget"]
    used=state["budget_used"]
    maximum=LIMITS[mode]
    if (used["cpu_job_wall_hours"]+maximum/3600>b["cpu_job_wall_hours_max"]-12
            or shutil.disk_usage(ROOT).free<(20+5)*GIB):
        raise OSError("Registered local stage cannot fit the project physical or CPU reserve")
    if len(phase["evaluation_run_ids"])>=phase["raw_limits"]["evaluation"] or (
            used["executed_research_experiments"]>=b["executed_research_experiments_max"]-6):
        raise ValueError("Phase or protected normal research raw allowance exhausted")
    JOBS.mkdir(exist_ok=True)
    git_id=f"dm2-cpu-{mode}-{len(phase['evaluation_run_ids'])+1:02d}"
    identity={"run_id":git_id,"pid":os.getpid(),"created":psutil.Process().create_time(),
              "at":utcnow(),"limit_seconds":maximum,"compute_kind":"cpu"}
    interlock=AUTONOMY/"job.lock"
    with interlock.open("x",encoding="utf-8") as f:
        json.dump(identity,f)
    phase["evaluation_run_ids"].append(git_id)
    used["executed_research_experiments"]+=1
    joblog=JOBS/f"{git_id}.log"
    start=JOBS/f"{git_id}-start.json"
    finish=JOBS/f"{git_id}-terminal.json"
    state.update(active_job=identity,active_run_id=git_id)
    phase["status"]="evaluation" if mode!="package" else "release_validation"
    publish(state,f"Run the owned finite local DM2 {mode} job.")
    deadline=time.time()+maximum
    began=time.monotonic()
    env={**os.environ,"CUDA_VISIBLE_DEVICES":"","OMP_NUM_THREADS":"1","MKL_NUM_THREADS":"1",
         "OPENBLAS_NUM_THREADS":"1","DM2_CPU_DEADLINE":str(deadline),"PYTHONDONTWRITEBYTECODE":"1","PYTHONUTF8":"1"}
    path=STAGE/("dm2_release_validate.py" if mode=="package" else "dm2_evaluate.py")
    cmd=[sys.executable,"-B","-u",str(path)]
    if mode!="package":
        cmd.extend([mode,"--workers",str(workers)])
    group=None
    proc=None
    alive=[]
    seen=set()
    min_free=shutil.disk_usage(ROOT).free
    stop=None
    try:
        group=KillOnCloseJob()
        with joblog.open("xb") as stream:
            proc=subprocess.Popen(cmd,cwd=ROOT,env=env,stdout=stream,stderr=subprocess.STDOUT)
            group.assign(proc.pid)
            save(start,{**identity,"child_pid":proc.pid,"command":cmd,"deadline":deadline})
            while proc.poll() is None:
                for child in psutil.Process().children(recursive=True):
                    try:
                        seen.add((child.pid,child.create_time()))
                    except psutil.NoSuchProcess:
                        pass
                min_free=min(min_free,shutil.disk_usage(ROOT).free)
                if min_free<20*GIB+64*2**20 or time.time()>=deadline:
                    stop="disk_reserve_or_hard_deadline"
                    break
                time.sleep(1)
    finally:
        if group: group.close()
        if proc: proc.wait(timeout=15)
        for pid,birth in sorted(seen):
            try:
                child=psutil.Process(pid)
                if child.create_time()==birth:
                    child.wait(timeout=5)
            except psutil.NoSuchProcess:
                pass
            except psutil.TimeoutExpired:
                alive.append(pid)
        seconds=time.monotonic()-began
        outcome="complete" if proc and proc.returncode==0 and not stop and not alive else "failed"
        save(finish,{**identity,"mode":mode,"status":outcome,"exit_code":proc.returncode if proc else None,
                     "CPU_wall_seconds":seconds,"GPU_wall_seconds":0,"stop":stop,"minimum_free_bytes":min_free,
                     "remaining_child_pids":alive,"observed_process_identities":[list(x) for x in sorted(seen)],
                     "log":ref(joblog) if joblog.exists() else None})
        used["cpu_job_wall_hours"]+=seconds/3600
        phase.setdefault("local_terminal_receipts",[]).append(ref(finish))
        if not alive and load(interlock)==identity:
            interlock.unlink()
            state.update(active_job=None,active_run_id=None,last_run_id=git_id)
        if mode=="B_common" and outcome=="complete":
            phase.update(status="awaiting_panel_B_confirmation",
                         B_common_completion=ref(STAGE/"PANEL_B_COMMON_COMPLETION.json"))
        publish(state,f"DM2 owned local {mode} job {outcome}.")
    if outcome!="complete":
        raise SystemExit(f"Failed {git_id}. Read the owned terminal and job log.")
    print(ref(finish),flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("mode",choices=LIMITS)
    parser.add_argument("--workers",default=8,type=int)
    args=parser.parse_args()
    with exclusive(AUTONOMY/"hs4-controller.lock"):
        main(args.mode,args.workers)
