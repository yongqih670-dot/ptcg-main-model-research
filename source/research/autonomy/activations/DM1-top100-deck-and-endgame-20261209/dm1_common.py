"""Shared paths and verification for the bounded local DM1 phase."""
import hashlib
import json
import sys
from pathlib import Path

STAGE = Path(__file__).resolve().parent
ROOT = STAGE.parents[3]
sys.path.insert(0, str(ROOT))
AUTONOMY = ROOT / "research/autonomy"
SOURCE = AUTONOMY / "proposals/high-score-replays-plus10000-20261116"
BASELINE = ROOT / "agents/learned/pb2-D-PPO-endpoint"
POOL = ROOT / "agents/learned/pb2-opponent-pool-v1"
BARE = AUTONOMY / "activations/PB2-D-two-public-rules-5600-20261207"
STAGE_ID = STAGE.name
OWNER = "00000000-0000-0000-0000-e96e6ce5ceb4"
MODEL_SHA = "3b83bc378406a7bcb62be19e04c28e8a5a48905a7a20d8e1109ac637f41bb0e3"
DECK_SHA = "da197928734af4c257ea8526ea7d31267ed8cb5f88cf240dab9835975bb4e685"
GIB = 2**30


def load(path):
    return json.loads(Path(path).read_bytes())


def digest(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def ref(path):
    return {"path": Path(path).resolve().relative_to(ROOT).as_posix(), "sha256": digest(path)}


def verify(item):
    path = (ROOT / item["path"]).resolve()
    if not path.is_relative_to(ROOT) or digest(path) != item["sha256"]:
        raise ValueError(f"Hash or scope mismatch: {item['path']}")
    return path


def save(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".partial")
    temporary.write_text(json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    temporary.replace(path)


def cards(path):
    return list(map(int, Path(path).read_text(encoding="utf-8-sig").split()))


def deck_digest(deck):
    return hashlib.sha256(json.dumps(sorted(deck), separators=(",", ":")).encode()).hexdigest()
