"""Register the explicit DM3 authority without rewriting historical receipts."""
import argparse
from pathlib import Path
import shutil

from dm3_common import (AUTHORITY, AUTONOMY, BC_MODEL, BC_ORIGIN, D1, DM2, DM2_RELEASE, GIB, KEY, OWNER,
                        PARENT_BUNDLE, PARENT_MODEL, PARENT_RUN, REQUESTED_BC_ORIGIN, ROOT, STAGE,
                        deck, deck_hash, digest, exclusive, idle, load, publish, ref, save, utcnow, verify)
from ptcg_lab.remote_lease import validate_no_unreconciled_remote


def activate(instruction):
    state=idle()
    if KEY in state["forward_phases"] or AUTHORITY.exists() or state["current_phase"]!="DM2_ARCHIVED":
        raise ValueError("DM3 is a single forward activation after sealed DM2")
    current=state["forward_phases"]["DM2"]
    closure=load(verify(current["closure"]))
    validation=load(verify(closure["validation"]))
    parent=current["arms"]["D"]
    seal=load(verify(parent["latest_state_seal"]))
    proof=load(verify(parent["latest_full_archive_audit"]))
    bc_spec=load(BC_ORIGIN/"spec.json")
    latest=load(AUTONOMY/"latest-continuation.json")
    if latest["active_run_id"] or latest["current_phase"]!="DM2_ARCHIVED":
        raise ValueError("DM2 continuation is not at its archived terminal state")
    validate_no_unreconciled_remote(ROOT,state)
    if (parent["latest_scientific_source"]!=PARENT_RUN or parent["actual_effective_unique"]!=98389
            or seal["latest_point"]["cursor"]["version"]!=12 or seal["latest_pending_decisions"]!=0
            or not proof["two_recovery_points_retained"] or not proof["all_full_original_hashes_verified"]
            or digest(verify(parent["exported_endpoint"]["model"]))!=PARENT_MODEL
            or deck_hash(deck(PARENT_BUNDLE/"deck.csv"))!=D1 or digest(BC_ORIGIN/"model.pt")!=BC_MODEL
            or bc_spec["model_sha256"]!=BC_MODEL or bc_spec["checkpoint_version"]!=120
            or bc_spec["source_original_full_model"]!=REQUESTED_BC_ORIGIN.relative_to(ROOT).as_posix()
            or not validation["complete"] or validation["selected"]!="DM2_D1_ENERGY"):
        raise ValueError("DM2 terminal or BC origin byte identity differs")
    verify(closure["package"])
    verify(parent["latest_archive_catalog"])
    source=Path(instruction).read_bytes()
    if "DM3-top100-bc-and-league-ppo-20261210" not in source.decode("utf-8-sig"):
        raise ValueError("The source is not the user's current DM3 authorization")
    recorded=STAGE/"DIRECT_USER_INSTRUCTION.txt"
    with recorded.open("xb") as f:
        f.write(source)
    backup=STAGE/"before_activation"
    backup.mkdir(exist_ok=False)
    for name in ("AGENTS.md","research/autonomy/CURRENT_GOAL.md","research/autonomy/policy.json",
                 "research/autonomy/state.json","research/autonomy/latest-continuation.json",
                 str((DM2/"STAGE_REPORT.md").relative_to(ROOT)),
                 str((DM2_RELEASE/"RELEASE_VALIDATION.json").relative_to(ROOT))):
        path=ROOT/name
        shutil.copyfile(path,backup/path.name)
        if digest(backup/path.name)!=digest(path):
            raise ValueError("A required original-byte activation record changed")
    policy_path=AUTONOMY/"policy.json"
    policy=load(policy_path)
    budget=policy["budget"]
    reserves={"GPU_hours":8,"CPU_hours":12,"research_raw":6,"physical_free_GiB":20}
    if (budget["gpu_job_wall_hours_reserved_final"],budget["cpu_job_wall_hours_reserved_final"],
            policy["stopping"]["new_raw_research_runs_reserved_final"],budget["disk_free_gib_min"])!=(8,12,6,20):
        raise ValueError("Protected reserves differ")
    free=shutil.disk_usage(ROOT).free/GIB
    if free<20:
        raise OSError("Physical free space is below the explicit stage floor")
    limits={"engineering":6,"training":6,"evaluation":12}
    save(AUTHORITY,{"at":utcnow(),"chat":OWNER,"named_stage":STAGE.name,"source":ref(recorded),
         "parent_run_id":PARENT_RUN,"parent_state":parent["latest_state_seal"],
         "parent_model_sha256":PARENT_MODEL,"D1_exact_deck_sha256":D1,
         "BC_origin":ref(BC_ORIGIN/"model.pt"),"BC_origin_provenance":ref(BC_ORIGIN/"spec.json"),
         "BC_requested_path_current_bytes":ref(REQUESTED_BC_ORIGIN/"model.pt"),
         "BC_fresh_optimizer_and_zero_inherited_PPO_cursor":True,"BC_scientific_PPO_credit":0,"BC_fixed_passes":1,
         "BC_epoch_actor_learning_rate":3e-5,"BC_max_gradient_norm":0.5,"BC_train_full_actor":True,
         "PPO_target_effective_unique":163925,"PPO_increment":65536,"GPU_hours":16,"CPU_hours":20,
         "raw_total":24,"raw_limits":limits,"reserves":reserves,"nominal_BC_GPU_hours":1.5,
         "forward_measured_margin_fraction":.30,"project_capacity_examples":{"GPU_hours":328,"local_logical_GiB":415,"local_warning_GiB":395},
         "server_root":"/srv/storage4/project_user/ptcg-hybrid-v3","GPU_indices":[4,5,6,7],
         "server_CPU":4,"server_RAM_GiB":48,"training_ticket_net_seconds_max":28800,
         "checkpoint_max_interval":800,"checkpoint_trigger":740,
         "Kaggle_uploads_allowed":0,"new_chats_agents_heartbeats":False})
    authority=ref(AUTHORITY)
    preserved={}
    old_dm2=load(verify(current["activation"]))
    for rel,entry in old_dm2["protected_files"].items():
        verify(entry)
        preserved[rel]=entry
    for root in (PARENT_BUNDLE,BC_ORIGIN,REQUESTED_BC_ORIGIN,DM2_RELEASE):
        for f in sorted(root.rglob("*")):
            if f.is_file() and "__pycache__" not in f.parts and f.suffix!=".pyc":
                preserved[f.relative_to(ROOT).as_posix()]=ref(f)
    activation=STAGE/"ACTIVATION.json"
    save(activation,{"at":utcnow(),"authority":authority,"sole_controller_chat":OWNER,
         "prior_controller_receipt":state["controller_handoff_receipt"],
         "prior_DM2_closure":current["closure"],"protected_files":preserved,"physical_free_GiB":free,
         "parent_archive_catalog":parent["latest_archive_catalog"],"reserves":reserves,
         "snapshots":[ref(p) for p in sorted(backup.iterdir())],"historical_goal_identity_preserved":True})
    state["controller_handoff_receipt"]=ref(activation)
    state["forward_phases"][KEY]={"status":"preparing","authority":authority,"activation":ref(activation),
         "baseline_budget_used":state["budget_used"].copy(),"GPU_hours_max":16,"CPU_hours_max":20,
         "combined_hours_max":36,"raw_limits":limits,"total_raw_max":24,"training_run_ids":[],
         "evaluation_run_ids":[],"engineering_run_ids":[],"scientific_training_admitted":False,
         "PPO_acceptance_complete":False,"upload_allowed":False,
         "arms":{"D":{"latest_scientific_source":PARENT_RUN,"latest_state_seal":parent["latest_state_seal"],
                      "latest_archive_catalog":parent["latest_archive_catalog"],"actual_effective_unique":98389,
                      "training_finished":False,"positive_optimizer_state_exists":True}}}
    policy.setdefault("forward_authorizations",{})[KEY]=authority
    save(policy_path,policy)
    publish(state,"Freeze deterministic intact BO3 split and train/validation deck exclusions; prepare DM3 supervised and PPO routes.")
    print(ref(activation))


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("instruction")
    args=parser.parse_args()
    with exclusive(AUTONOMY/"hs4-controller.lock"):
        activate(args.instruction)
