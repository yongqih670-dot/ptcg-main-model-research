"""Bind one measured DM2 ticket to the original PB2 native route."""
from pathlib import Path
import argparse
import base64
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import time

from dm2_common import AUTONOMY, DECK, GIB, KEY, MODEL, PARENT, PARENT_RUN, ROOT, STAGE
from dm2_common import exclusive, idle, load, publish, ref, save, utcnow, verify
from ptcg_lab.active_clock import AUTH as CLOCK_AUTH
from ptcg_lab.pb2_server_agent import DM2_AUTH, DM2_BUNDLE, DM2_TARGET, SOURCE_ENVELOPE_MAX
from ptcg_lab.pb2_server import input_objects, missing_cached_input_uploads, trial_source_files
from ptcg_lab.pb2_scope import validate_shared, validate_stage

DIFFERENCES = {
    "active_clock.py":"accepted live-clock handling; unchanged shared-wait accounting",
    "pb2_clock_health.py":"accepted live and terminal clock RPC handling",
    "pb2_framework.py":"DM2 gates for the original numerical acceptance",
    "pb2_prepare.py":"hash-bound D1 learner deck materialization on server",
    "pb2_runtime.py":"acceptance binding against the unchanged numerical ancestor",
    "pb2_scope.py":"new phase authority and per-run scope",
    "pb2_server.py":"exact scope, delivery allowlist and owned proof return",
    "pb2_server_agent.py":"new authority and measured protected HDD4 capacity",
    "pb2_server_worker.py":"existing accepted finite supervision and archive handling",
    "pb2_support.py":"DM2 controller accounting",
    "pb2_train.py":"one engineering-only parity call before returning without updates",
    "public_agent.py":"additional policy kinds unused by the frozen league",
    "rl_engine_worker.py":"optional reveal path disabled and fail-closed; default public transport",
    "server_workspace.py":"same bounded HDD4 capacity rules under DM2 authority",
    "storage_profile.py":"existing measured-capacity ticket support",
    "systemd_job.py":"existing bounded same-unit capacity and service startup",
    "tr17_collector.py":"optional reveal flags default false; unchanged public inputs and collection",
    "tr17_memory_agent.py":"same greedy action via unchanged score calculation",
}


def runtime_for_original(config, engineering):
    file=verify(config["framework_v3_manifest"])
    runtime=load(file)
    for name,old in runtime["runtime_sources"].items():
        new=ref(ROOT/name)["sha256"]
        if new!=old:
            reason=DIFFERENCES.get(Path(name).name)
            if reason is None:
                raise ValueError(f"Unreviewed runtime delta {name}")
            runtime.setdefault("DM2_reviewed_scope_differences",{})[name]={"previous":old,"current":new,"reason":reason}
            runtime["runtime_sources"][name]=new
    runtime["DM2_authority"]=DM2_AUTH
    runtime["reused_numerical_runtime_sha256"]=config["framework_v3_manifest"]["sha256"]
    path=STAGE/"NATIVE_RUNTIME.json"
    if not engineering:
        tested=load(path)
        differences={name for name, value in runtime["runtime_sources"].items()
                     if tested["runtime_sources"].get(name)!=value}
        if (set(tested["runtime_sources"])!=set(runtime["runtime_sources"])
                or differences!={"ptcg_lab/pb2_scope.py"}):
            raise ValueError(f"Unreviewed post-acceptance runtime changes: {differences}")
        before=ref(path)
        path=STAGE/"NATIVE_RUNTIME_SCIENCE.json"
    if path.exists():
        if load(path)!=runtime:
            raise ValueError("Frozen DM2 runtime changed")
    else:
        save(path,runtime)
    if not engineering and not (STAGE/"NATIVE_RUNTIME_ADMISSION_DELTA.json").exists():
        save(STAGE/"NATIVE_RUNTIME_ADMISSION_DELTA.json",{
            "at":utcnow(),"tested_runtime":before,"science_runtime":ref(path),
            "changed_file":"ptcg_lab/pb2_scope.py",
            "change":"Local validate() now checks exact authorized PPO roster and admission receipt; remote admission, CUDA and native numerical code are unchanged.",
            "reused_real_D1_acceptance":ref(STAGE/"DM2_REAL_D1_ACCEPTANCE.json"),
        })
    return path,runtime


def source_binding(folder, seal_path, catalog_path):
    lease=load(folder/"remote-job.json")
    proof=load(verify(load(seal_path)["full_CPU_archive_proof"]))
    if (proof["source_run_id"]!=folder.name or not proof["two_recovery_points_retained"]
            or not proof["all_full_original_hashes_verified"] or not proof["within_800_seconds"]):
        raise ValueError("Terminal original state is not fully archived")
    if folder!=PARENT and load(folder/"config.json")["engineering_only"]:
        raise ValueError("Never adopt an engineering continuation")
    index=folder/"remote-results/recovery-v2.json"
    if ref(index)["sha256"]!=proof["source_v2_index_sha256"] or load(index)["points"][-1]!=proof["latest_point"]:
        raise ValueError("Latest-only source index moved")
    catalog=load(catalog_path)
    if not catalog["all_full_raw_and_encoded_SHA256_verified"]:
        raise ValueError("A source archive lacks full original-byte SHA evidence")
    return {
        "source_run_id":folder.name,"TR17_lineage_parent_run_id":folder.name,
        "existing_restore_source":{"run_id":folder.name,"lease_epoch":lease["lease_epoch"],"identity":lease["identity"],
                                    "manifest_sha256":ref(folder/"remote-training-manifest.json")["sha256"]},
        "source_v2":{"index_sha256":ref(index)["sha256"],"point":proof["latest_point"]},
        "PB2_latest_scientific_state_seal":ref(seal_path),"local_archive_sources":catalog["objects"],
    }


def choose_gpu(observation):
    rows={}
    for line in observation["authorized_gpu_capacity"]:
        i,uuid,total,used,util=[s.strip() for s in line.split(",")]
        rows[int(i)]=(uuid,int(total),int(used),int(util))
    idle=[i for i in (6,7,4,5) if rows[i][2]<=64 and rows[i][3]<=1]
    shared=[i for i in (6,7,4,5) if rows[i][1]-rows[i][2]>=6144]
    if idle:
        choice=idle[0]
    elif shared:
        choice=shared[0]
    else:
        choice=7
    return choice,rows[choice][0],choice in idle


def prepare(state, engineering):
    started=time.monotonic()
    phase=state["forward_phases"][KEY]
    parent=load(verify(phase["parent_restore_audit"]))
    original=load(PARENT/"config.json")
    if not engineering:
        if not (phase.get("real_difference_acceptance") and phase.get("training_admission")
                and phase["frozen_PPO_opponents"]==phase["requested_training_league"]):
            raise ValueError("Require real D1 acceptance and the exact authorized training league")
        verify(phase["real_difference_acceptance"])
        verify(phase["training_admission"])
        league=load(verify(phase["frozen_PPO_opponents"]))
    else:
        league=load(verify(phase["requested_training_league"]))
    folder=PARENT
    seal=verify(parent["parent_seal"])
    catalog=verify(parent["archive_catalog"])
    if not engineering and phase["arms"]["D"]["latest_scientific_source"]!=PARENT_RUN:
        arm=phase["arms"]["D"]
        folder=ROOT/"runs"/arm["latest_scientific_source"]
        seal=verify(arm["latest_state_seal"])
        catalog=verify(arm["latest_archive_catalog"])
    restored=source_binding(folder,seal,catalog)
    if restored["source_v2"]["point"]["cursor"]["trained_decisions"]>=DM2_TARGET:
        raise ValueError("A completed endpoint cannot get another training ticket")
    base_recipe=load(ROOT/original["training_config_template"])
    settings=base_recipe["ppo"]
    if (base_recipe["amp"] is not False or base_recipe["sampling_device"]!="cpu"
            or original["framework_v2_checkpoint_cadence"]["trigger_after_seconds"]!=740):
        raise ValueError("The original finite PPO/cadence recipe differs")
    base_recipe.update(bundle_path=DM2_BUNDLE,parent_model_sha256=MODEL,target_decisions=DM2_TARGET,
                       own_deck_bindings={"D":DECK},PB2_native_acceptance=engineering)
    base_recipe["league"]["fixed_opponents"]=league["opponents"]
    base_recipe["league"]["weights"]=league["mixture"]
    suffix="engineering" if engineering else "science"
    list_name="engineering_run_ids" if engineering else "training_run_ids"
    ordinal=len(phase[list_name])+1
    stamp=f"{suffix}-{ordinal:02d}"
    recipe=STAGE/f"NATIVE_RECIPE_{stamp}.json"
    save(recipe,base_recipe)
    runtime_path,runtime=runtime_for_original(original,engineering)
    if engineering or not phase.get("protocol"):
        protocol=STAGE/"PROTOCOL.json"
        if not protocol.exists():
            save(protocol,{"at":utcnow(),"authority":DM2_AUTH,"parent":phase["parent_restore_audit"],
                           "PPO_effective_unique_decisions_per_arm":DM2_TARGET,"parent_stage_unique":32810,
                           "PPO_increment":65536,"inherited_PPO_settings":settings,"inherited_training_seed":base_recipe["seed"],
                           "safety_intervals":original["framework_v2_checkpoint_cadence"],
                           "own_deck_bindings":{"D":DECK},"bundle_path":DM2_BUNDLE,
                           "training_distribution_requested":phase["requested_training_league"],
                           "fresh_static_engineering_sample_only":True,"engineering_update_count":0,
                           "engineering_points_not_adopted":True,"evaluation_cases":[],"no_upload":True})
        phase["protocol"]=ref(protocol)
    phase["frozen_science_protocol"]=phase["protocol"]
    input_path=STAGE/"FROZEN_D1_INPUTS.json"
    if not input_path.exists():
        save(input_path,{"at":utcnow(),"own_deck_bindings":{"D":DECK},"bundle_path":DM2_BUNDLE,
                         "parent_and_bundle":phase["parent_restore_audit"],"deck_order_preserved":True,
                         "native_actor_sha256":MODEL,"inherits_original_model_critic_Adam_and_all_rng":True})
    configuration=dict(original)
    for k in ("PB2_input_bundle_delivery","PB2_preview_bound_forward","PB2_prospective_engineering_ticket",
              "PB2_engineering_case","PB2_acceptance_bundle"):
        configuration.pop(k,None)
    wall=3000 if engineering else 28800
    configuration.update(**restored,PB2_authorization=DM2_AUTH,PB2_protocol=phase["protocol"],
        PB2_science_protocol=phase["protocol"],budget_hypothesis_id="DM2",PB2_role="engineering" if engineering else "D",
        engineering_only=engineering,PB2_native_adapter_comparison=False,PB2_frozen_input_manifest=ref(input_path),
        target_decisions=DM2_TARGET,training_wall_seconds=wall,reserved_future_bytes=(2 if engineering else 4)*GIB,
        PB2_opponent_panel=phase["requested_training_league"] if engineering else phase["frozen_PPO_opponents"],
        training_config_template=ref(recipe)["path"],training_config_template_sha256=ref(recipe)["sha256"],
        framework_v3_manifest=ref(runtime_path),AC1_source_allowlist=ref(PARENT/"remote-source.json"),
        primary_change="DM2 original D complete-state continuation with exact D1 and requested Top-10-derived fixed league",
        success_criteria="Fixed effective 98346 and independent 2560/1920/400 BO3. No upload.")
    if engineering:
        configuration["PB2_engineering_case"]="collect"
    else:
        configuration["PB2_acceptance_bundle"]=phase["real_difference_acceptance"]
    measured_growth=None
    if not engineering and folder!=PARENT:
        first=folder/"server-start-observation.json"
        last=folder/"server-final-observation.json"
        attempts=folder/"attempts.json"
        baseline=load(first)["capacity"]["workspace_bytes"]
        final=load(last)["capacity"]["workspace_bytes"]
        elapsed=load(attempts)[0]["counted_execution_seconds"]
        if not 0<elapsed:
            raise ValueError("Previous scientific ticket lacks a valid storage growth measurement")
        forecast=math.ceil(max(0,final-baseline)*wall/elapsed)
        measured_growth={"baseline":ref(first),"terminal":ref(last),"accounting":ref(attempts),
                         "growth_bytes":final-baseline,"measured_counted_seconds":elapsed,
                         "forecast_bytes_at_next_wall_limit":forecast}
    sys.path.insert(0,str(ROOT/"scripts"))
    from ac1_register import observe
    observed=observe(configuration)
    if observed["owned_running_services"]:
        raise ValueError("An existing project server service is still running")
    i,u,was_idle=choose_gpu(observed)
    configuration.update(gpu_index=i,gpu_uuid=u)
    originals,_,_,_=input_objects(ROOT,ROOT,configuration)
    new=missing_cached_input_uploads(ROOT,[{"sha256":h,"bytes":p.stat().st_size} for h,p in originals.items()],
                                     configuration["PB2_input_capsule"])
    projected=measured_growth["forecast_bytes_at_next_wall_limit"] if measured_growth else 0
    predicted=max(configuration["reserved_future_bytes"],projected)+sum(x["bytes"] for x in new)
    used=sum(observed["owned_workspace_bytes_by_root"])+256*2**20
    hard=math.ceil((used+1.3*predicted+GIB)/GIB)*GIB
    if hard-used>32*GIB or observed["server_free_bytes"]-(hard-used)<20*GIB:
        raise OSError("Measured projected HDD4 ticket growth crosses the existing hard reserve")
    if shutil.disk_usage(ROOT).free < 20*GIB+12*GIB:
        raise OSError("The local stage outputs cannot fit the protected reserve")
    capfile=STAGE/f"SERVER_CAPACITY_{stamp}.json"
    save(capfile,{**observed,"at":utcnow(),"owned_bytes_plus_measurement_margin":used,"forecast_growth_bytes":predicted,
                  "prior_scientific_segment_observation":measured_growth,
                  "hard_max_bytes":hard,"protected_free_bytes":20*GIB,"GPU_index":i,
                  "GPU_was_idle":was_idle,"fallback_uses_existing_shared_capacity_gate":not was_idle})
    configuration["AC1_capacity"]={"observed_bytes":used,"physical_free_bytes":observed["server_free_bytes"],
                                 "hard_max_bytes":hard,"receipt_sha256":ref(capfile)["sha256"]}
    phase["capacity"]=configuration["AC1_capacity"]
    phase["capacity_receipt"]=ref(capfile)
    package=trial_source_files(ROOT,ROOT,configuration)
    for name,h in runtime["runtime_sources"].items():
        if hashlib.sha256(package[name]).hexdigest()!=h:
            raise ValueError(f"The transferred exact source closure differs: {name}")
    wrapper=b"from ptcg_lab.pb2_server_worker import main\nmain()\n"
    package.update({"training_check.py":wrapper,"training_worker.py":wrapper})
    transfer={p:{"base64":base64.b64encode(b).decode(),"sha256":hashlib.sha256(b).hexdigest()} for p,b in package.items()}
    source_bytes=len(json.dumps(transfer,sort_keys=True,separators=(",",":")).encode())
    if source_bytes>SOURCE_ENVELOPE_MAX:
        raise ValueError("Reviewed source closure exceeds the original upload envelope")
    policy_file=AUTONOMY/"policy.json"
    policy=load(policy_file)
    b=policy["budget"]
    previous=b.copy()
    if b["gpu_job_wall_hours_max"]!=318:
        raise ValueError("Explicit DM2 project GPU cap must remain exactly 318 h")
    b["new_workspace_artifacts_gib_max"]=max(b["new_workspace_artifacts_gib_max"],
        math.ceil(phase["baseline_budget_used"]["new_workspace_artifacts_gib"]+18))
    budget_ref=STAGE/f"FORWARD_BUDGET_{stamp}.json"
    save(budget_ref,{"at":utcnow(),"authority":DM2_AUTH,"before":previous,"after":b,"capacity":ref(capfile),
                    "projection_basis":"The first run used a 2–4 GiB historical estimate. Later scientific tickets extrapolate the prior measured growth rate to the next ticket plus 30% and a 1 GiB rounding reserve. The stage also reserves space for 4,880 official BO3 compressed replays and the package.",
                    "wall_limit_seconds":wall,"raw_limits":phase["raw_limits"],"source_envelope_bytes":source_bytes,
                    "final_reserves":{"GPU_hours":8,"CPU_hours":12,"raw":6}})
    config_file=ROOT/"configs"/f"dm2-d1-native-{stamp}.json"
    save(config_file,configuration)
    registry_path=AUTONOMY/"DM2-approved-configurations.json"
    registry=load(registry_path) if registry_path.exists() else {"authority":DM2_AUTH,"configs":{}}
    h=hashlib.sha256(json.dumps(configuration,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    registry["configs"][h]=ref(config_file)
    save(registry_path,registry)
    phase.update(status="engineering" if engineering else "science",GPU_hours_max=30,
                 CPU_hours_max=24,combined_hours_max=54,engineering_job_seconds_max=3000,
                 server_preparation_constraints={"prospective_new_server_growth_GiB_max":32},
                 active_clock_authorization=CLOCK_AUTH,latest_registered_config=ref(config_file))
    phase.setdefault("arms",{}).setdefault("D",{"latest_scientific_source":PARENT_RUN,
                   "positive_optimizer_state_exists":True,"training_finished":False,"actual_effective_unique":32810})
    phase.setdefault("budget_amendments",[]).append(ref(budget_ref))
    validate_stage(ROOT,configuration,policy,state,not engineering,False)
    validate_shared(ROOT,configuration,state)
    state["budget_used"]["cpu_job_wall_hours"]+=(time.monotonic()-started)/3600
    save(policy_file,policy)
    publish(state,f"DM2 {stamp} registered with the original shared-capacity and archival gates.")
    return config_file,stamp,wall


def preserve_local_pre_remote_failure(run_id):
    with exclusive(AUTONOMY/"hs4-controller.lock"):
        state=idle()
        phase=state["forward_phases"][KEY]
        if state["last_run_id"]!=run_id or phase["training_run_ids"][-1]!=run_id:
            raise ValueError("Only the most recent DM2 local registration failure can be recorded")
        folder=ROOT/"runs"/run_id
        configuration=load(folder/"config.json")
        attempts=load(folder/"attempts.json")
        log=folder/"stderr-01.log"
        server_receipts=("remote-job.json","remote-source.json","training-connection-attempts.json",
                         "server-preparation.json","remote-training-manifest.json","online-archive")
        if (configuration["PB2_authorization"]!=DM2_AUTH or configuration["engineering_only"]
                or configuration["source_run_id"]!=phase["arms"]["D"]["latest_scientific_source"]
                or configuration["reserved_future_bytes"]<=4*GIB
                or len(attempts)!=1 or attempts[0]["status"]!="failed"
                or any((folder/name).exists() for name in server_receipts)
                or "PB2 preview growth exceeds its measured envelope" not in log.read_text(encoding="utf-8")):
            raise ValueError("No proof of the exact pre-SSH, zero-update configuration failure")
        receipt=folder/"DM2_LOCAL_PREVIEW_FAILURE_PRESERVED.json"
        if not receipt.exists():
            save(receipt,{"at":utcnow(),"source_run_id":run_id,"configuration":ref(folder/"config.json"),
                          "attempts":ref(folder/"attempts.json"),"exception":ref(log),
                          "remote_connection_or_GPU_started":False,"scientific_decision_credit":0,
                          "original_clock_and_raw_charge_preserved":True,
                          "latest_verified_scientific_source":phase["arms"]["D"]["latest_scientific_source"],
                          "repair":"Use measured growth in the prospective measured hard limit and preserve the separate 4 GiB transport admission forecast."})
        phase.setdefault("local_preview_failures",{})[run_id]=ref(receipt)
        publish(state,"DM2 local preview failure recorded without adopting state. Continue from the last verified scientific source.")
        print(ref(receipt),flush=True)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("role",choices=("engineering","science"))
    parser.add_argument("--register-only",action="store_true")
    args=parser.parse_args()
    engineering=args.role=="engineering"
    with exclusive(AUTONOMY/"hs4-controller.lock"):
        cp,tag,seconds=prepare(idle(),engineering)
        print({"config":str(cp),"role":args.role,"net_seconds":seconds},flush=True)
        if args.register_only:
            return
        command=[sys.executable,"-X","utf8","-B","scripts/run_experiment.py","--config",str(cp),
                 "--label",f"dm2-d1-{tag}","--wall-seconds",str(seconds),
                 "--hypothesis","Exact D1 and protected original D complete-state continuation"]
        if not engineering:
            command.append("--research")
        subprocess.run(command,cwd=ROOT,env={**os.environ,"PYTHONDONTWRITEBYTECODE":"1"},check=True)


if __name__=="__main__":
    main()
