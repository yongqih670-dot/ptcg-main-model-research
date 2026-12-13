"""One bounded DM3 local CPU worker group with full terminal accounting."""
import argparse
import json
import os
import shutil
import subprocess
import sys
import time

import psutil
from dm3_common import AUTONOMY, GIB, KEY, ROOT, STAGE, exclusive, idle, load, publish, ref, save, utcnow
from ptcg_lab.processes import KillOnCloseJob

CASES={"compile":("engineering",5400,"dm3_compile_bc.py"),
       "strength":("evaluation",1800,"dm3_evaluate.py"),
       "A":("evaluation",8600,"dm3_evaluate.py"),
       "B":("evaluation",7100,"dm3_evaluate.py"),
       "C":("evaluation",2500,"dm3_evaluate.py"),
       "package":("evaluation",2400,"dm3_release_validate.py")}


def run(case, workers):
    sys.path.insert(0,str(ROOT/"scripts"))
    from run_experiment import artifact_gib

    state=idle()
    phase=state["forward_phases"][KEY]
    kind,seconds,script=CASES[case]
    records=phase[f"{kind}_run_ids"]
    budget=load(AUTONOMY/"policy.json")["budget"]
    used=state["budget_used"]
    observed=artifact_gib()
    if not 1<=workers<=12:
        raise ValueError("DM3 local worker count is outside the existing policy")
    if (len(records)>=phase["raw_limits"][kind]
            or sum(len(phase[x+"_run_ids"]) for x in ("engineering","training","evaluation"))>=phase["total_raw_max"]):
        raise ValueError("DM3 has exhausted its registered raw allowance")
    if (used["cpu_job_wall_hours"]-phase["baseline_budget_used"]["cpu_job_wall_hours"]+seconds/3600>phase["CPU_hours_max"]
            or used["cpu_job_wall_hours"]+seconds/3600>budget["cpu_job_wall_hours_max"]-12
            or used["executed_research_experiments"]>=budget["executed_research_experiments_max"]-6
            or observed>=budget["new_workspace_artifacts_gib_max"]
            or shutil.disk_usage(ROOT).free<21*GIB):
        raise ValueError("This local CPU case does not fit the remaining stage/project and physical reserves")
    if case=="compile" and (not phase.get("holdout") or (STAGE/"supervision/COMPLETE.json").exists()):
        raise ValueError("Compile the frozen cohort exactly once")
    if case=="strength" and not phase.get("opponent_policy_bindings"):
        raise ValueError("Export the isolated BC opponent pool before strength testing")
    if case in ("A","B","C","package") and not phase["arms"]["D"]["training_finished"]:
        raise ValueError("Seal the fixed PPO endpoint before formal evaluation")
    before={"B":"PANEL_A.json","C":"PANEL_B.json","package":"PANEL_C.json"}.get(case)
    if before and not (STAGE/before).exists():
        raise ValueError("A preceding frozen evaluation is incomplete")
    verified_output={"strength":"OPPONENT_BC_STRENGTH_AUDIT.json","A":"PANEL_A.json",
                     "B":"PANEL_B.json","C":"PANEL_C.json"}.get(case)
    if verified_output and (STAGE/verified_output).exists():
        raise ValueError("The frozen CPU case already completed")
    folder=STAGE/"CPU_JOBS"
    folder.mkdir(exist_ok=True)
    job_id=f"dm3-cpu-{case}-{len(records)+1:02d}"
    identity={"run_id":job_id,"pid":os.getpid(),"created":psutil.Process().create_time(),
              "at":utcnow(),"limit_seconds":seconds,"compute_kind":"cpu"}
    interlock=AUTONOMY/"job.lock"
    with interlock.open("x",encoding="utf-8") as f:
        json.dump(identity,f)
    records.append(job_id)
    used["executed_research_experiments"]+=1
    used["new_workspace_artifacts_gib"]=observed
    state.update(active_run_id=job_id,active_job=identity)
    phase["status"]="compiling" if case=="compile" else "evaluation"
    publish(state,f"Run the owned finite DM3 CPU {case} case.")
    deadline=time.time()+seconds
    start=time.monotonic()
    env={**os.environ,"CUDA_VISIBLE_DEVICES":"","OMP_NUM_THREADS":"1","MKL_NUM_THREADS":"1",
         "OPENBLAS_NUM_THREADS":"1","DM3_CPU_DEADLINE":str(deadline),"PYTHONDONTWRITEBYTECODE":"1","PYTHONUTF8":"1"}
    command=[sys.executable,"-B","-u",str(STAGE/script)]
    if case=="compile":
        command.append(str(workers))
    elif case!="package":
        command.extend((case,str(workers)))
    log=folder/f"{job_id}.log"
    group=None
    process=None
    stopped=None
    children=set()
    alive=[]
    low=shutil.disk_usage(ROOT).free
    storage_checked=time.monotonic()
    try:
        group=KillOnCloseJob()
        with log.open("xb") as stream:
            process=subprocess.Popen(command,cwd=ROOT,env=env,stdout=stream,stderr=subprocess.STDOUT)
            group.assign(process.pid)
            save(folder/f"{job_id}-start.json",{**identity,"child_pid":process.pid,"command":command})
            while process.poll() is None:
                for child in psutil.Process().children(recursive=True):
                    try:
                        children.add((child.pid,child.create_time()))
                    except psutil.NoSuchProcess:
                        pass
                low=min(low,shutil.disk_usage(ROOT).free)
                if time.time()>=deadline or low<20.25*GIB:
                    stopped="hard deadline or physical space reserve"
                    break
                if time.monotonic()-storage_checked>=90:
                    observed=artifact_gib()
                    storage_checked=time.monotonic()
                    if observed>=budget["new_workspace_artifacts_gib_max"]-.25:
                        stopped="logical artifact capacity"
                        break
                time.sleep(1)
    finally:
        if group:
            group.close()
        if process:
            process.wait(timeout=15)
        for pid,birth in sorted(children):
            try:
                p=psutil.Process(pid)
                if p.create_time()==birth:
                    p.wait(timeout=5)
            except psutil.NoSuchProcess:
                pass
            except psutil.TimeoutExpired:
                alive.append(pid)
        elapsed=time.monotonic()-start
        status="complete" if process and not process.returncode and not stopped and not alive else "failed"
        finish=folder/f"{job_id}-terminal.json"
        save(finish,{**identity,"status":status,"stop":stopped,"exit_code":None if process is None else process.returncode,
                     "CPU_wall_seconds":elapsed,"GPU_wall_seconds":0,"minimum_free_bytes":low,
                     "remaining_child_pids":alive,"observed_process_identities":sorted(children),
                     "log":ref(log) if log.exists() else None})
        used["cpu_job_wall_hours"]+=elapsed/3600
        used["new_workspace_artifacts_gib"]=artifact_gib()
        phase.setdefault("local_terminal_receipts",[]).append(ref(finish))
        if not alive and load(interlock)==identity:
            interlock.unlink()
            state.update(active_run_id=None,active_job=None,last_run_id=job_id)
        if status=="complete":
            if case=="compile":
                phase.update(status="supervision_compiled",supervised_completion=ref(STAGE/"supervision/COMPLETE.json"))
            elif case=="strength":
                report=STAGE/verified_output
                qualified=load(report)["passes_strength_gate"]
                phase.update(status="BC_strength_accepted" if qualified else "BC_strength_below_gate",
                             opponent_strength_report=ref(report))
                if qualified:
                    phase["opponent_strength_acceptance"]=ref(report)
            else:
                phase["status"]="release_validated" if case=="package" else f"panel_{case}_complete"
        else:
            phase["status"]=f"{case}_local_interrupted"
        publish(state,f"DM3 local {case} case {status}.")
    if status!="complete":
        raise SystemExit(f"Failed owned case {job_id}; inspect the terminal receipt.")
    print(ref(finish),flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("case",choices=CASES)
    parser.add_argument("--workers",type=int,default=8)
    args=parser.parse_args()
    with exclusive(AUTONOMY/"hs4-controller.lock"):
        run(args.case,args.workers)
