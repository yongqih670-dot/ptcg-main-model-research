"""Census verified naked-D native replays for late two-prize bench exposure."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import gzip
import hashlib
import json
import os
import time

from dm1_common import BARE, ROOT, STAGE, load, ref, save, verify
from ptcg_lab.agents import validate_action

TARGETS = {1071: "Meowth ex", 140: "Fezandipiti ex"}
METADATA = ROOT / "ptcg_lab/public_cg/metadata.json"
PREREG = STAGE / "ENDGAME_PREREGISTRATION.json"


def draw_plan():
    support = {c["cardId"] for c in load(METADATA)["cards"] if c["cardType"] == 3}
    final = load(BARE / "FINAL_RESULT.json")
    historical = load(BARE / "PREREGISTRATION.json")
    i = final["per_attempt_index"]
    with gzip.open(verify(i), "rt", encoding="utf-8") as stream:
        rows = [r for r in map(json.loads, stream) if r["status"] == "accepted" and r["task"]["arm"] == "D"]
    cells = Counter((r["task"]["opponent"],r["task"]["seat"]) for r in rows)
    if len(rows) != 5600 or len(cells) != 16 or set(cells.values()) != {350} or (
            len({r["episode_id"] for r in rows}) != 5600):
        raise ValueError("Full naked-D accepted replay roster differs")
    plan = {"historical_replays": i, "historical_plan": ref(BARE / "PREREGISTRATION.json"),
            "historical_result": ref(BARE / "FINAL_RESULT.json"), "metadata": ref(METADATA),
            "engine": historical["paired_mechanics_engine"], "panel": historical["official_panel"],
            "same_world_prior": historical["public_donor_decks"],
            "denominator": 5600, "independent_sources": 64, "worlds_per_source": 16,
            "trigger": "Acting D Main decision; opponent has 1–2 prizes; official PLAY index points at own hand card 1071 or 140, confirmed by native Play log and immediate exact serial on bench.",
            "factual_KO": "Before the card next leaves play, same serial from active/bench to discard in a native damage/KO sequence, accompanied by opponent prize collection before the next Main prompt. Prize count is capped by prizes left.",
            "selection": "First chronological exposure per independent BO3 only. Fixed SHA-256 random ordering within opponent/physical-seat cells, up to 4 per cell; redistribute shortages round-robin before outcomes. Require a native token, compatible public-world inventory and an unmasked legal alternative that can leave at least one world without immediate loss on the first action. End turn is admissible. No terminal rollout is used to screen.",
            "intervention": "At root only, mask every Main hand play of 1071 or 140; select highest frozen full-menu D score among remaining legal options with lowest-index tie-break. Subsequent both seats use the frozen original policies.",
            "uncertainty": "20,000 draws, paired difference within each of 16 worlds, then original BO3 cluster resample within opponent and physical seat. Subgroups by exposure card, not post-settlement effects.",
            "supporter_ids": sorted(support)}
    if PREREG.exists():
        if load(PREREG) != plan:
            raise ValueError("Endgame preregistration changed")
    else:
        save(PREREG, plan)
    return rows, support


def unpack(case):
    ref_ = case["source"]
    path = (ROOT / ref_["path"]).resolve()
    if not path.is_relative_to(ROOT):
        raise ValueError("Archived replay escaped workspace")
    archive = path.read_bytes()
    if hashlib.sha256(archive).hexdigest() != ref_["sha256"]:
        raise ValueError(f"Archived replay hash differs: {path}")
    episode = json.loads(gzip.decompress(archive))
    if (episode["id"] != case["episode_id"] or episode["statuses"] != ["DONE","DONE"]
            or episode["configuration"]["bo"] != 3 or episode["configuration"]["version"] != 2):
        raise ValueError("Archived episode identity is not an accepted official BO3")
    return episode


def action_at(steps, i, seat):
    action = steps[i+1][seat]["action"]
    return action["action"] if isinstance(action, dict) else action


def masked_options(view):
    sel = view["select"]
    hand = view["current"]["players"][view["current"]["yourIndex"]]["hand"]
    return {i: hand[option["index"]] for i, option in enumerate(sel["option"])
            if option["type"] == 7 and hand[option["index"]]["id"] in TARGETS}


def is_play_here(frame, seat, card):
    return (any(l["type"] == "Play" and l.get("playerIndex") == seat and l.get("serial") == card["serial"]
                and l.get("cardId") == card["id"] for l in frame.get("logs", [])) and
            any(c and (c["id"],c["serial"]) == (card["id"],card["serial"])
                for c in frame["current"]["players"][seat]["bench"]))


def board_card(frame, seat, serial):
    player = frame["current"]["players"][seat]
    return next((c for c in player["active"]+player["bench"] if c and c["serial"]==serial), None)


def outcome(frames, f, end, seat, card, support):
    enemy = 1-seat
    serial = card["serial"]
    collected = 0
    removed = False
    possible_ko = None
    supporter_search = []
    play_resolution = True
    for j in range(f+1,end+1):
        view = frames[j]
        before = frames[j-1]["current"]
        cur = view["current"]
        logs = view.get("logs", [])
        menu = view.get("select") or {}
        if play_resolution and card["id"]==1071:
            supporter_search.extend(l["cardId"] for l in logs if l["type"]=="MoveCard" and
                                    l.get("playerIndex")==seat and l.get("fromArea")==1 and
                                    l.get("toArea")==2 and l.get("cardId") in support)
        if menu.get("context")=="Main":
            play_resolution = False
        if not removed and j > f+1 and board_card(view, seat, serial) is None:
            old = board_card(frames[j-1],seat,serial)
            if not old:
                raise ValueError("Earlier native frame lost the exact bench-card serial")
            discard = any(l["type"]=="MoveCard" and l.get("playerIndex")==seat and l.get("serial")==serial
                          and l.get("fromArea") in (4,5) and l.get("toArea")==3 for l in logs)
            loss_hp = sum(l["value"] for l in logs if l["type"]=="HpChange" and l.get("playerIndex")==seat
                          and l.get("serial")==serial and l.get("value",0)<0)
            if discard and (old["hp"]<=0 or old["hp"]+loss_hp<=0):
                possible_ko = (j, len(before["players"][enemy]["prize"]))
            removed = True
        if possible_ko:
            removal, before_prizes = possible_ko
            drop = before_prizes-len(cur["players"][enemy]["prize"])
            if drop > 0:
                collected = min(drop,2)
                break
            if j>removal and menu.get("context")=="Main":
                break
        if removed and not possible_ko:
            break
    return {"confirmed_KO_with_opponent_prize": collected > 0,
            "knockout_visual_frame": possible_ko[0] if possible_ko else None,
            "opponent_prize_drop_up_to_two": collected, "left_play": removed,
            "supporter_gained_during_play_resolution": supporter_search,
            "terminal_winner": frames[end]["current"]["result"]}


def factual_case(args):
    case, support = args
    episode = unpack(case)
    seat = case["task"]["seat"]
    steps = episode["steps"]
    frames = steps[0][0]["visualize"]
    terminals = [i for i,x in enumerate(frames) if x["current"]["result"] >= 0]
    if len(terminals) not in (2,3):
        raise ValueError("Chronological native small-game terminal count is invalid")
    f, round_index, hits = 0, 0, []
    for i, step in enumerate(steps[:-1]):
        for who, node in enumerate(step):
            if node["status"] != "ACTIVE":
                continue
            view = node["observation"]
            selection = view.get("select")
            if selection is None:
                continue
            while round_index<len(terminals) and f==terminals[round_index]:
                round_index += 1
                f += 1
            cur, fact = view["current"], frames[f]["current"]
            action = action_at(steps,i,who)
            if (cur["round"]!=round_index+1 or cur["yourIndex"]!=who
                    or tuple(cur[k] for k in ("yourIndex","turn","turnActionCount","firstPlayer")) !=
                    tuple(fact[k] for k in ("yourIndex","turn","turnActionCount","firstPlayer"))
                    or frames[f+1]["selected"]!=action):
                raise ValueError(f"Native decision chronology mismatch: {case['episode_id']}/{i}")
            if (who==seat and selection["context"]==0 and cur["turn"]>0
                    and 0<len(cur["players"][1-seat]["prize"])<=2):
                validate_action(view,action)
                masked = masked_options(view)
                if len(action)==1 and action[0] in masked:
                    card = masked[action[0]]
                    if not is_play_here(frames[f+1], seat, card):
                        raise ValueError("Auxiliary ex was played but exact native bench evidence disagrees")
                    alternative_count = len(selection["option"])-len(masked)
                    hits.append({"step": i, "frame": f, "round": cur["round"], "turn": cur["turn"],
                                 "card_id": card["id"], "serial": card["serial"], "fact_action": action,
                                 "opponent_prizes_before": len(cur["players"][1-seat]["prize"]),
                                 "other_legal_count": alternative_count, "has_native_token": bool(view.get("search_begin_input")),
                                 **outcome(frames,f,terminals[round_index],seat,card,support)})
            f += 1
    if f+1 != len(frames) or f!=terminals[-1] or round_index!=len(terminals)-1:
        raise ValueError("No exact final frame after the verified native chronology")
    return {"case": case, "hits": hits, "complete_small_games": len(terminals)}


def tally(rows, card=None):
    instances = [(event, row["case"]["task"]["seat"]) for row in rows for event in row["hits"]
                 if card is None or event["card_id"]==card]
    matched = [r for r in rows if any(card is None or h["card_id"]==card for h in r["hits"])]
    hit_games = {(r["case"]["episode_id"],h["round"]): (h["terminal_winner"],r["case"]["task"]["seat"])
                 for r in matched for h in r["hits"] if card is None or h["card_id"]==card}
    ko_count = sum(e["confirmed_KO_with_opponent_prize"] for e,_ in instances)
    n = len(instances)
    games = len(hit_games)
    wins = sum(x==s for x,s in hit_games.values())
    draws = sum(x==2 for x,_ in hit_games.values())
    return {"source_BO3": len(rows), "triggered_BO3": len(matched),
            "trigger_rate_BO3": len(matched)/len(rows), "exposures": n,
            "KO_with_opponent_prize": ko_count, "KO_fraction_per_exposure": ko_count/n if n else None,
            "damaged_discard_without_observed_prize": sum(e["knockout_visual_frame"] is not None and
                                                          not e["confirmed_KO_with_opponent_prize"] for e,_ in instances),
            "affected_small_games": games, "small_game_wins": wins, "small_game_draws": draws,
            "small_game_losses": games-wins-draws, "small_game_win_rate": wins/games if games else None,
            "play_resolution_supporter_gain": sum(bool(e["supporter_gained_during_play_resolution"]) for e,_ in instances)}


def main():
    roster, supporter = draw_plan()
    workers = min(8, os.cpu_count() or 1)
    start = time.monotonic()
    rows = []
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for pos,row in enumerate(pool.map(factual_case,((r,supporter) for r in roster),chunksize=4),1):
            rows.append(row)
            if pos%200==0:
                progress = {"complete": pos, "planned": len(roster), "seconds": time.monotonic()-start}
                save(STAGE / "ENDGAME_CENSUS_PROGRESS.json", progress)
                print(progress,flush=True)
    eligible = defaultdict(list)
    strata = defaultdict(list)
    for r in rows:
        t = r["case"]["task"]
        k = (t["opponent"],t["seat"])
        strata[k].append(r)
        if r["hits"] and r["hits"][0]["has_native_token"] and r["hits"][0]["other_legal_count"]:
            eligible[k].append({"case": r["case"],"root":r["hits"][0]})
    save(STAGE / "ENDGAME_CENSUS_SOURCES.json", rows)
    save(STAGE / "ENDGAME_FACTS.json", {
        "source_receipt": ref(STAGE / "ENDGAME_CENSUS_SOURCES.json"),
        "preregistration": ref(PREREG), "total": tally(rows), "by_card": {name: tally(rows,c) for c,name in TARGETS.items()},
        "all_complete_small_games": sum(r["complete_small_games"] for r in rows),
        "by_opponent_seat": [{"opponent": o, "seat": s, **tally(data), "by_card": {
            name: tally(data,c) for c,name in TARGETS.items()}, "first_trigger_structurally_eligible": len(eligible[o,s])}
            for (o,s),data in sorted(strata.items())],
    })
    save(STAGE / "ENDGAME_ELIGIBLE_FIRST_ROOTS.json", [{"opponent": o, "seat": s, "sources": data}
            for (o,s),data in sorted(eligible.items())])


if __name__ == "__main__":
    main()
