"""Verify the exact complete scientific parent and build isolated D1 actor inputs."""
import shutil
import time

from dm2_common import AUTONOMY, BASE, DECK, KEY, MODEL, PARENT, STAGE, ROOT
from dm2_common import deck, deck_hash, exclusive, idle, load, publish, ref, save, utcnow, verify
from ptcg_lab.framework_v2_training import semantic_digest
from ptcg_lab.pb2_parent import original_object
from ptcg_lab.tensor_io import load_torch

POOL=ROOT/"agents/learned/pb2-opponent-pool-v1"
TRAIN_IDS=(
    ("dm2-D1-zero-opponent",0.15,"Dragapult"),
    ("shared-43e36f74babd",0.10,"Dragapult"),
    ("shared-6237e143a5c3",0.15,"Blaziken Dragapult"),
    ("shared-10c2ec9f00b6",0.05,"Blaziken Dragapult"),
    ("shared-deffb774eab7",0.20,"Mega Lopunny Froslass"),
    ("shared-27d93fec501f",0.15,"Lillie Clefairy TeraBox"),
    ("shared-5f11d3b72fed",0.10,"Mega Excadrill Metang"),
    ("shared-6d5d118c8d17",0.05,"Slowking Kyurem"),
    ("shared-d72a3e26a900",0.025,"Hydrapple Ogerpon"),
    ("shared-a70ee44f2826",0.025,"Crustle Mega Kangaskhan"),
)


def files(folder):
    return {p.relative_to(folder).as_posix():ref(p)["sha256"]
            for p in sorted(folder.rglob("*")) if p.is_file() and "__pycache__" not in p.parts and p.suffix!=".pyc"}


def actor_bundle(name, deck_path, override=None):
    folder=ROOT/"agents/learned"/name
    expected=deck_hash(deck(deck_path))
    if not folder.exists():
        folder.mkdir()
        for subset in ("data","ptcg"):
            shutil.copytree(BASE/subset,folder/subset,ignore=shutil.ignore_patterns("__pycache__","*.pyc"))
        shutil.copyfile(BASE/"model.pt",folder/"model.pt")
        shutil.copyfile(deck_path,folder/"deck.csv")
        spec=load(BASE/"spec.json")
        spec.update(id=name,path=folder.relative_to(ROOT).as_posix(),PB1_exact_deck_sha256=expected,
                    exact_deck_sha256=expected,DM2_parent_actor_sha256=MODEL)
        if override:
            spec.update(override)
        save(folder/"spec.json",spec)
    spec=load(folder/"spec.json")
    if ref(folder/"model.pt")["sha256"]!=MODEL or deck_hash(deck(folder/"deck.csv"))!=expected or (
            spec["id"]!=name or spec["path"]!=folder.relative_to(ROOT).as_posix()):
        raise ValueError("New DM2 bundle does not have the exact frozen actor and deck")
    a=files(folder)
    b=files(BASE)
    if any(d!=b[n] for n,d in a.items() if n.startswith(("data/","ptcg/"))):
        raise ValueError("Frozen PB2-D inference runtime changed in isolated bundle")
    return folder,spec


def opponent(name,weight,archetype):
    folder=ROOT/"agents/learned"/name if name=="dm2-D1-zero-opponent" else POOL/name
    spec=load(folder/"spec.json")
    exact=deck_hash(deck(folder/"deck.csv"))
    recorded=spec.get("PB2_exact_deck_sha256",spec.get("PB1_exact_deck_sha256",spec.get("exact_deck_sha256")))
    if recorded!=exact or (
            name!="dm2-D1-zero-opponent" and not exact.startswith(name.removeprefix("shared-"))):
        raise ValueError(f"Historical deck and spec differ for {name}")
    if ref(folder/"model.pt")["sha256"]!=spec["model_sha256"]:
        raise ValueError(f"Frozen opponent actor model differs for {name}")
    core={k:spec[k] for k in ("kind","lineage","parameters","model_sha256","model_extensions","feature_schema")}
    return {**core,"id":name,"path":folder.relative_to(ROOT).as_posix(),
            "weight":weight,"archetype":archetype,"exact_deck_sha256":exact,"files":files(folder)}


def audit(phase):
    authority=load(verify(phase["authority"]))
    seal=load(verify(authority["scientific_parent"]))
    proof_path=verify(seal["full_CPU_archive_proof"])
    prior=load(proof_path)
    catalog_path=proof_path.with_name("verified-archive-catalog.json")
    catalog=load(catalog_path)
    if not all((prior["all_full_original_hashes_verified"],prior["two_recovery_points_retained"],
                prior["within_800_seconds"],catalog["all_full_raw_and_encoded_SHA256_verified"])):
        raise ValueError("The scientific parent's original archive has an open issue")
    index=PARENT/"remote-results/recovery-v2.json"
    point=seal["latest_point"]
    if load(index)["points"][-1]!=point or ref(index)["sha256"]!=prior["source_v2_index_sha256"]:
        raise ValueError("Parent recovery index moved")
    objs={row["sha256"]:row for row in catalog["objects"]}
    model=original_object(ROOT,objs[point["model"]["object"]["sha256"]])
    tail=original_object(ROOT,objs[point["tail"]["sha256"]])
    full={**model,**tail}
    semantic=full.pop("state_semantic_sha256")
    full.pop("v2_reference_map",None)
    actor=load_torch(verify(seal["export"]["model"]),map_location="cpu",weights_only=True)
    if (semantic_digest(full)!=semantic or semantic!=seal["full_state_semantic_sha256"]
            or semantic_digest(actor)!=semantic_digest(full["model"])
            or not full["optimizer"]["state"] or not full["rng"]["cuda"] or not full["cpu_sampler_rng"].numel()
            or full["PB2_arm"]!="D" or full["version"]!=4 or full["model_state_revision"]!=217
            or full["unique_PPO_trained_decisions"]!=32810 or full["next_series_id"]!=154
            or full.get("partial_ppo") or full["archive_state"]["live_expected"]):
        raise ValueError("Exact actor, critic, Adam, all RNG, update and empty pending state required")
    return {"parent_seal":authority["scientific_parent"],"parent_index":ref(index),"parent_point":point,
            "archive_catalog":ref(catalog_path),"original_ack_receipt":seal["full_CPU_archive_proof"],
            "original_full_semantic_sha256":semantic,"actor_semantic_sha256":semantic_digest(actor),
            "parent_cpu_sampler_exact":True,"parent_update_version":4,"parent_revision":217,
            "parent_effective_unique":32810,"parent_next_series":154,"parent_pending":0}


def main():
    with exclusive(AUTONOMY/"hs4-controller.lock"):
        started=time.monotonic()
        state=idle()
        phase=state["forward_phases"][KEY]
        if not phase.get("cleanup_receipt") or (STAGE/"PARENT_AND_D1_BINDING.json").exists():
            raise ValueError("Expected first preparation after completed cleanup")
        parent=audit(phase)
        replacement=POOL/"shared-888f4a92d894/deck.csv"
        if deck_hash(deck(replacement))!=DECK:
            raise ValueError("The chosen D1 is not the confirmed exact deck")
        folder,spec=actor_bundle("dm2-D1-bundle",replacement)
        zero,zero_spec=actor_bundle("dm2-D1-zero-opponent",replacement)
        pool=[opponent(*x) for x in TRAIN_IDS]
        if abs(sum(x["weight"] for x in pool)-1)>1e-12 or len({x["exact_deck_sha256"] for x in pool})!=10:
            raise ValueError("Exact independent fixed training pool failed")
        panel=STAGE/"TRAIN_LEAGUE_REQUESTED.json"
        save(panel,{"at":utcnow(),"mixture":{"fixed_diverse":1.0,"historical_learner":0.0,
                  "latest_frozen_learner":0.0,"weakness_training_opponents":0.0},"opponents":pool,
                  "scope":"Requested training distribution. Holdout conflict resolution must be bound separately before science."})
        origin=STAGE/"PARENT_AND_D1_BINDING.json"
        save(origin,{"at":utcnow(),**parent,"bundle_path":spec["path"],"own_deck_bindings":{"D":DECK},
                     "deck_source":ref(replacement),"frozen_actor_model":ref(folder/"model.pt"),
                     "D1_bundle_files":files(folder),"D1_zero_spec":ref(zero/"spec.json"),
                     "training_league_requested":ref(panel),"new_optimizer_steps":0})
        phase["parent_restore_audit"]=ref(origin)
        phase["requested_training_league"]=ref(panel)
        state["budget_used"]["cpu_job_wall_hours"]+=(time.monotonic()-started)/3600
        publish(state,"DM2 parent and D1 are locally verified. The exact holdout overlap is pending user resolution.")
        print(ref(origin),flush=True)


if __name__=="__main__":
    main()
