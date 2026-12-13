"""Official CPU BO3 with 4 frozen deck-only variants and a predeclared direct match."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import os
from pathlib import Path
import random
import shutil
import sys
import time

from dm1_common import BARE, BASELINE, MODEL_SHA, POOL, ROOT, STAGE, cards, deck_digest, load, ref, save, verify

CORE = ("shared-888f4a92d894", "shared-7ae2b36fb609", "shared-ddb0c0c25290",
        "PB1-heldout-stock-grass", "shared-27d93fec501f", "PB1-heldout-parent-kangaskhan")
SAFETY = ("PB1-heldout-lucario", "PB2-established-archaludon")
ARMS = ("D0", "D1", "D2", "D3")
OUTPUT = STAGE / "formal_bo3"
PLAN = STAGE / "FORMAL_BO3_PREREGISTRATION.json"
DRAWS = 20_000


def candidate_specs(meta):
    baseline = load(BASELINE / "spec.json")
    if ref(BASELINE / "model.pt")["sha256"] != MODEL_SHA:
        raise ValueError("Baseline weights drifted")
    result = {}
    for arm in ARMS:
        picked = meta["selected"][arm]
        folder = STAGE / "candidates" / arm
        folder.mkdir(parents=True, exist_ok=True)
        deck = folder / "deck.csv"
        if not deck.exists():
            if arm == "D0":
                shutil.copyfile(BASELINE / "deck.csv", deck)
            elif arm == "D1":
                shutil.copyfile(POOL / "shared-888f4a92d894/deck.csv", deck)
            else:
                deck.write_text("\n".join(str(c) for c in picked["cards"]) + "\n", encoding="utf-8")
        if deck_digest(cards(deck)) != picked["deck_sha256"]:
            raise ValueError(f"Deck identity mismatch {arm}")
        if not (folder / "model.pt").exists():
            shutil.copyfile(BASELINE / "model.pt", folder / "model.pt")
        for part in ("data", "ptcg"):
            shutil.copytree(BASELINE / part, folder / part, dirs_exist_ok=True,
                            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        frozen = {**baseline, "id": arm, "path": folder.relative_to(ROOT).as_posix(),
                  "PB1_exact_deck_sha256": picked["deck_sha256"]}
        save(folder / "spec.json", frozen)
        result[arm] = {"spec": frozen, "deck": ref(deck), "weights": ref(folder / "model.pt"),
                       "spec_artifact": ref(folder / "spec.json"), "deck_sha256": picked["deck_sha256"]}
        if result[arm]["weights"]["sha256"] != MODEL_SHA:
            raise ValueError(f"Transferred weights changed in {arm}")
    return result


def preregister():
    if PLAN.exists():
        saved = load(PLAN)
        for item in saved["frozen_inputs"]:
            verify(item)
        return saved
    historical = load(BARE / "PREREGISTRATION.json")
    panel = load(verify(historical["official_panel"]))
    engine = load(verify(historical["official_engine"]))
    specs = candidate_specs(load(STAGE / "TOP100_META_AND_DECKS.json"))
    files = [*engine["files"].values(), historical["official_panel"], ref(STAGE / "TOP100_META_AND_DECKS.json"),
             ref(BASELINE / "spec.json"), ref(BASELINE / "model.pt"), ref(BASELINE / "deck.csv")]
    for name, spec in panel["opponents"].items():
        folder = ROOT / spec["path"]
        if deck_digest(cards(folder / "deck.csv")) != spec["exact_deck_sha256"]:
            raise ValueError(f"Opponent deck changed: {name}")
        files.append(ref(folder / "deck.csv"))
        for fn, h in spec.get("files", {}).items():
            item = {**ref(folder / fn), "sha256": h}
            verify(item)
            files.append(item)
        if "model_sha256" in spec:
            model = {**ref(folder / "model.pt"), "sha256": spec["model_sha256"]}
            verify(model)
            files.append(model)
    runtime = ("ptcg_lab/evaluate.py", "ptcg_lab/tr17_memory_agent.py", "ptcg_lab/tr17_rl_core.py",
               "ptcg_lab/isolated_policy.py", "ptcg_lab/direct_hand_agent.py", "ptcg_lab/agents.py")
    for bound in (*files, *(ref(ROOT / p) for p in runtime)):
        verify(bound)
    frozen = files + [ref(ROOT / p) for p in runtime] + [
        item[k] for item in specs.values() for k in ("deck","weights","spec_artifact")]
    schedule = []
    for i, opponent in enumerate(CORE+SAFETY):
        for seat in (0,1):
            for repeat in range(30 if opponent in CORE else 10):
                for arm in ARMS:
                    schedule.append({"id": 8000000 + 2*len(schedule)+seat, "arm": arm,
                                     "opponent": opponent, "seat": seat, "replicate": repeat,
                                     "policy_seed": 2026120900 + 1000*i + 100*seat + 2*repeat})
    rng = random.Random(202612090451)
    rng.shuffle(schedule)
    arm_rank = "Core BO3 score with draws half, equal mean of 6 opponents and 2 physical seats. Ties in fixed D1,D2,D3 order."
    obj = {"official_cabt_version": 2, "BO": 3, "weights_unchanged": MODEL_SHA, "new_training": 0,
           "candidate_adapter": "unchanged ZoneMemoryAgent CPU greedy",
           "opponent_adapter": "same frozen DirectHandOpponent with public-only subprocess",
           "frozen_inputs": frozen, "cores": CORE, "advantages": SAFETY,
           "specs": specs, "panel": panel["opponents"], "panel_schedule": schedule,
           "panel_BO3": 1600, "head_to_head_BO3": 200, "select_head_to_head": arm_rank,
           "same_policy_seed_by_slot": True, "native_rng_seed_exposed": False,
           "CI": "20,000 independent full-BO3 resamples within arm/opponent/seat; percentile 95%; same strata weights as point estimates",
           "raw_replay_retention": "compressed full official episodes plus per-BO3 completion receipt"}
    save(PLAN, obj)
    return obj


def init_worker(path, plan, lead):
    import torch
    from ptcg_lab.evaluate import load_official
    torch.set_num_threads(1)
    global WORKER
    WORKER = (Path(path), plan, lead, load_official(path, suffix=f"-{os.getpid()}"), [])


def official_one(task):
    from ptcg_lab.direct_hand_agent import DirectHandOpponent
    from ptcg_lab.evaluate import play_series
    from ptcg_lab.tr17_memory_agent import ZoneMemoryAgent
    path, plan, lead, make, cache = WORKER
    n, seat = task["id"], task["seat"]
    result_file = path / "results" / f"{n:05d}.json"
    replay = path / f"episode-{n:05d}.json.gz"
    evidence_file = path / "accepted" / f"{n}.json"
    if evidence_file.exists():
        evidence = load(evidence_file)
        verify(evidence["replay"])
        verify(evidence["result"])
        if task != evidence["task"]:
            raise ValueError("Recovered BO3 has different scheduled identity")
        return evidence
    if time.time() >= float(os.environ["DM1_DEADLINE"])-120:
        raise TimeoutError("Less than 120 seconds remain in the owned CPU ticket")
    arm = plan["specs"][task["arm"]]
    other = plan["specs"]["D0"]["spec"] if lead else plan["panel"][task["opponent"]]
    started = path / "started" / f"{n}.json"
    if not started.exists():
        save(started, {"task": task, "worker_pid": os.getpid(), "started_unix": time.time()})
    if not result_file.exists():
        actor = ZoneMemoryAgent(arm["spec"], seat, task["policy_seed"] + seat)
        if deck_digest(actor.deck) != arm["deck_sha256"]:
            raise ValueError("Changed live candidate deck")
        if cache:
            actor.model, actor.features = cache
        config = {"candidate": arm["spec"], "reference": other, "cell_id": task["opponent"],
                  "policy_seed": task["policy_seed"]-2*n, "PF1_stream_replay": True,
                  "save_all_replays": True}
        row = play_series(make, config, n, path, candidate_factory=lambda *_: actor,
                          reference_factory=DirectHandOpponent)
        if not cache and actor.model is not None:
            cache[:] = [actor.model, actor.features]
    else:
        row = load(result_file)
    second_identity = row["identities"][1-seat]
    expected_model = other.get("model_sha256")
    valid = (row["statuses"] == ["DONE","DONE"] and row["result"] in {"win","draw","loss"}
             and row["candidate_seat"] == seat and row["cell_id"] == task["opponent"]
             and row["identities"][seat]["model_sha256"] == MODEL_SHA
             and row["identities"][seat]["id"] == task["arm"] and second_identity["id"] == other["id"]
             and (not expected_model or second_identity["model_sha256"] == expected_model)
             and not row["policy_invalid_count"] and not row["internal_random_fallback_count"] and not row["error"]
             and len(row["games"]) in (2,3))
    if not valid or not replay.exists():
        raise ValueError(f"Unaccepted official BO3 receipt {n}: {row['statuses']}, {row['error']}, {row['names']}")
    evidence = {"task": task, "result": ref(result_file), "replay": ref(replay),
                "outcome": row["result"], "game_winners": [g["winner"] for g in row["games"]],
                "seconds": row["seconds"], "invalid_actions": row["policy_invalid_count"],
                "fallbacks": row["internal_random_fallback_count"]}
    save(evidence_file, evidence)
    return evidence


def run_schedule(tasks, plan, direct, workers):
    path = OUTPUT / ("head_to_head" if direct else "panel")
    path.mkdir(parents=True, exist_ok=True)
    start = time.monotonic()
    rows = []
    with ProcessPoolExecutor(max_workers=workers, initializer=init_worker, initargs=(str(path), plan, direct)) as pool:
        for row in pool.map(official_one, tasks, chunksize=1):
            rows.append(row)
            if len(rows) % 16 == 0 or len(rows) == len(tasks):
                progress = {"BO3": len(rows), "scheduled": len(tasks), "seconds": time.monotonic()-start}
                save(path / "PROGRESS.json", progress)
                print(progress, flush=True)
    if len({row["task"]["id"] for row in rows}) != len(tasks):
        raise ValueError("A scheduled series completed twice")
    save(path / "RESULT_INDEX.json", rows)
    return rows


def bootstrap(counts, rng):
    import numpy as np
    counts = np.array(counts, dtype=int)
    n = int(counts.sum())
    values = rng.multinomial(n, counts/n, size=DRAWS)
    return (values[:,0]+values[:,1]/2)/n


def stats(rows):
    n = len(rows)
    counts = Counter(r["outcome"] for r in rows)
    w,d,l = (counts[k] for k in ("win", "draw", "loss"))
    return {"BO3": n, "wins": w, "draws": d, "losses": l, "win_rate": w/n, "score": (w+d/2)/n}


def ci(values):
    import numpy as np
    return np.percentile(values, (2.5, 97.5)).tolist()


def summarize_panel(rows):
    import numpy as np
    rng = np.random.default_rng(20261209097)
    cells = defaultdict(list)
    all_draws = {}
    result = {}
    for row in rows:
        task = row["task"]
        cells[task["arm"],task["opponent"],task["seat"]].append(row)
    for arm in ARMS:
        matchups, c_draws, e_draws = {}, [], []
        for opponent in CORE+SAFETY:
            samples = []
            for seat in (0,1):
                x = stats(cells[arm,opponent,seat])
                if x["BO3"] != (30 if opponent in CORE else 10):
                    raise ValueError("Panel cell size drift")
                samples.append(bootstrap([x[k] for k in ("wins","draws","losses")], rng))
                matchups.setdefault(opponent, {})[f"seat_{seat}"] = x
            matchups[opponent]["combined"] = stats(cells[arm,opponent,0]+cells[arm,opponent,1])
            matchups[opponent]["combined"]["score_CI95"] = ci(np.mean(samples, axis=0))
            e_draws.extend(samples)
            if opponent in CORE:
                c_draws.extend(samples)
        draw_core = np.mean(c_draws, axis=0)
        all_draws[arm] = draw_core
        core = sum(matchups[o]["combined"]["score"] for o in CORE)/len(CORE)
        full = sum(matchups[o]["combined"]["score"] for o in CORE+SAFETY)/8
        result[arm] = {"core_equal_weight_score": core, "core_score_CI95": ci(draw_core),
                       "core_delta_vs_D0": core-result["D0"]["core_equal_weight_score"] if arm != "D0" else 0,
                       "core_delta_CI95": ci(draw_core-all_draws["D0"]) if arm != "D0" else [0,0],
                       "eight_equal_weight_score": full, "eight_score_CI95": ci(np.mean(e_draws, axis=0)),
                       "per_opponent": matchups}
    return result


def main():
    import numpy as np
    plan = preregister()
    workers = int(sys.argv[1]) if len(sys.argv) > 1 else 8
    panel_index = OUTPUT / "panel/RESULT_INDEX.json"
    rows = load(panel_index) if panel_index.exists() else run_schedule(plan["panel_schedule"], plan, False, workers)
    if len(rows) != 1600:
        raise ValueError("The direct match requires the full panel")
    panel = summarize_panel(rows)
    best = max(ARMS[1:],key=lambda a: panel[a]["core_equal_weight_score"])
    save(STAGE / "PANEL_BO3_RESULTS.json", {"panel": panel, "winner_ranking": best, "index": ref(panel_index)})
    schedule = [{"id": 8100000 + 2*repeat+seat, "opponent": "D0", "arm": best, "seat": seat,
                 "replicate": repeat, "policy_seed": 202612097000+2*repeat}
                for repeat in range(100) for seat in (0,1)]
    save(STAGE / "DIRECT_MATCH_SCHEDULE.json", {"panel": ref(STAGE / "PANEL_BO3_RESULTS.json"), "schedule": schedule})
    direct = run_schedule(schedule, plan, True, workers)
    by_seat = {f"seat_{s}": stats([r for r in direct if r["task"]["seat"]==s]) for s in (0,1)}
    rng = np.random.default_rng(20261209098)
    draws = [bootstrap([x[k] for k in ("wins", "draws", "losses")], rng) for x in by_seat.values()]
    strict_draws = [rng.binomial(x["BO3"],x["win_rate"], DRAWS)/x["BO3"] for x in by_seat.values()]
    save(STAGE / "FORMAL_BO3_RESULTS.json", {"complete_BO3": 1800, "panel": panel,
         "winner": best, "direct": {**stats(direct), "seat_results": by_seat, "score_CI95": ci(np.mean(draws,axis=0)),
                                    "strict_win_CI95": ci(np.mean(strict_draws,axis=0))},
         "invalid_actions": sum(r["invalid_actions"] for r in rows+direct), "crashes": 0,
         "fallbacks": sum(r["fallbacks"] for r in rows+direct),
         "panel_evidence": ref(panel_index), "direct_evidence": ref(OUTPUT / "head_to_head/RESULT_INDEX.json")})


if __name__ == "__main__":
    main()
