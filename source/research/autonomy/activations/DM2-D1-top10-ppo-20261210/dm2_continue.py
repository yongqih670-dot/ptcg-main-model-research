"""Finite succession of original DM2 science segments, then isolated local evaluation."""
import os
import subprocess
import sys

from dm2_common import AUTONOMY, KEY, ROOT, STAGE, exclusive, idle, publish, ref, save, utcnow, verify
from dm2_panels import A, ARMS, B, existing


def run(file,*args):
    subprocess.run([sys.executable,"-B","-u",str(STAGE/file),*args],
                   cwd=ROOT,env={**os.environ,"PYTHONDONTWRITEBYTECODE":"1","PYTHONUTF8":"1"},check=True)


def admit_training():
    with exclusive(AUTONOMY/"hs4-controller.lock"):
        state=idle()
        phase=state["forward_phases"][KEY]
        for key in ("authority","real_difference_acceptance","requested_training_league","protocol","parent_restore_audit"):
            verify(phase[key])
        if phase.get("training_admission"):
            verify(phase["training_admission"])
            return
        if not phase["PPO_acceptance_complete"] or phase["training_run_ids"] or phase["evaluation_run_ids"]:
            raise ValueError("DM2 needs accepted engineering before opening its first scientific run")
        invariants=STAGE/"EVALUATION_INVARIANTS.json"
        if not invariants.exists():
            save(invariants,{"at":utcnow(),"arms":ARMS,"panel_A":[existing(name) for name in A],
                    "panel_B_original_request":B,"panel_B_conflict":ref(STAGE/"REQUESTED_PANEL_B_EXACT_OVERLAP.json"),
                    "panel_B_conflicting_slots_require_resolution_before_evaluation":True,
                    "A_B_BO3_per_arm_opponent_seat":40,"A_total":2560,"B_total":1920,
                    "C_total":400,"C_per_physical_seat":200,
                    "C_selection":"Sum of A and B equal-weight scores, prefer DM2_D1 for a difference below 0.003.",
                    "stratified_complete_BO3_bootstrap_repetitions":20000})
        admission=STAGE/"TRAINING_ADMISSION.json"
        if not admission.exists():
            save(admission,{"at":utcnow(),"authority":phase["authority"],"engineering":phase["real_difference_acceptance"],
                            "source":phase["parent_restore_audit"],"scientific_protocol":phase["protocol"],
                            "exact_authorized_PPO_opponents":phase["requested_training_league"],
                            "independent_evaluation_preregistration":ref(invariants)})
        phase.update(training_admission=ref(admission), frozen_PPO_opponents=phase["requested_training_league"],
                     scientific_training_admitted=True,status="ready")
        publish(state,"The exact authorized D1 PPO roster is frozen. Resolve the two Panel B slots before evaluation.")


def main():
    admit_training()
    state=idle()
    phase=state["forward_phases"][KEY]
    for k in ("real_difference_acceptance","training_admission","frozen_PPO_opponents"):
        verify(phase[k])
    while not phase["arms"]["D"]["training_finished"]:
        pending=phase["training_run_ids"]
        local_only=phase.get("local_preview_failures",{}).get(pending[-1]) if pending else None
        if local_only:
            verify(local_only)
        if pending and phase["arms"]["D"]["latest_scientific_source"]!=pending[-1] and not local_only:
            if state["last_run_id"]!=pending[-1]:
                raise ValueError("An exact latest scientific raw needs original terminal reconciliation")
            run("dm2_seal.py","--run",pending[-1])
        else:
            if len(pending)>=phase["raw_limits"]["training"]:
                raise ValueError("DM2 has no registered remaining training raw within this allocation")
            run("dm2_register.py","science")
        state=idle()
        phase=state["forward_phases"][KEY]
    if not (STAGE/"PANEL_A.json").exists():
        run("dm2_local.py","A")
    phase=idle()["forward_phases"][KEY]
    if not phase.get("holdout_resolution") or not phase.get("frozen_evaluation"):
        print("Verified endpoint complete. Resolve Panel B exact-deck conflicts before evaluation.",flush=True)
        return
    for key in ("holdout_resolution","frozen_evaluation"):
        verify(phase[key])
    for mode in ("B","C","package"):
        result=STAGE/f"PANEL_{mode}.json" if mode!="package" else ROOT/"releases/validation/dm2-d1-top10-ppo-20261210/RELEASE_VALIDATION.json"
        if not result.exists():
            run("dm2_local.py",mode)
    run("dm2_report.py")


if __name__=="__main__":
    main()
