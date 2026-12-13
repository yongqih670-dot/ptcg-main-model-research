"""Claim only the newly authorized phase and archive the previous controller state."""
import shutil
from dm2_common import AUTONOMY, BASE, DECK, DM1, GIB, KEY, MODEL, ORIGIN, OWNER, PARENT, PARENT_RUN
from dm2_common import RELEASE, ROOT, STAGE, digest, exclusive, load, publish, ref, save, utcnow, verify


def main():
    sp = AUTONOMY/"state.json"
    pp = AUTONOMY/"policy.json"
    lp = AUTONOMY/"latest-continuation.json"
    with exclusive(AUTONOMY/"hs4-controller.lock"):
        state,policy,latest = map(load,(sp,pp,lp))
        if KEY in state["forward_phases"]:
            raise ValueError("DM2 already has a controller claim")
        if state["current_phase"]!="DM1_TOP100_DECK_AND_ENDGAME_ARCHIVED" or any((
                state.get("active_job"),state.get("active_run_id"),latest.get("active_run_id"),
                (AUTONOMY/"job.lock").exists())):
            raise ValueError("Prior stage or local job is still active")
        from ptcg_lab.remote_lease import validate_no_unreconciled_remote
        validate_no_unreconciled_remote(ROOT,state)
        dm1 = load(verify(state["forward_phases"]["DM1_TOP100_DECK_AND_ENDGAME"]["closure"]))
        c = next(r for r in dm1["results"] if r["path"].endswith("/CLEANUP_CANDIDATES.json"))
        verify(c)
        original = {p.relative_to(ROOT).as_posix(): ref(p) for root in (BASE,ORIGIN,RELEASE)
                    for p in sorted(root.rglob("*")) if p.is_file()}
        if digest(BASE/"model.pt")!=MODEL:
            raise ValueError("PB2-D protected actor identity drifted")
        initial = STAGE/"before_activation"
        initial.mkdir(exist_ok=True)
        for path in (sp,pp,lp):
            shutil.copyfile(path,initial/path.name)
            verify({**ref(initial/path.name),"sha256":digest(path)})
        protected = {"GPU_hours":8,"CPU_hours":12,"research_raw":6,"physical_free_GiB":20}
        b = policy["budget"]
        if (b["gpu_job_wall_hours_max"],b["gpu_job_wall_hours_reserved_final"],b["cpu_job_wall_hours_reserved_final"],
                policy["stopping"]["new_raw_research_runs_reserved_final"],b["disk_free_gib_min"])!=(295,8,12,6,20):
            raise ValueError("Initial budget or protected reserves differ")
        auth=AUTONOMY/"authorizations/DM2-D1-top10-ppo-20261210.json"
        save(auth,{"at":utcnow(),"source":"Direct user instruction in this chat on 2026-12-10 Asia/Shanghai",
                   "chat":OWNER,"named_stage":STAGE.name,"registered_cleanup":c,
                   "parent_run_id":PARENT_RUN,"scientific_parent":ref(PARENT/"SCIENTIFIC_PPO_STATE_SEALED.json"),
                   "parent_endpoint_sha256":MODEL,"D1_exact_deck_sha256":DECK,"effective_unique_increment":65536,
                   "effective_unique_target":98346,"GPU_project_hours_cap":318,"final_reserves":protected,
                   "server_root":"/srv/storage4/project_user/ptcg-hybrid-v3","GPU_indices":[4,5,6,7],
                   "server_CPU":4,"server_RAM_GiB":48,"training_ticket_net_seconds_max":28800,
                   "checkpoint_max_interval":800,"checkpoint_trigger":740,"protected_roots":[str(p.relative_to(ROOT)) for p in (BASE,ORIGIN,RELEASE)],
                   "GPU_CPU_probability_value_gate":0.0001,"old_tasks_closed":True,"upload":False})
        authority=ref(auth)
        receipt=STAGE/"ACTIVATION.json"
        save(receipt,{"at":utcnow(),"authority":authority,"sole_controller_chat":OWNER,
                      "prior_controller_chat":state["controller_thread_id"],
                      "prior_receipts_still_preserved":True,"snapshots":[ref(p) for p in sorted(initial.glob("*.json"))],
                      "protected_files":original,"physical_free_GiB":shutil.disk_usage(ROOT).free/GIB,
                      "GPU_budget_before":295,"GPU_budget_after":318,"reserves":protected})
        b["gpu_job_wall_hours_max"]=318
        policy.setdefault("forward_authorizations",{})[KEY]=authority
        state["controller_thread_id"]=OWNER
        state["controller_handoff_receipt"]=ref(receipt)
        state["forward_phases"][KEY]={"status":"preflight","authority":authority,"activation":ref(receipt),
            "baseline_budget_used":state["budget_used"].copy(),"cleanup_manifest":c,"training_run_ids":[],
            "evaluation_run_ids":[],"engineering_run_ids":[],"scientific_training_admitted":False,"upload_allowed":False,
            "raw_limits":{"engineering":6,"training":4,"evaluation":4}}
        save(pp,policy)
        publish(state,"Revalidate exact redundant copies and the complete original D parent. Freeze holdout resolution before any science.")
        print(ref(receipt))


if __name__=="__main__":
    main()
