"""Single-root mask with paired official-native continuations and BO3 cluster inference."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import hashlib
from math import isfinite
import os
import time

from dm1_common import STAGE, load, ref, save, verify
from dm1_endgame import PREREG, TARGETS, masked_options, unpack

ROSTER = STAGE / "ENDGAME_FROZEN_64_ROSTER.json"
DETAIL = STAGE / "paired_worlds"
SEED = "DM1-20261209-64-independent-source-sampling"
BOUND = 2048


def check_time():
    if time.time() >= float(os.environ["DM1_DEADLINE"])-60:
        raise TimeoutError("Near the owned local paired-study deadline")


def initialize(historical):
    import torch
    from scripts.pb2_d_rule_overlay import resources
    torch.set_num_threads(1)
    global RUNTIME
    RUNTIME = (historical, resources(historical), load(verify(historical["official_panel"])), [])


def position(item):
    from ptcg_lab.hs2_examples import IndexedHandBelief
    from ptcg_lab.tr17_memory_agent import ZoneMemoryAgent
    from scripts.panel_response_worker import source_context

    plan, (_, prior, donors), _, cache = RUNTIME
    case, selected = item["case"], item["root"]
    task = case["task"]
    s, step = task["seat"], selected["step"]
    episode = unpack(case)
    aligned, _, steps, _, history = source_context(episode, case["source"]["sha256"])
    actor = ZoneMemoryAgent(plan["D"], s, task["policy_seed"]+s)
    if cache:
        actor.model, actor.features = cache
    belief = IndexedHandBelief(donors)
    opponent_prefix = []
    for i, who, view, fact in history:
        if i > step:
            break
        if who != s:
            if i < step:
                opponent_prefix.append((view,fact))
            continue
        action, scores = actor.choose_with_decision(view)
        if action != fact:
            raise ValueError(f"Frozen D does not reproduce own observed prefix at step {i}")
        if not view.get("select"):
            continue
        if not cache:
            cache[:] = [actor.model, actor.features]
        belief.update(view)
        if i < step:
            continue
        selected_actor, selected_label = next((a,l) for a,l in aligned if a["step"]==i and a["seat"]==s)
        if (selected_label["visual_index"]!=selected["frame"] or selected_actor["round"]!=selected["round"]
                or fact!=selected["fact_action"]):
            raise ValueError("Census and exact current-state alignment differ")
        blocked = masked_options(view)
        if len(fact)!=1 or blocked[fact[0]]["id"]!=selected["card_id"]:
            raise ValueError("Matched decision did not play the registered supporting ex")
        if scores is None or len(scores["steps"])!=1:
            raise ValueError("Expect an unforced, single-pick policy computation")
        logits = scores["steps"][0]["old_full_logp"]
        allowed = [x for x in range(len(view["select"]["option"])) if x not in blocked and isfinite(float(logits[x]))]
        if not allowed:
            return {"excluded": "no_finite_unmasked_legal_action"}
        alt = max(allowed, key=lambda x: float(logits[x]))
        law = prior.proposal(belief, view, actor.deck)
        token = steps[i][s]["observation"].get("search_begin_input")
        if not token or law is None:
            return {"excluded": "no_public_compatible_inventory_or_native_token"}
        key = f"{SEED}:{case['trajectory']}:{i}"
        worlds,seeds = law.bank(key, "public-world-terminal-v1", 16)
        return {"actor": actor, "view": view, "root_token": token.encode("ascii"),
                "opponent_prefix": opponent_prefix, "original": fact, "masked": [alt],
                "allowed": allowed, "blocked": sorted(blocked), "worlds": worlds, "seeds": seeds,
                "world_digest": hashlib.sha256(repr(worlds).encode()).hexdigest(),
                "original_option": view["select"]["option"][fact[0]],
                "masked_option": view["select"]["option"][alt],
                "original_logp": float(logits[fact[0]]), "masked_logp": float(logits[alt])}
    raise ValueError("Registered first trigger absent from the official replay")


def preflight(item):
    """Apply a public-root feasibility check before any terminal outcomes are opened."""
    from ptcg_lab.hs4_replay_audit import decision_view
    from scripts.panel_response_worker import native_root
    check_time()
    current = position(item)
    if "excluded" in current:
        return current
    _, (engine,_,_), _, _ = RUNTIME
    view, token = current["view"], current["root_token"]
    seat = item["case"]["task"]["seat"]
    try:
        seed, world = current["seeds"][0], current["worlds"][0]
        root = native_root(engine, view, token, world, seed)
        engine.reset_branch_rng(seed)
        after = decision_view(engine.step(root,current["masked"])["observation"], view)["current"]
        if after["result"] == 1-seat:
            # Other legal options may prevent immediate loss. Do not reject a
            # source just because frozen D ranks a losing alternative highest.
            safe = False
            for option in current["allowed"]:
                if option==current["masked"][0]:
                    continue
                engine.reset_branch_rng(seed)
                other = engine.step(root,[option])["observation"]["current"]
                if other["result"]!=1-seat:
                    safe = True
                    break
            if not safe:
                return {"excluded": "all_unmasked_actions_immediately_lose_in_first_compatible_world"}
    except ValueError as exc:
        return {"excluded": "public_native_root_incompatible", "detail": str(exc)}
    finally:
        engine.end()
    return {k: current[k] for k in ("original","masked","allowed","blocked","world_digest","seeds",
                                   "original_option","masked_option","original_logp","masked_logp")}


def roster_rank(item):
    case, root = item["case"],item["root"]
    return hashlib.sha256(f"{SEED}:{case['source']['sha256']}:{root['step']}".encode()).hexdigest()


def build_roster(historical):
    if ROSTER.exists():
        result = load(ROSTER)
        if len(result["selected"]) != 64:
            raise ValueError("Frozen paired roster is incomplete")
        return result["selected"]
    grids = load(STAGE / "ENDGAME_ELIGIBLE_FIRST_ROOTS.json")
    available = {i: iter(sorted(x["sources"],key=roster_rank)) for i,x in enumerate(grids)}
    selected, unavailable = [], []
    per_cell = Counter()
    with ProcessPoolExecutor(max_workers=8, initializer=initialize, initargs=(historical,)) as pool:
        while len(selected) < 64:
            remaining = 64-len(selected)
            offers = {}
            for i in sorted(available, key=lambda x:(per_cell[x],x)):
                offer = next(available[i], None)
                if offer is not None:
                    offers[i] = offer
                if len(offers)==remaining:
                    break
            if not offers:
                raise ValueError("Fewer than 64 independent mechanically eligible native sources")
            for i, proof in zip(offers, pool.map(preflight,offers.values()), strict=True):
                item = offers[i]
                if "excluded" in proof:
                    unavailable.append({"source": item["case"]["source"], **proof})
                else:
                    selected.append({**item,"preflight": proof})
                    per_cell[i] += 1
    if len({item["case"]["episode_id"] for item in selected}) != 64:
        raise ValueError("A BO3 source was selected more than once")
    save(ROSTER, {"preregistration": ref(PREREG), "eligible_index": ref(STAGE/"ENDGAME_ELIGIBLE_FIRST_ROOTS.json"),
                  "selected": selected, "preflight_excluded": unavailable,
                  "per_cell": [{"opponent": x["opponent"],"seat": x["seat"],"count": per_cell[i]}
                               for i,x in enumerate(grids)]})
    return selected


def terminal_branch(engine, root, current, actor, opponent, first, seed, seat):
    from ptcg_lab.agents import validate_action
    from ptcg_lab.hs4_replay_audit import decision_view
    engine.reset_branch_rng(seed)
    state, action = root, first
    for step in range(BOUND+1):
        if step%24==0:
            check_time()
        view = decision_view(state["observation"],current["view"])
        cur = view["current"]
        if cur["result"]>=0:
            if cur["result"] not in (0,1,2):
                raise ValueError("Unexpected official native terminal result")
            return {"score": 0.5 if cur["result"]==2 else int(cur["result"]==seat),
                    "winner": cur["result"], "steps": step, "last_turn": cur["turn"],
                    "prizes_remaining": [len(p["prize"]) for p in cur["players"]]}
        if not view.get("select") or step==BOUND:
            return {"score": None, "steps": step, "reason": "missing_legal_menu_or_2048_step_bound"}
        if step:
            who = cur["yourIndex"]
            if cur["players"][1-who]["hand"] is not None:
                raise ValueError("Nonacting hand was exposed to a continuation policy")
            action = (actor if who==seat else opponent).choose(view)
        validate_action(view,action)
        state = engine.step(state,action)
    raise AssertionError("Finite native branch bound failed")


def play_pairs(item):
    from scripts.decision_opportunity_probe import clone
    from scripts.hs2_judge_trial import ReplayOpponent
    from scripts.panel_response_worker import native_root
    _, (engine,_,_), panel, _ = RUNTIME
    case = item["case"]
    task = case["task"]
    dst = DETAIL / f"{task['id']}.json"
    if dst.exists():
        row = load(dst)
        if row["case"]!=case or row["root"]!=item["root"] or len(row["pairs"])!=16:
            raise ValueError("Recovered paired evidence has changed source identity")
        return row
    current = position(item)
    for k in ("seeds","world_digest","original","masked"):
        if current[k]!=item["preflight"][k]:
            raise ValueError(f"Selected root changed after freeze: {k}")
    opponent = ReplayOpponent(task,panel,current["opponent_prefix"])
    pairs = []
    try:
        for world,seed in zip(current["worlds"],current["seeds"],strict=True):
            check_time()
            results = {}
            try:
                root = native_root(engine,current["view"],current["root_token"],world,seed)
                for arm in ("original","masked"):
                    opponent.reset()
                    try:
                        results[arm] = terminal_branch(engine,root,current,clone(current["actor"]),opponent,
                                                       current[arm],seed,task["seat"])
                    except ValueError as exc:
                        results[arm] = {"score": None, "reason": str(exc)}
            except ValueError as exc:
                for arm in ("original","masked"):
                    results.setdefault(arm,{"score": None,"reason": str(exc)})
            finally:
                engine.end()
            pairs.append({"seed": seed,"synthetic_world_sha256": hashlib.sha256(repr(world).encode()).hexdigest(),
                          "arms": results})
    finally:
        opponent.close()
    result = {**item,"pairs": pairs}
    save(dst,result)
    return result


def paired_summary(rows, seed):
    import numpy as np
    if not rows:
        return {"sources":0,"planned_pairs":0,"paired_complete":0}
    strata = defaultdict(list)
    paired = original = masked = 0
    changes = Counter()
    errors = Counter()
    arm_counts = Counter()
    root_means = []
    for row in rows:
        task = row["case"]["task"]
        cell = (task["opponent"],task["seat"])
        differences = []
        for p in row["pairs"]:
            x,y = [p["arms"][arm]["score"] for arm in ("original","masked")]
            original += x is not None
            masked += y is not None
            for arm,test in p["arms"].items():
                arm_counts[arm,test["score"]] += 1
                if test["score"] is None:
                    errors[arm,test.get("reason")] += 1
            if x is not None and y is not None:
                paired += 1
                differences.append(y-x)
                changes["improved" if y>x else "worsened" if y<x else "same"] += 1
        if differences:
            strata[cell].append(float(np.mean(differences)))
            root_means.append(float(np.mean(differences)))
    rng = np.random.default_rng(seed)
    draws = np.zeros(20_000)
    for x in strata.values():
        draws += rng.choice(x,(len(draws),len(x)),replace=True).sum(axis=1)
    planned = 16*len(rows)
    return {"sources":len(rows), "sources_with_complete_pair":len(root_means), "planned_pairs":planned,
            "paired_complete":paired, "completion_rate": {"original":original/planned,"masked":masked/planned,
                                                         "both":paired/planned},
            "branch_outcomes": {arm: {"wins":arm_counts[arm,1],"draws":arm_counts[arm,0.5],
                                     "losses":arm_counts[arm,0],"incomplete":arm_counts[arm,None]}
                                for arm in ("original","masked")},
            "paired_world_change_counts":dict(changes),
            "root_cluster_average_delta":float(np.mean(root_means)) if root_means else None,
            "source_BO3_cluster_CI95":np.percentile(draws/len(root_means),(2.5,97.5)).tolist() if root_means else None,
            "missing_pair_extreme_bounds": [
                (sum(float(p["arms"]["masked"]["score"])-float(p["arms"]["original"]["score"])
                     for row in rows for p in row["pairs"] if all(x["score"] is not None for x in p["arms"].values()))
                 + sign*(planned-paired))/planned for sign in (-1,1)],
            "incomplete_reasons":[{"arm":k[0],"reason":k[1],"count":n} for k,n in errors.items()]}


def main():
    plan = load(PREREG)
    historical = load(verify(plan["historical_plan"]))
    for k in ("panel","engine","same_world_prior","metadata"):
        verify(plan[k])
    for item in historical["runtime"]:
        verify(item)
    selected = build_roster(historical)
    rows = []
    with ProcessPoolExecutor(max_workers=8, initializer=initialize, initargs=(historical,)) as pool:
        for r in pool.map(play_pairs,selected):
            rows.append(r)
            if len(rows)%4==0:
                progress = {"complete_source_records":len(rows),"fixed_sources":64}
                save(STAGE/"ENDGAME_PAIRS_PROGRESS.json",progress)
                print(progress,flush=True)
    paths = [ref(DETAIL/f"{r['case']['task']['id']}.json") for r in rows]
    save(STAGE/"ENDGAME_PAIRED_RESULTS.json", {
        "roster":ref(ROSTER),"records":paths,"same_synthetic_world_and_native_rng":True,
        "root_only":True,"overall":paired_summary(rows,20261209100),
        "by_card":{name:paired_summary([r for r in rows if r["root"]["card_id"]==card],20261209101+card)
                   for card,name in TARGETS.items()},
        "meowth_factually_obtained_a_supporter_descriptive_only":paired_summary(
            [r for r in rows if r["root"]["card_id"]==1071 and r["root"]["supporter_gained_during_play_resolution"]],20261209105),
    })


if __name__ == "__main__":
    main()
