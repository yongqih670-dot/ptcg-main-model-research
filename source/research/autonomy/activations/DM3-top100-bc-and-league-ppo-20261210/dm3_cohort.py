"""Freeze exact opponent decks and select winner-only public BC groups."""
from collections import Counter, defaultdict
import random
import sys

from dm3_common import (AUTONOMY, CORPUS, D1, DM1, DM2, HOLDOUT, KEY, LEAGUE, PANEL_A,
                        ROOT, STAGE, deck, deck_hash, exclusive, idle, load, publish, ref, save, utcnow, verify)

SPLIT_SEED=2026121003
METADATA=ROOT/"ptcg_lab/public_cg/metadata.json"
RANKED=CORPUS/"RANKED_TRAINING_CANDIDATES.json"
META=DM1/"META_INPUT_ROWS.json"
SUPPORT=DM1/"TOP100_META_AND_DECKS.json"
GRASS=ROOT/"agents/candidates/h007-prime-catcher"

QUOTAS={
    "超级龙头地鼠 ex／金属怪":(450,49,("5f11d3b72fed","e6107fa610f3")),
    "超级长耳兔 ex／超级雪妖女 ex":(280,30,("deffb774eab7",)),
    "多龙巴鲁托 ex":(320,35,("6237e143a5c3","43e36f74babd","70bf1e64611f","10c2ec9f00b6","888f4a92d894")),
    "皮皮厄诡椪 TeraBox":(180,20,("27d93fec501f",)),
    "呆呆王／酋雷姆":(120,13,("6d5d118c8d17",)),
    "岩殿居蟹／超级袋兽 ex":(None,12,("a70ee44f2826",)),
    "胡地":(60,7,("cabd798b2c01",)),
    "小响的火暴兽":(60,7,("08d7924e08c0",)),
    "诅咒娃娃／破破舵轮":(60,7,("4e73e4f8066f",)),
    "纯草厄诡椪／蜜集大蛇 ex":(9,1,("d72a3e26a900",)),
}


def resolve(catalog,prefix):
    values=[h for h in catalog if h.startswith(prefix)]
    if len(values)!=1:
        raise ValueError(f"Expected exactly one persisted 60-card list for {prefix}")
    h=values[0]
    cards=catalog[h]
    if len(cards)!=60 or deck_hash(cards)!=h:
        raise ValueError(f"Invalid exact deck bytes for {prefix}")
    return h,cards


def selection(eligible, quota, preferred, per_deck_minimum):
    ordered=sorted(eligible,key=lambda r:(-r["min_score"],-r["avg_score"],r["episode_id"]))
    if quota is None:
        return ordered
    picked={}
    for prefix in preferred:
        for match in [r for r in ordered if r["winner_deck"].startswith(prefix)][:per_deck_minimum]:
            picked[match["episode_id"]]=match
    if len(picked)>quota:
        raise ValueError("Required preferred lists exceed their stratum allocation")
    for match in ordered:
        if len(picked)>=quota:
            break
        picked.setdefault(match["episode_id"],match)
    return list(picked.values())


def freeze():
    state=idle()
    phase=state["forward_phases"][KEY]
    if phase.get("cohort"):
        return verify(phase["cohort"])
    archive_manifest=load(RANKED)
    meta=load(META)
    if verify(meta["manifest"])!=RANKED:
        raise ValueError("The DM1 deck audit does not bind the ranked official source")
    candidates=archive_manifest["sources"]
    source_by_id={r["episode_id"]:r for r in candidates}
    if len(candidates)!=10093 or len(source_by_id)!=10093:
        raise ValueError("DM3 requires all 10,093 uniquely indexed complete BO3s")
    ids=sorted(source_by_id)
    random.Random(SPLIT_SEED).shuffle(ids)
    partitions={"train":ids[:8075],"validation":ids[8075:9084],"unopened_test":ids[9084:]}
    split_file=STAGE/"FROZEN_BO3_SPLIT.json"
    save(split_file,{"at":utcnow(),"source":ref(RANKED),"seed":SPLIT_SEED,
                     "split_method":"sort official episode IDs, deterministically shuffle, cut exact whole-BO3 cohorts",
                     "split":partitions,"test_replay_reads":0})
    catalog=dict(meta["decks"])
    dm2=load(DM2/"FROZEN_EVALUATION_SCHEDULE.json")
    for spec in dm2["opponents"]["B"]:
        folder=ROOT/spec["path"]
        cards=deck(folder/"deck.csv")
        h=deck_hash(cards)
        if h!=spec["exact_deck_sha256"] or catalog.setdefault(h,cards)!=cards:
            raise ValueError(f"Frozen DM2 holdout differs: {spec['id']}")
    metadata=load(METADATA)
    cards_by_id={card["cardId"]:card for card in metadata["cards"]}
    moves={a["attackId"] for a in metadata["attacks"]}
    support=load(SUPPORT)["all_exact_deck_support"]
    if (len(cards_by_id),len(moves))!=(1431,1755):
        raise ValueError("DM3 must reuse the frozen public card and skill IDs")
    syspath=str(DM1)
    if syspath not in sys.path:
        sys.path.insert(0,syspath)
    from dm1_meta import label
    deck_entries={}
    for prefix in (*HOLDOUT,*(p for p,_ in LEAGUE)):
        h,cards=resolve(catalog,prefix)
        if any(c not in cards_by_id for c in cards) or (h in support and not support[h]["full"]):
            raise ValueError(f"Unsupported exact list {prefix}")
        group,variant=label(cards,cards_by_id)
        deck_entries[prefix]={"exact_deck_sha256":h,"cards":cards,"archetype":group,"variant":variant,
                              "source":"DM1 exact list" if h in meta["decks"] else "DM2 frozen native holdout"}
    holdout={deck_entries[p]["exact_deck_sha256"] for p in HOLDOUT}
    training_decks={deck_entries[p]["exact_deck_sha256"] for p,_ in LEAGUE}
    if holdout & training_decks or len(holdout)!=6 or len(training_decks)!=11 or sum(w for _,w in LEAGUE)!=100:
        raise ValueError("DM3 PPO league/holdout contract differs")
    if deck_entries["888f4a92d894"]["exact_deck_sha256"]!=D1:
        raise ValueError("PPO own deck and DM2 mirror differ")
    view_by_id={r["episode_id"]:r for r in meta["rows"]}
    expected=set(source_by_id)
    if set(view_by_id)!=expected:
        raise ValueError("Ranked source and DM1 metadata BO3 identifiers differ")
    eligible=defaultdict(list)
    filtered=Counter()
    potential_own=set()
    for partition in ("train","validation"):
        for episode in partitions[partition]:
            source=source_by_id[episode]
            view=view_by_id[episode]
            if source["raw_sha256"]!=view["raw_sha256"] or not source["normal_complete_BO3"] or not source["all_source_actor_actions_checked_legal"]:
                raise ValueError("Ranked official source index and archived deck audit disagree")
            if list(view["rewards"]).count(1)!=1:
                filtered[f"{partition}_no_unique_winner"]+=1
                continue
            seat=view["rewards"].index(1)
            h=view["decks"][seat]
            if h in holdout:
                filtered[f"{partition}_heldout_winner_deck"]+=1
                continue
            if not support[h]["full"]:
                filtered[f"{partition}_outside_public_support"]+=1
                continue
            group,_=label(catalog[h],cards_by_id)
            if group not in QUOTAS:
                continue
            potential_own.add(h)
            eligible[partition,group].append({"episode_id":episode,"partition":partition,"archetype":group,
                "winner_seat":seat,"winner_deck":h,"raw_sha256":source["raw_sha256"],
                "min_score":source["min_score"],"avg_score":source["avg_score"]})
    selected=[]
    strata={}
    for archetype,(train,valid,preferred) in QUOTAS.items():
        strata[archetype]={}
        for partition,quota,floor in (("train",train,15),("validation",valid,1)):
            pool=eligible[partition,archetype]
            chosen=selection(pool,quota,preferred,floor)
            strata[archetype][partition]={"target":quota,"eligible":len(pool),"selected":len(chosen),
                "per_exact_list":dict(Counter(r["winner_deck"] for r in chosen))}
            selected.extend(chosen)
    counts=Counter(r["partition"] for r in selected)
    selected_own={r["winner_deck"] for r in selected}
    if (not 1500<=counts["train"]<=1800 or not 150<=counts["validation"]<=200
            or len({r["episode_id"] for r in selected})!=len(selected)
            or any(r["episode_id"] in partitions["unopened_test"] for r in selected)
            or selected_own & holdout):
        raise ValueError(f"Fixed supervised cohort failed its whole-BO3 split, heldout or count contract: {counts}")
    roster_file=STAGE/"FROZEN_EXACT_DECK_ROSTER.json"
    save(roster_file,{"at":utcnow(),"source":ref(META),"metadata":ref(METADATA),
         "deck_support":ref(SUPPORT),"decks_by_prefix":deck_entries,"holdout_prefixes":HOLDOUT,
         "PPO_league_weights_percent":dict(LEAGUE),"panel_A_prefixes":PANEL_A,
         "A_B_BO3_per_arm_opponent_seat":40,"C_BO3_per_seat":200,"bootstrap_repetitions":20000,
         "panel_B_exact_deck_overlap_PPO":sorted(holdout & training_decks)})
    cohort_file=STAGE/"FROZEN_BC_COHORT.json"
    save(cohort_file,{"at":utcnow(),"split":ref(split_file),"ranked_source":ref(RANKED),
        "exact_deck_roster":ref(roster_file),"selection_policy":"Winner reward=1 only, fixed archetype caps,",
        "preferred_exact_deck_minimum_then_highest_min_and_mean_public_scores":True,
        "deficit_handling":"Retain all eligible when a stratum is below quota; Crustle/Kangaskhan uses all eligible train wins.",
        "counts":dict(counts),"strata":strata,"filters":dict(filtered),"groups":selected,
        "unopened_test_replay_reads":0,"winner_deck_filter_only":True,"PPO_effective_unique_credit":0})
    pass_proof=STAGE/"DOUBLE_HOLDOUT_BEFORE_TRAINING.json"
    save(pass_proof,{"at":utcnow(),"roster":ref(roster_file),"cohort":ref(cohort_file),
         "heldout_exact_deck_sha256":sorted(holdout),"PPO_opponent_distinct_decks":len(training_decks),
         "PPO_exact_overlap":[],"BC_train_validation_own_exact_overlap":[],
         "train_and_validation_BO3":dict(counts),"test_replay_reads":0})
    phase.update(cohort=ref(cohort_file),roster=ref(roster_file),split=ref(split_file),holdout=ref(pass_proof))
    publish(state,"Exact DM3 panel and winner-only train/validation sources frozen. Unopened test holds only episode identifiers.")
    return cohort_file


if __name__=="__main__":
    with exclusive(AUTONOMY/"hs4-controller.lock"):
        print(ref(freeze()))
