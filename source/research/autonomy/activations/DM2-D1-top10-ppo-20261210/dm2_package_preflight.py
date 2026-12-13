"""Exercise both entrypoint templates on frozen A replays before arm selection."""
from pathlib import Path
import os
import shutil
import sys
import tempfile
import time

from dm2_common import AUTONOMY, GIB, KEY, ROOT, STAGE, exclusive, idle, load, publish, ref, save, utcnow, verify
from dm2_release_validate import DEST, materialize_package, parity


def main():
    began=time.monotonic()
    state=idle()
    phase=state["forward_phases"][KEY]
    budget=load(AUTONOMY/"policy.json")["budget"]
    if (shutil.disk_usage(ROOT).free<21*GIB
            or state["budget_used"]["cpu_job_wall_hours"]+0.1>budget["cpu_job_wall_hours_max"]-12):
        raise OSError("Entrypoint preflight cannot fit the protected reserves")
    evidence=STAGE/"PACKAGE_ENTRYPOINT_PREFLIGHT.json"
    if evidence.exists():
        raise ValueError("The entrypoint preflight is already archived")
    a=STAGE/"PANEL_A.json"
    rows=sorted(load(verify(load(a)["raw"])),key=lambda r:r["task"]["id"])
    os.environ.update(CUDA_VISIBLE_DEVICES="",OMP_NUM_THREADS="1",MKL_NUM_THREADS="1")
    sys.path.insert(0,str(DEST))
    from package import package_members
    variants={}
    logs=STAGE/"PACKAGE_ENTRYPOINT_PREFLIGHT_STDERR.log"
    with tempfile.TemporaryDirectory(prefix="entrypoint-check-",dir=STAGE) as temporary:
        for variant in ("DM2_D1","DM2_D1_ENERGY"):
            source=next(r for r in rows if r["task"]["arm"]==variant)
            unpacked=Path(temporary,variant)
            materialize_package(unpacked,package_members(variant))
            check,=parity(unpacked,logs,[source])
            if check["verified_legal_calls"]<=60:
                raise ValueError("Preflight must exercise a full in-game action trace")
            variants[variant]={"exact":True,**check}
    seconds=time.monotonic()-began
    save(evidence,{"at":utcnow(),"panel_A":ref(a),"variants":variants,
                   "new_native_matches":0,"submission_archive_created":False,"CPU_seconds":seconds,"GPU_seconds":0})
    state["budget_used"]["cpu_job_wall_hours"]+=seconds/3600
    phase["entrypoint_preflight"]=ref(evidence)
    publish(state,"Both trained entrypoint templates matched their fixed Panel A replays. A submission archive still requires the selected candidate.")
    print(ref(evidence),flush=True)


if __name__=="__main__":
    with exclusive(AUTONOMY/"hs4-controller.lock"):
        main()
