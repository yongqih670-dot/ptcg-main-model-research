"""Load the frozen OP1 fixed-opponent slice of a DM training protocol.

No imports from a research run, network access, on-load training or model selection.
"""
import hashlib
import json
from pathlib import Path

BASE = Path("agents/learned/op1-league-v1")
DECK5 = "5f11d3b72fedb18d2903bc59c5c0aea1ef4c42543bd55ce4304d3702165afc1f"
FIELDS = ("fixed_opponents", "self_weights", "symmetric_selfplay", "pfsp_league", "heldout_exact_sha256")


def require(value, message):
    if not value:
        raise ValueError(message)


def sha(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def verify_member(root, spec):
    directory = (root / spec["path"]).resolve(strict=True)
    require(directory.is_relative_to((root / BASE / "members").resolve(strict=True)), "Unexpected member path")
    require(spec["kind"] == "zone_memory_rl" and spec["feature_schema"] == "zone-gru-v2-public1431-v1", "Actor format")
    files = spec["files"]
    require(set(files) >= {"deck.csv", "model.pt", "data/embed_pca.npz"}, "Missing files")
    require(files["model.pt"] == spec["model_sha256"], "Wrong weights")
    for name, expected in files.items():
        path = (directory / name).resolve(strict=True)
        require(path.is_relative_to(directory) and sha(path) == expected, f"File mismatch in {spec['id']} / {name}")
    deck = sorted(map(int, (directory / "deck.csv").read_text(encoding="utf-8-sig").split()))
    digest = hashlib.sha256(json.dumps(deck, separators=(",", ":")).encode()).hexdigest()
    require(len(deck) == 60 and spec["exact_deck_sha256"] == digest, "Deck mismatch")


def load_league(root=None, *, control=False, alternate=False):
    """Return the five ready-to-merge fields. The comparison arm requires control=True."""
    root = Path(root or Path(__file__).resolve().parents[1]).resolve()
    folder = root / BASE
    require(not (control and alternate), "Choose exactly one arm")
    key = "CONTROL_LEAGUE.json" if control else "ALTERNATE_LEAGUE.json" if alternate else "TRAIN_LEAGUE.json"
    index = json.loads((folder / "manifest.json").read_bytes())
    require(index["format"] == "OP1-v1" and index["ordinary"] == "TRAIN_LEAGUE.json", "League identity")
    require(sha(folder / key) == index["sha256"][key], "Protocol mismatch")
    result = json.loads((folder / key).read_bytes())
    require(set(result) == set(FIELDS), "Unexpected training overrides")
    require(result["symmetric_selfplay"] is True and result["self_weights"] == {"latest_self": .15, "history_self": .10}, "Seat weights")
    cfg = result["pfsp_league"]
    require(cfg["enabled"] is True and cfg["floor_mass"] == 1 and cfg["history_window"] == 16, "Fixed opponent frequencies")
    fixed = result["fixed_opponents"]
    require(len(fixed) == len({x["id"] for x in fixed}) == 14, "Expected 14 fixed identities")
    require(len({x["model_sha256"] for x in fixed}) == (13 if control else 14), "Unexpected sharing")
    require(len({x["exact_deck_sha256"] for x in fixed}) == 14, "Deck coverage")
    ids = {x["id"]: x for x in fixed}
    require(ids["Ground5"]["exact_deck_sha256"] == DECK5 and ids["Metal"]["exact_deck_sha256"].startswith("ab6946"), "Ground bindings")
    require((ids["Ground5"]["model_sha256"] == ids["Metal"]["model_sha256"]) == control, "Comparison arm mismatch")
    require(not set(index["excluded_weights"]).intersection(x["model_sha256"] for x in fixed), "Excluded weight")
    require(ids["Ground5"]["model_sha256"] == index["slot"][key], "Wrong slot policy")
    for spec in fixed:
        require(abs(spec["weight"] - .75 / 14) < 1e-12, "Unequal fixed weights")
        require(spec["exact_deck_sha256"] not in result["heldout_exact_sha256"], "Held out deck")
        verify_member(root, spec)
    return result
