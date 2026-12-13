"""Exact-deck overlap evidence and deterministic A/B/C schedule registration."""
from collections import Counter
from pathlib import Path
import argparse
import random
import shutil
import time

from dm2_common import AUTONOMY, DM1, KEY, RELEASE, ROOT, STAGE
from dm2_common import deck, deck_hash, exclusive, idle, load, publish, ref, save, utcnow, verify
from dm2_parent import POOL, files, opponent

PANEL_FIXTURE=AUTONOMY/"activations/DH1-direct-hand-20261129/FORMAL_EVALUATION_BINDING.json"
A=("shared-deffb774eab7","shared-27d93fec501f","shared-6237e143a5c3","shared-43e36f74babd",
   "shared-888f4a92d894","shared-5f11d3b72fed","shared-6d5d118c8d17","PB1-heldout-parent-kangaskhan")
B=("shared-9fc23c2b3b1b","shared-b450c2ddc428","shared-aa954ea019ea","shared-ddb0c0c25290",
   "PB1-heldout-parent-kangaskhan","PB1-heldout-stock-grass")
ARMS=("D0_ENERGY","D1_ZERO","DM2_D1","DM2_D1_ENERGY")
A_FROZEN=STAGE/"FROZEN_PANEL_A.json"
B_COMMON=STAGE/"FROZEN_PANEL_B_COMMON.json"


def existing(name):
    panel=load(PANEL_FIXTURE)["opponents"]
    if name in panel:
        spec=panel[name]
        folder=ROOT/spec["path"]
        if deck_hash(deck(folder/"deck.csv"))!=spec["exact_deck_sha256"]:
            raise ValueError(f"{name} is no longer the original exact deck")
        for fn,h in spec.get("files",{}).items():
            verify({"path":(folder/fn).relative_to(ROOT).as_posix(),"sha256":h})
        if spec.get("model_sha256"):
            verify({"path":(folder/"model.pt").relative_to(ROOT).as_posix(),"sha256":spec["model_sha256"]})
        return spec
    return opponent(name,1.0,load(POOL/name/"spec.json").get("PB2_archetype",name))


def overlaps():
    train=load(STAGE/"TRAIN_LEAGUE_REQUESTED.json")
    by_hash={p["exact_deck_sha256"]:p["id"] for p in train["opponents"]}
    result=[]
    for name in B:
        spec=existing(name)
        h=spec["exact_deck_sha256"]
        result.append({"requested_evaluation_id":name,"exact_deck_sha256":h,"training_id":by_hash.get(h)})
    save(STAGE/"REQUESTED_PANEL_B_EXACT_OVERLAP.json",{"at":utcnow(),"requested_training":ref(STAGE/"TRAIN_LEAGUE_REQUESTED.json"),
         "requested_panel_B":result,"strict_zero_deck_overlap_possible_with_both_exact_requested_lists":not any(x["training_id"] for x in result)})
    return result


def grass_alt():
    root=ROOT/"agents/candidates/h007-prime-catcher"
    spec=load(root/"spec.json")
    return {**spec,"id":"dm2-B-grass-prime-catcher","exact_deck_sha256":deck_hash(deck(root/"deck.csv")),
            "files":files(root),"source_frozen_spec":ref(root/"spec.json")}


def kangaskhan_alt():
    data=load(DM1/"META_INPUT_ROWS.json")["decks"]
    h,= [h for h in data if h.startswith("f7a11c26ea3e")]
    folder=ROOT/"agents/learned/dm2-B-kangaskhan-f7a11c26ea3e"
    source=POOL/"shared-a70ee44f2826"
    if not folder.exists():
        shutil.copytree(source,folder,ignore=shutil.ignore_patterns("__pycache__","*.pyc"))
        original=load(source/"spec.json")
        original.update(id=folder.name,path=folder.relative_to(ROOT).as_posix(),PB2_exact_deck_sha256=h)
        (folder/"deck.csv").write_text("\n".join(map(str,data[h]))+"\n",encoding="ascii")
        save(folder/"spec.json",original)
    spec=load(folder/"spec.json")
    if (deck_hash(deck(folder/"deck.csv"))!=h or ref(folder/"model.pt")["sha256"]!=ref(source/"model.pt")["sha256"]):
        raise ValueError("Kangaskhan replacement lost its exact public deck or frozen reused actor")
    return {**spec,"exact_deck_sha256":h,"files":files(folder),"source_actor_spec":ref(source/"spec.json"),
            "source_public_deck":ref(DM1/"META_INPUT_ROWS.json")}


def schedule(a,b):
    tasks=[]
    seed=random.Random(20261210764)
    for letter, roster in (("A",a),("B",b)):
        for index,spec in enumerate(roster):
            for seat in (0,1):
                for repeat in range(40):
                    for arm in ARMS:
                        n=9000000+2*len(tasks)+seat
                        tasks.append({"id":n,"arm":arm,"panel":letter,"opponent":spec["id"],"seat":seat,
                          "replicate":repeat,"policy_seed":202612100000+(0 if letter=="A" else 100000)+1000*index+200*seat+2*repeat})
    seed.shuffle(tasks)
    if Counter(t["panel"] for t in tasks)!=Counter(A=2560,B=1920):
        raise ValueError("DM2 fixed panel counts have changed")
    return tasks


def freeze_a(phase):
    admission=load(verify(phase["training_admission"]))
    registered=verify(admission["independent_evaluation_preregistration"])
    prereg=load(registered)
    panel=prereg["panel_A"]
    if panel!=[existing(name) for name in A] or tuple(prereg["panel_B_original_request"])!=B:
        raise ValueError("Panel A differs from its prerun roster")
    meta_path=DM1/"TOP100_META_AND_DECKS.json"
    meta=load(meta_path)["rank_bands"]["Top-30"]
    fractions={r["archetype"]:r for r in meta["distribution"]}
    dragon={x["variant"]:x["appearances"] for x in fractions["多龙巴鲁托 ex"]["variants"]}
    tera=fractions["皮皮厄诡椪 TeraBox"]["appearances"]
    counts={"shared-deffb774eab7":fractions["超级长耳兔 ex／超级雪妖女 ex"]["appearances"],
            "shared-27d93fec501f":tera/2,"PB1-heldout-parent-kangaskhan":tera/2,
            "shared-6237e143a5c3":dragon["火焰鸡 ex 混合"],
            "shared-43e36f74babd":dragon["多龙巴鲁托 ex"]/2,"shared-888f4a92d894":dragon["多龙巴鲁托 ex"]/2,
            "shared-5f11d3b72fed":fractions["超级龙头地鼠 ex／金属怪"]["appearances"],
            "shared-6d5d118c8d17":fractions["呆呆王／酋雷姆"]["appearances"]}
    plan={"preregistration":ref(registered),"opponents":{"A":panel},"archetype_weights_A_counts":counts,
                 "DM1_Top30_statistics":ref(meta_path),
                 "Top30_total_appearances":meta["sample"]["appearances"],"A_represented_archetype_appearances":sum(counts.values()),
                 "A_same_deck_TeraBox_mass_split_including_named_Kangaskhan":True,
                 "D0_live_archive":ref(RELEASE/"submission.tar.gz"),"D0_live_parity":ref(RELEASE/"PACKAGE_PARITY.json"),
                 "policy_seeds_same_slot":True,"native_rng_seed_exposed":False,"arms":list(ARMS),
                 "A_B_tasks":[t for t in schedule(panel,[{"id":name} for name in B]) if t["panel"]=="A"],
                 "C_BO3":400,"C_per_physical_seat":200,
                 "C_selection":"Literal sum of A and B equal-weight scores. If absolute gap is below 0.003, choose DM2_D1.",
                 "all_raw_overlap_and_D0_benchmarks_to_be_reported":True,
                 "bootstrap_repetitions":20000,"bootstrap_unit":"independent full BO3 within arm/opponent/seat"}
    if not A_FROZEN.exists():
        save(A_FROZEN,plan)
    if load(A_FROZEN)!=plan:
        raise ValueError("The frozen independent A schedule has changed")
    return plan


def freeze(choice, user_instruction):
    if not user_instruction.strip():
        raise ValueError("A direct clarification is required for the mutually inconsistent panel instructions")
    state=idle()
    phase=state["forward_phases"][KEY]
    frozen=STAGE/"FROZEN_EVALUATION_SCHEDULE.json"
    if (frozen.exists() or any(not run.startswith(("dm2-cpu-A-","dm2-cpu-B_common-"))
                              for run in phase["evaluation_run_ids"])):
        raise ValueError("Resolve the overlap before running any disputed Panel B slots")
    plan=freeze_a(phase)
    rows=load(STAGE/"REQUESTED_PANEL_B_EXACT_OVERLAP.json")["requested_panel_B"]
    train=load(verify(phase["requested_training_league"]))
    train_ids={x["exact_deck_sha256"] for x in train["opponents"]}
    plans_b=[existing(x) for x in B]
    if choice=="replace-holdouts":
        plans_b[-2:]=[kangaskhan_alt(),grass_alt()]
    b_overlap=[x["id"] for x in plans_b if x["exact_deck_sha256"] in train_ids]
    if (choice=="replace-holdouts" and b_overlap) or (choice=="keep-named" and len(b_overlap)!=2):
        raise ValueError("Evaluation scope does not match explicit overlap resolution")
    panel_a=plan["opponents"]["A"]
    tasks=schedule(panel_a,plans_b)
    if [t for t in tasks if t["panel"]=="A"]!=plan["A_B_tasks"]:
        raise ValueError("Panel B clarification changed Panel A")
    common=phase.get("frozen_B_common")
    if common:
        fixed=load(verify(common))
        if (plans_b[:4]!=fixed["opponents"]["B"]
                or [t for t in tasks if t["panel"]=="B" and t["opponent"] in B[:4]]!=fixed["A_B_tasks"]):
            raise ValueError("Panel B clarification changed the four independently frozen opponents")
    record=STAGE/"HOLDOUT_RESOLUTION.json"
    save(record,{"at":utcnow(),"direct_user_clarification":user_instruction,"choice":choice,
                 "original_identified_overlaps":rows,"B_training_exact_overlap":b_overlap,"strict_B_DM2_deck_holdout":not b_overlap,
                 "protected_final_pool_used":False,"no_new_opponent_weights":True,
                 "panel_A_already_executed":bool(phase["evaluation_run_ids"]),
                 "B_common_completion":phase.get("B_common_completion"),
                 "first_outcome_summary_after_complete_panel":True,
                 "original_parent_historical_training_overlap_not_certified":True})
    save(frozen,{**plan,"at":utcnow(),"resolution":ref(record),"frozen_panel_A":ref(A_FROZEN),
                 "opponents":{"A":panel_a,"B":plans_b},"A_B_tasks":tasks})
    phase["holdout_resolution"]=ref(record)
    phase["frozen_evaluation"]=ref(frozen)
    publish(state,"Resolved, exact Panel B frozen before opening its outcomes.")


def freeze_b_common():
    state=idle()
    phase=state["forward_phases"][KEY]
    if phase.get("holdout_resolution"):
        raise ValueError("Use the complete Panel B schedule once the two slots are resolved")
    if not phase["arms"]["D"]["training_finished"] or not (STAGE/"PANEL_A.json").is_file():
        raise ValueError("The frozen endpoint and complete Panel A must be available")
    if phase.get("frozen_B_common"):
        return verify(phase["frozen_B_common"])
    plan=freeze_a(phase)
    train=load(verify(phase["frozen_PPO_opponents"]))
    train_decks={x["exact_deck_sha256"] for x in train["opponents"]}
    common=[existing(x) for x in B[:4]]
    decks={x["exact_deck_sha256"] for x in common}
    if len(decks)!=4 or decks & train_decks:
        raise ValueError("The four undisputed Panel B exact decks must all be strict holdouts")
    schedule_named=schedule(plan["opponents"]["A"],common+[{"id":x} for x in B[-2:]])
    schedule_alt=schedule(plan["opponents"]["A"],common+[{"id":"reserved-replacement-1"},{"id":"reserved-replacement-2"}])
    keep=lambda t:t["panel"]=="B" and t["opponent"] in B[:4]
    tasks=[t for t in schedule_named if keep(t)]
    if len(tasks)!=1280 or tasks!=[t for t in schedule_alt if keep(t)]:
        raise ValueError("Common Panel B slot identities depend on the disputed slots")
    save(B_COMMON,{**plan,"at":utcnow(),"frozen_panel_A":ref(A_FROZEN),
                   "opponents":{"B":common},"A_B_tasks":tasks,
                   "pending_original_slots":list(B[-2:]),"remaining_BO3":640,
                   "training_roster":phase["frozen_PPO_opponents"],
                   "all_four_exact_decks_strict_holdouts":True,
                   "summary_after_full_panel_only":True})
    budget=load(AUTONOMY/"policy.json")["budget"]
    used=state["budget_used"]["executed_research_experiments"]
    if budget["executed_research_experiments_max"]-used-6<4:
        raise ValueError("Insufficient ordinary raw quota to finish DM2")
    amendment=STAGE/"FORWARD_BUDGET_evaluation-common.json"
    old=phase["raw_limits"]["evaluation"]
    save(amendment,{"at":utcnow(),"authority":phase["authority"],"frozen_common":ref(B_COMMON),
                    "phase_evaluation_raw_limit_before":old,"phase_evaluation_raw_limit_after":old+1,
                    "project_budget_unchanged":True,"final_reserves_unchanged":True,
                    "reason":"One separate CPU raw for 1,280 already authorized Panel B games; the remaining B raw will reuse every accepted game."})
    phase["raw_limits"]["evaluation"]=old+1
    phase.setdefault("budget_amendments",[]).append(ref(amendment))
    phase["frozen_B_common"]=ref(B_COMMON)
    publish(state,"Frozen four strictly held-out Panel B opponents with schedule IDs invariant to either resolution; outcomes stay unaggregated.")
    return B_COMMON


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("choice",choices=("overlap-only","freeze-common","replace-holdouts","keep-named"))
    cli.add_argument("--instruction",default="")
    args=cli.parse_args()
    if args.choice=="overlap-only":
        print(overlaps())
    else:
        with exclusive(AUTONOMY/"hs4-controller.lock"):
            if args.choice=="freeze-common":
                print(ref(freeze_b_common()))
            else:
                freeze(args.choice,args.instruction)
