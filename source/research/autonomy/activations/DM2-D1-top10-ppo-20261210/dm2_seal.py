"""Accept the engineering-only D1 cut or seal only the original scientific continuation."""
import argparse
import shutil
import time

from dm2_common import AUTONOMY, DECK, KEY, PARENT_RUN, ROOT, STAGE
from dm2_common import deck, deck_hash, exclusive, idle, load, publish, ref, save, utcnow, verify
from ptcg_lab.pb2_archive_audit import run as archive_audit
from ptcg_lab.pb2_gpu_checks import validate_parity_metrics
from ptcg_lab.pb2_server_agent import DM2_AUTH, DM2_BUNDLE, DM2_TARGET
from ptcg_lab.remote_lease import validate_no_unreconciled_remote


def archive(scope,folder,boundary):
    lease=load(folder/"remote-job.json")
    validate_no_unreconciled_remote(ROOT,{"remote_job":lease})
    path=folder/"postflight"/folder.name
    path.mkdir(parents=True,exist_ok=True)
    if not (path/"metrics.json").exists():
        config={"project_path":str(ROOT),"source_run_id":folder.name,"latest_only":not scope["engineering_only"]}
        if boundary:
            config.update(interrupted_CPU_only=True,interrupted_scope=ref(boundary),
                          DM2_storage_boundary_reconciliation=True)
        archive_audit(config,path)
    proof=load(path/"metrics.json")
    if (not proof["complete"] or proof["source_run_id"]!=folder.name or not proof["two_recovery_points_retained"]
            or not proof["within_800_seconds"] or not proof["all_full_original_hashes_verified"]):
        raise ValueError("Owned local terminal archive or cold proof is incomplete")
    return path,proof


def checked(scope,folder,boundary):
    results=folder/"remote-results"
    restored=load(results/"complete-inherited-state-restore.json")
    cuda=load(results/"latest-exact-GPU-restore.json")
    configured=scope["source_v2"]["point"]["cursor"]
    loaded=load(results/"DM2-own-deck-binding.json")
    if (not cuda["model_optimizer_all_RNG_exact"] or not restored["all_rng_and_CPU_sampler_exact"]
            or restored["source_run_id"]!=scope["source_run_id"] or cuda["source_run_id"]!=scope["source_run_id"]
            or restored["actual_unique"]!=configured["trained_decisions"] or restored["version"]!=configured["version"]
            or loaded["exact_deck_sha256"]!=DECK or loaded["bundle"]!=DM2_BUNDLE):
        raise ValueError("Actual D1 and all inherited state were not restored")
    live={"binding":ref(results/"DM2-own-deck-binding.json"),"exact_GPU":ref(results/"latest-exact-GPU-restore.json"),
            "full_inherited_state":ref(results/"complete-inherited-state-restore.json"),
            "cold_recovery":None if boundary else ref(results/"framework-v2-cold-recovery.json")}
    if boundary:
        live["terminal_cold_deferred_to_next_exact_GPU_restore"]=ref(boundary)
    return live


def engineering_ready(state,phase,folder,scope,proof_path,proof,live):
    if proof["actual_unique"]!=32810 or proof["new_PPO_updates"]!=4 or proof["latest_pending_decisions"]<512:
        raise ValueError("D1 differential cut needs actual complete native samples and zero new PPO credit")
    if any(p["model_state_revision"]!=217 for p in proof["checked_points"]):
        raise ValueError("Disposable engineering changed an inherited optimizer state")
    parity=folder/"remote-results/PB2-real-input-parity.json"
    values=load(parity)
    validate_parity_metrics(values)
    if not values["complete"] or values["real_decisions"]!=proof["latest_pending_decisions"]:
        raise ValueError("Numerical acceptance needs the full actual D1 engineering rollout")
    cold=load(verify(live["cold_recovery"]))
    if len(cold["two_points"])!=2 or not all(x["full_CPU_and_GPU_values_RNG_exact"] for x in cold["two_points"]):
        raise ValueError("Both disposable original-current cold points must pass")
    prior=load(parent_acceptance())
    prior.update(at=utcnow(),DM2_authority=DM2_AUTH,DM2_actual_D1_static_parity=ref(parity),
                 DM2_actual_D1_archive=ref(proof_path/"metrics.json"),DM2_actual_D1_restore=live,
                 DM2_exact_deck_sha256=DECK,DM2_original_source=PARENT_RUN,DM2_engineering_job=folder.name,
                 DM2_engineering_sample_decisions=proof["latest_pending_decisions"],DM2_optimizer_steps=0,
                 DM2_engineering_sample_or_checkpoint_adoption=False)
    dest=STAGE/"DM2_REAL_D1_ACCEPTANCE.json"
    save(dest,prior)
    phase.update(real_difference_acceptance=ref(dest),PPO_acceptance_complete=True,status="ready")
    phase["scientific_training_admitted"]=bool(phase.get("holdout_resolution"))
    return ref(dest)


def parent_acceptance():
    return verify(load(ROOT/"runs"/PARENT_RUN/"config.json")["PB2_acceptance_bundle"])


def science_seal(state,phase,folder,scope,path,proof,live):
    if not (proof.get("positive_optimizer_evidence") or {}).get("complete"):
        raise ValueError("No evidence of positive PPO against the frozen DM2 parent")
    arm=phase["arms"]["D"]
    if arm["latest_scientific_source"]!=scope["source_run_id"] or folder.name!=phase["training_run_ids"][-1]:
        raise ValueError("Only the exact terminal latest scientific segment is sealable")
    count=proof["actual_unique"]
    finished=count>=DM2_TARGET
    if finished and (not proof["endpoint_model"] or not live["cold_recovery"] or proof["latest_pending_decisions"]
                     or proof["checked_points"][-1]["partial_PPO"]):
        raise ValueError("A qualified endpoint must have a complete full update and exact separate inference export")
    endpoint=None
    if finished:
        name="dm2-D1-top10-ppo-endpoint"
        folder_out=ROOT/"agents/learned"/name
        if folder_out.exists():
            raise FileExistsError("Never overwrite an existing PPO endpoint")
        shutil.copytree(ROOT/DM2_BUNDLE,folder_out,ignore=shutil.ignore_patterns("model.pt","__pycache__","*.pyc"))
        shutil.copyfile(verify(proof["endpoint_model"]),folder_out/"model.pt")
        d=load(folder_out/"spec.json")
        d.update(id=name,path=folder_out.relative_to(ROOT).as_posix(),
                 model_sha256=proof["endpoint_model"]["sha256"],training_run_id=folder.name,
                 exact_deck_sha256=DECK,checkpoint_version=proof["latest_point"]["cursor"]["version"],
                 original_parent_stage_unique=32810,stage_effective_unique=count-32810,
                 lineage_effective_unique=939244+count,stage_PPO_updates=proof["new_PPO_updates"]-4,
                 scientific_training_decisions=count-32810,DM2_full_archive=ref(path/"metrics.json"))
        save(folder_out/"spec.json",d)
        if deck_hash(deck(folder_out/"deck.csv"))!=DECK:
            raise ValueError("Final learner export changed the exact D1 deck")
        endpoint={"bundle_path":d["path"],"spec":ref(folder_out/"spec.json"),"model":ref(folder_out/"model.pt"),
                  "deck":ref(folder_out/"deck.csv")}
    seal=folder/"SCIENTIFIC_PPO_STATE_SEALED.json"
    save(seal,{"at":utcnow(),"complete":finished,"engineering_only":False,"learning_role":"D","source_run_id":folder.name,
               "DM2_authority":DM2_AUTH,"original_parent":phase["parent_restore_audit"],
               "actual_effective_unique":count,"DM2_new_effective_unique":count-32810,
               "nominal_fixed_effective_unique_target":DM2_TARGET,"whole_BO3_minibatch_overshoot":max(0,count-DM2_TARGET),
               "actual_PPO_updates":proof["new_PPO_updates"],"DM2_new_PPO_updates":proof["new_PPO_updates"]-4,
               "latest_pending_decisions":proof["latest_pending_decisions"],"partial_PPO_preserved":proof["checked_points"][-1]["partial_PPO"],
               "full_CPU_archive_proof":ref(path/"metrics.json"),"all_original_hash_ACKs_and_two_recovery_points_verified":True,
               "full_state_semantic_sha256":proof["full_state_semantic_sha256"],"latest_point":proof["latest_point"],
               "export":endpoint,"live_D1_target_and_restore":live,"no_engineering_or_test_input_adoption":True,
               "no_best_checkpoint_selected":True})
    arm.update(latest_scientific_source=folder.name,latest_state_seal=ref(seal),latest_full_archive_audit=ref(path/"metrics.json"),
               latest_archive_catalog=ref(path/"verified-archive-catalog.json"),training_finished=finished,
               actual_effective_unique=count,stage_new_effective_unique=count-32810)
    if endpoint:
        arm["exported_endpoint"]=endpoint
        phase["status"]="training_complete"
    return ref(seal)


def check_and_publish(run_id):
    started=time.monotonic()
    state=idle()
    phase=state["forward_phases"][KEY]
    folder=ROOT/"runs"/run_id
    if folder.resolve().parent!=ROOT/"runs":
        raise ValueError("Owned run ID only")
    scope=load(folder/"config.json")
    if scope["PB2_authorization"]!=DM2_AUTH:
        raise ValueError("Cannot seal an earlier phase")
    listkey="engineering_run_ids" if scope["engineering_only"] else "training_run_ids"
    if not phase[listkey] or phase[listkey][-1]!=run_id or state["last_run_id"]!=run_id:
        raise ValueError("Only the current terminal raw can be sealed")
    attempts=load(folder/"attempts.json")
    boundary=None
    if len(attempts)!=1:
        raise ValueError("Expected exactly one immutable raw attempt")
    if attempts[0]["status"] not in ("completed","checkpointed"):
        boundary=verify(phase["storage_boundary_evidence"])
        if scope["engineering_only"] or boundary.parent!=folder or attempts[0]["status"]!="failed":
            raise ValueError("This raw needs terminal failure reconciliation before admission")
    live=checked(scope,folder,boundary)
    path,proof=archive(scope,folder,boundary)
    if scope["engineering_only"]:
        receipt=engineering_ready(state,phase,folder,scope,path,proof,live)
    else:
        receipt=science_seal(state,phase,folder,scope,path,proof,live)
    state["budget_used"]["cpu_job_wall_hours"]+=(time.monotonic()-started)/3600
    overhead=STAGE/"LOCAL_PREPARATION_ACCOUNTING.json"
    if not overhead.exists():
        scopes=(STAGE/"INCUMBENT_PACKAGE_SMOKE.json",STAGE/"INCUMBENT_EVALUATOR_PARITY.json")
        measured=[{"scope":ref(p),"CPU_seconds":load(p)["CPU_seconds"]} for p in scopes if p.exists()]
        measured.append({"scope":"First local input assembly ended before project registration; corrected historical PB2 deck hash field",
                         "CPU_seconds":4.316})
        seconds=sum(x["CPU_seconds"] for x in measured)
        save(overhead,{"at":utcnow(),"items":measured,"CPU_seconds":seconds,"GPU_seconds":0})
        state["budget_used"]["cpu_job_wall_hours"]+=seconds/3600
        phase["local_preparation_accounting"]=ref(overhead)
    publish(state,"DM2 latest verified state was sealed. Only the authorized next phase may run.")
    print(receipt,flush=True)


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("--run",required=True)
    with exclusive(AUTONOMY/"hs4-controller.lock"):
        check_and_publish(cli.parse_args().run)
