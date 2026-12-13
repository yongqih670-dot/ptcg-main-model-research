"""DM2 local stage identity and exact-byte receipts."""
import hashlib
import json
import sys
from pathlib import Path

STAGE = Path(__file__).resolve().parent
ROOT = STAGE.parents[3]
sys.path.insert(0, str(ROOT))
AUTONOMY = ROOT/"research/autonomy"
DM1 = AUTONOMY/"activations/DM1-top100-deck-and-endgame-20261209"
OWNER = "00000000-0000-0000-0000-e96e6ce5ceb4"
KEY = "DM2"
PARENT_RUN = "20261113T061637Z_pb2-D-PPO-science-002_6e102c"
PARENT = ROOT/"runs"/PARENT_RUN
BASE = ROOT/"agents/learned/pb2-D-PPO-endpoint"
ORIGIN = ROOT/"agents/learned/pb2-main-bc-inherited-public-v1"
RELEASE = ROOT/"releases/validation/pb2-d-energy-20261208"
MODEL = "3b83bc378406a7bcb62be19e04c28e8a5a48905a7a20d8e1109ac637f41bb0e3"
DECK = "888f4a92d8942b18a7d601f4cd587caf312f3a9771eda925da575fc97ad17489"
GIB = 2**30

from ptcg_lab.fo_v2.durable import atomic_json as save, exclusive
from ptcg_lab.io import atomic_json, utcnow


def load(path):
    return json.loads(Path(path).read_bytes())


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def ref(path):
    return {"path":Path(path).resolve().relative_to(ROOT).as_posix(),"sha256":digest(path)}


def safe(rel):
    logical = Path(rel)
    path = ROOT/logical
    if logical.is_absolute() or ".." in logical.parts or not path.is_relative_to(ROOT) or path.resolve()!=path:
        raise ValueError(f"Unexpected absolute, linked, or out-of-workspace path: {rel}")
    return path


def verify(item):
    path = safe(item["path"])
    if digest(path)!=item["sha256"]:
        raise ValueError(f"Frozen bytes changed: {item['path']}")
    return path


def deck(path):
    values = list(map(int,Path(path).read_text(encoding="utf-8-sig").split()))
    if len(values)!=60:
        raise ValueError(f"Exact 60-card deck required: {path}")
    return values


def deck_hash(cards):
    return hashlib.sha256(json.dumps(sorted(cards),separators=(",",":")).encode()).hexdigest()


def publish(state, message):
    sp = AUTONOMY/"state.json"
    lp = AUTONOMY/"latest-continuation.json"
    latest = load(lp)
    stage = state["forward_phases"][KEY]
    state.update(current_phase=f"DM2_{stage['status'].upper()}",updated_at=utcnow(),next_action=message)
    latest.update(at=state["updated_at"],current_phase=state["current_phase"],next_action=message,
                  active_run_id=state["active_run_id"],budget_snapshot=state["budget_used"],DM2=stage)
    atomic_json(sp,state)
    atomic_json(lp,latest)


def idle():
    state = load(AUTONOMY/"state.json")
    if (state.get("controller_thread_id")!=OWNER or state.get("active_run_id") or state.get("active_job")
            or (AUTONOMY/"job.lock").exists()):
        raise RuntimeError("DM2 requires the claimed, idle sole project controller")
    return state
