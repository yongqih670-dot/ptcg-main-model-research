"""Read frozen public ladder originals without expanding the corpus to disk."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
import csv
from math import sqrt
import hashlib
import json
import re
import sys
import zipfile

from dm1_common import BARE, BASELINE, DECK_SHA, POOL, ROOT, SOURCE, STAGE, cards, deck_digest, load, ref, save, verify

METADATA = ROOT / "ptcg_lab/public_cg/metadata.json"
CSV = ROOT / "data/competition/EN_Card_Data_R2_full.csv"
PANEL = ROOT / "research/autonomy/activations/DH1-direct-hand-20261129/FORMAL_EVALUATION_BINDING.json"
STEP_ARRAY = re.compile(rb',\s*"steps"\s*:\s*\[')


def official_header(raw):
    boundary = STEP_ARRAY.search(raw)
    if not boundary:
        raise ValueError("Official serialized steps boundary is absent")
    return json.loads(raw[:boundary.start()] + b"}"), boundary.end()


def prompt_decks(raw, offset):
    message = raw[offset:].decode("utf-8", errors="ignore")
    decoder = json.JSONDecoder()
    _, after_initial = decoder.raw_decode(message, len(message)-len(message.lstrip()))
    second = re.match(r'\s*,\s*', message[after_initial:])
    step, _ = decoder.raw_decode(message, after_initial + second.end())
    result = [node["action"] for node in step]
    if not all(len(deck) == 60 and all(type(card) is int for card in deck) for deck in result):
        raise ValueError("Initial official deck action is malformed")
    return result


def archive_rows(job):
    path, sources = job
    if len({row["archive_sha256"] for row in sources}) != 1:
        raise ValueError("An archive has inconsistent provenance")
    archive = {"path": path, "sha256": sources[0]["archive_sha256"]}
    archive_path = verify(archive)
    rows, decks = [], {}
    with zipfile.ZipFile(archive_path) as bundle:
        for source in sources:
            ep = source["episode_id"]
            member = source["archive_member"]
            known = source["own_deck_hashes"]
            with bundle.open(member) as stream:
                if stream._orig_file_size != source["raw_bytes"]:
                    raise ValueError(f"Indexed member size differs: {ep}")
                prefix = stream.read(65536)
                header, offset = official_header(prefix)
                if any(h not in decks for h in known.values()):
                    try:
                        raw_decks = prompt_decks(prefix, offset)
                    except (json.JSONDecodeError, AttributeError):
                        complete = prefix + stream.read()
                        raw_decks = [node["action"] for node in json.loads(complete)["steps"][1]]
                    for seat, deck in enumerate(raw_decks):
                        h = hashlib.sha256(json.dumps(sorted(deck)).encode()).hexdigest()
                        if h != known[str(seat)]:
                            raise ValueError(f"Deck digest differs from the legal-trajectory index: {ep}/{seat}")
                        decks[h] = sorted(deck)
            if str(header["info"]["EpisodeId"]) != ep or header["statuses"] != ["DONE", "DONE"]:
                raise ValueError(f"ZIP member and accepted official identity disagree: {ep}")
            rewards = header["rewards"]
            if rewards not in ([1, -1], [-1, 1], [0, 0]):
                raise ValueError(f"Unrecognized official reward: {ep}/{rewards}")
            names = header["info"]["TeamNames"]
            if names != source["public_teacher_names"] or len(names) != 2:
                raise ValueError(f"Official physical-seat team names differ: {ep}")
            eligible = (source["normal_complete_BO3"] and source["all_source_actor_actions_checked_legal"]
                        and not source["duplicate_of_episode_id"])
            if not eligible:
                raise ValueError(f"An indexed source failed the frozen legal-trajectory criteria: {ep}")
            rows.append({"episode_id": ep, "teams": names, "decks": [known["0"], known["1"]],
                         "rewards": rewards, "raw_sha256": source["raw_sha256"]})
    return {"archive": archive, "rows": rows, "decks": decks}


def read_corpus():
    manifest = SOURCE / "RANKED_TRAINING_CANDIDATES.json"
    delivery = load(SOURCE / "DELIVERY_REPORT.json")
    verify(delivery["training_candidates"])
    value = load(manifest)
    verify(value["ranking_snapshot"])
    sources = value["sources"]
    if len(sources) != 10093 or len({row["episode_id"] for row in sources}) != 10093:
        raise ValueError("The frozen manifest must bind exactly 10,093 unique legal BO3")
    grouped = defaultdict(list)
    for source in sources:
        grouped[source["path"]].append(source)
    with ProcessPoolExecutor(max_workers=min(6, len(grouped))) as workers:
        completed = list(workers.map(archive_rows, sorted(grouped.items())))
    merged = {}
    rows = []
    for archive in completed:
        rows.extend(archive["rows"])
        for h, deck in archive["decks"].items():
            if merged.setdefault(h, deck) != deck:
                raise ValueError("Conflicting card list for exact deck hash")
    canonical = {h: deck_digest(deck) for h, deck in merged.items()}
    for row in rows:
        row["decks"] = [canonical[h] for h in row["decks"]]
    merged = {canonical[h]: deck for h, deck in merged.items()}
    save(STAGE / "META_INPUT_ROWS.json", {
        "manifest": ref(manifest), "ranking": value["ranking_snapshot"], "rows": rows,
        "decks": merged, "index_to_project_deck_sha256": canonical,
        "verified_zip_archives": [a["archive"] for a in completed],
    })
    metadata = {card["cardId"]: card for card in load(METADATA)["cards"]}
    counts = Counter(h for r in rows for h in r["decks"])
    profiles = {h: {"appearances": counts[h], "pokemon": [
        [c, metadata[c]["name"], n] for c, n in Counter(deck).items()
        if c in metadata and metadata[c]["cardType"] == 0],
        "missing_metadata_cards": sorted(set(deck)-metadata.keys())} for h, deck in merged.items()}
    save(STAGE / "META_DECK_PROFILES.json", profiles)


def tally(seats):
    wins = sum(s["reward"] == 1 for s in seats)
    draws = sum(s["reward"] == 0 for s in seats)
    losses = len(seats)-wins-draws
    return {"appearances": len(seats), "unique_BO3": len({s["episode_id"] for s in seats}),
            "unique_teams": len({s["team_id"] for s in seats}), "wins": wins, "draws": draws,
            "losses": losses, "win_rate": wins/len(seats) if seats else None,
            "score_draw_half": (wins+0.5*draws)/len(seats) if seats else None}


def wilson(wins, n):
    z = 1.959963984540054
    p = wins/n
    return (p + z*z/(2*n) - z*sqrt((p*(1-p)+z*z/(4*n))/n))/(1+z*z/n)


ARCHETYPE_RULES = [
    (("Dragapult ex",), "多龙巴鲁托 ex"),
    (("Mega Excadrill ex",), "超级龙头地鼠 ex／金属怪"),
    (("Mega Lopunny ex", "Mega Froslass ex"), "超级长耳兔 ex／超级雪妖女 ex"),
    (("Mega Lopunny ex",), "超级长耳兔 ex"),
    (("Banette", "Dhelmise"), "诅咒娃娃／破破舵轮"),
    (("Alakazam",), "胡地"),
    (("Ethan's Typhlosion",), "小响的火暴兽"),
    (("Slowking", "Kyurem"), "呆呆王／酋雷姆"),
    (("Crustle", "Mega Kangaskhan ex"), "岩殿居蟹／超级袋兽 ex"),
    (("Hydrapple ex", "Teal Mask Ogerpon ex"), "纯草厄诡椪／蜜集大蛇 ex"),
    (("Lillie’s Clefairy ex", "Teal Mask Ogerpon ex"), "皮皮厄诡椪 TeraBox"),
    (("Mega Lucario ex",), "超级路卡利欧 ex"),
    (("Thwackey", "Dipplin"), "裹蜜虫／啪咚猴"),
    (("Archaludon ex",), "铝钢桥龙 ex"),
    (("Mega Kangaskhan ex",), "超级袋兽 ex"),
]


def label(deck, metadata):
    names = {metadata[c]["name"] for c in deck if c in metadata}
    for key, name in ARCHETYPE_RULES:
        if set(key) <= names:
            variant = "火焰鸡 ex 混合" if key == ("Dragapult ex",) and "Blaziken ex" in names else name
            return name, variant
    raise ValueError(f"No explicit attacker archetype rule: {sorted(names)}")


def run_analysis():
    source = load(STAGE / "META_INPUT_ROWS.json")
    ranking = load(verify(source["ranking"]))
    teams = {r["teamName"]: r for r in ranking["submissions"]}
    if len(teams) != 100:
        raise ValueError("Exact public snapshot display-name join is ambiguous")
    meta = load(METADATA)
    metadata = {c["cardId"]: c for c in meta["cards"]}
    attack_ids = {a["attackId"] for a in meta["attacks"]}
    with CSV.open(encoding="utf-8-sig", newline="") as f:
        english = {int(row["Card ID"]): row["Card Name"] for row in csv.DictReader(f)
                   if row["Card ID"].strip().isdigit()}
    plan = load(BARE / "PREREGISTRATION.json")
    panel = load(verify(plan["official_panel"]))["opponents"]
    panel_facts = {}
    for name, spec in panel.items():
        deck = cards(ROOT / spec["path"] / "deck.csv")
        h = deck_digest(deck)
        if h != spec["exact_deck_sha256"]:
            raise ValueError(f"Frozen formal opponent deck changed: {name}")
        archetype, variant = label(deck, metadata)
        panel_facts[name] = {"deck_sha256": h, "archetype": archetype, "variant": variant}
    groupings = {h: label(deck, metadata) for h, deck in source["decks"].items()}
    a_dict, v_dict = map(set, zip(*((x["archetype"],x["variant"]) for x in panel_facts.values())))
    support = {}
    for h, deck in source["decks"].items():
        cards_absent = sorted(set(deck)-metadata.keys())
        defined = [metadata[c] for c in set(deck)&metadata.keys()]
        attacks_absent = sorted({a for card in defined for a in card["attacks"]} - attack_ids)
        overflow = sorted(card["cardId"] for card in defined if len(card["attacks"]) > 4 or len(card["skills"]) > 2)
        support[h] = {"full": not (cards_absent or attacks_absent or overflow),
                      "missing_cards": cards_absent, "missing_attacks": attacks_absent,
                      "per_card_vocabulary_overflow": overflow}
    sides = []
    for row in source["rows"]:
        for i, team in enumerate(row["teams"]):
            r = teams.get(team)
            h, other = row["decks"][i], row["decks"][1-i]
            a, v = groupings[h]
            sides.append({"episode_id": row["episode_id"], "seat": i, "team_name": team,
                          "team_id": r["teamId"] if r else None, "rank": r["snapshot_rank"] if r else None,
                          "rating": float(r["score"]) if r else None, "deck_sha256": h,
                          "archetype": a, "variant": v, "other_archetype": groupings[other][0],
                          "other_rank": teams[row["teams"][1-i]]["snapshot_rank"] if row["teams"][1-i] in teams else None,
                          "reward": row["rewards"][i]})
    tables = {}
    for n in (10, 30, 100):
        rows = [s for s in sides if s["rank"] is not None and s["rank"] <= n]
        archetypes = defaultdict(list)
        matrix = defaultdict(lambda: defaultdict(list))
        within = defaultdict(lambda: defaultdict(list))
        for s in rows:
            archetypes[s["archetype"]].append(s)
            matrix[s["archetype"]][s["other_archetype"]].append(s)
            if s["other_rank"] is not None and s["other_rank"] <= n:
                within[s["archetype"]][s["other_archetype"]].append(s)
        def matrix_tallies(values):
            return {a: {b: tally(items) for b, items in cells.items()} for a, cells in values.items()}
        distributions = []
        for a, items in sorted(archetypes.items(), key=lambda entry: (-len(entry[1]), entry[0])):
            variants = defaultdict(list)
            for s in items:
                variants[s["variant"]].append(s)
            distributions.append({"archetype": a, **tally(items), "appearance_share": len(items)/len(rows),
                                  "panel_covers_archetype": a in a_dict,
                                  "all_exact_decks_supported": all(support[s["deck_sha256"]]["full"] for s in items),
                                  "variants": [{"variant": v, **tally(data), "panel_covers_variant": v in v_dict}
                                               for v, data in sorted(variants.items())]})
        tables[f"Top-{n}"] = {"sample": tally(rows), "distribution": distributions,
                              "matrix_all_observed_opponents": matrix_tallies(matrix),
                              "matrix_both_within_rank_cut": matrix_tallies(within)}
    top30_dragapult = {s["deck_sha256"] for s in sides if s["archetype"] == "多龙巴鲁托 ex"
                       and s["rank"] is not None and s["rank"] <= 30}
    decks = []
    for h in sorted(top30_dragapult):
        rows = [s for s in sides if s["deck_sha256"] == h]
        top = [s for s in rows if s["rank"] is not None and s["rank"]<=30]
        pub = [s for s in rows if s["rank"] is not None and s["rank"]<=100]
        unique = {s["team_id"]: s for s in top}
        winning = [s for s in rows if s["reward"] == 1]
        decks.append({"deck_sha256": h, "cards": source["decks"][h], "variant": groupings[h][1],
                      "Top-30": tally(top), "Top-100": tally(pub),
                      "Top-100_wilson_lower_95": wilson(sum(s["reward"] == 1 for s in pub), len(pub)),
                      "best_snapshot_rank": min(s["rank"] for s in unique.values()),
                      "mean_snapshot_rating_distinct_Top30_teams": sum(s["rating"] for s in unique.values())/len(unique),
                      "Top30_teams": [{"name": s["team_name"], "rank": s["rank"], "rating": s["rating"]}
                                      for s in sorted(unique.values(), key=lambda s:s["rank"])],
                      "vocabulary": support[h],
                      "legal_winner_trajectory_BO3": len({s["episode_id"] for s in winning}),
                      "legal_winner_trajectory_Roster": [{"episode_id": s["episode_id"], "seat": s["seat"]} for s in winning]})
    decks.sort(key=lambda d: (-d["Top-100_wilson_lower_95"], -d["Top-30"]["unique_BO3"],
                             d["best_snapshot_rank"], d["deck_sha256"]))
    d0 = cards(BASELINE / "deck.csv")
    d1 = cards(POOL / "shared-888f4a92d894/deck.csv")
    fallback = cards(POOL / "shared-6237e143a5c3/deck.csv")
    if deck_digest(d0) != DECK_SHA or not deck_digest(d1).startswith("888f4a92d894"):
        raise ValueError("Baseline or D1 deck identity differs")
    exclusions = {deck_digest(d0), deck_digest(d1)}
    qualifying = [d for d in decks if d["Top-30"]["unique_BO3"] >= 30 and d["vocabulary"]["full"]
                  and d["deck_sha256"] not in exclusions]
    if not qualifying:
        raise ValueError("No distinct >=30-BO3 compatible D2")
    d2 = qualifying[0]
    d3 = next((d for d in qualifying[1:] if d["variant"] != d2["variant"]), None)
    if not d3:
        d3 = next((d for d in qualifying[1:] if d["deck_sha256"] == deck_digest(fallback)), None)
    d3_cards = d3["cards"] if d3 else fallback
    shortlist = {"D0": d0, "D1": d1, "D2": d2["cards"], "D3": d3_cards}
    if len({deck_digest(d) for d in shortlist.values()}) != 4:
        raise ValueError("D3 fallback duplicates an already frozen arm")
    differences = {}
    for h, deck in [(d["deck_sha256"], d["cards"]) for d in decks if d["deck_sha256"] != DECK_SHA][:3] + [
        (deck_digest(d1), d1), (deck_digest(fallback), fallback), (deck_digest(d3_cards), d3_cards)
    ]:
        base, other = Counter(d0), Counter(deck)
        differences[h] = [{"card_id": c, "card_name": english.get(c, metadata[c]["name"]),
                           "baseline_count": base[c], "candidate_count": other[c], "delta": other[c]-base[c]}
                          for c in sorted(base.keys() | other.keys()) if other[c]!=base[c]]
    save(STAGE / "TOP100_META_AND_DECKS.json", {
        "corpus_BO3": len(source["rows"]), "corpus_receipt": ref(STAGE / "META_INPUT_ROWS.json"),
        "inputs": [ref(METADATA), ref(CSV), plan["official_panel"]], "public_snapshot_at": ranking["at"],
        "team_join": "Exact public display name in official physical-seat TeamNames and frozen leaderboard; ID from leaderboard",
        "denominator": "One appearance per ranked physical seat; mirrors retain both appearances, unique_BO3 deduplicates IDs",
        "reward": "Official final BO3 strict wins; draws separately and descriptive half-score",
        "sampling_limit": "Fixed high-score November replay corpus, not an equal-player or complete ladder census",
        "archetype_rules_attack_core_priority": ARCHETYPE_RULES, "panel": panel_facts, "rank_bands": tables,
        "all_exact_deck_support": support, "vocab": {"cards": len(metadata), "attacks": len(attack_ids),
            "distinct_named_ability_texts": len({(skill["name"],skill["text"]) for c in metadata.values() for skill in c["skills"]})},
        "rank_rule": "95% Wilson lower bound of Top-100 strict BO3 win proportion, then unique Top-30 BO3 count, best rank, hash. D2 requires >=30 unique Top-30 BO3 and complete vocabulary. D3 prioritizes a different attack subfamily among the remaining qualified decks.",
        "winner_legality_basis": "Official ZIP SHA-256 and BO3 header checked; earlier hash-bound full decision-legal manifest reused for each source.",
        "Top30_dragapult_ranked": decks, "baseline_diffs": differences,
        "selected": {a: {"cards": d, "deck_sha256": deck_digest(d), "variant": label(d, metadata)[1]}
                     for a, d in shortlist.items()},
    })


if __name__ == "__main__":
    if len(sys.argv) == 2 and sys.argv[1] == "analysis":
        run_analysis()
    else:
        read_corpus()
