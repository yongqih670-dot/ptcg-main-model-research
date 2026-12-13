"""Stage identities and local ownership for forward DM3 only."""
from pathlib import Path
import sys

STAGE = Path(__file__).resolve().parent
ROOT = STAGE.parents[3]
AUTONOMY = ROOT / "research/autonomy"
sys.path[:0] = [str(ROOT), str(AUTONOMY / "activations/DM2-D1-top10-ppo-20261210")]
from dm2_common import digest, deck, deck_hash, exclusive, GIB, load, OWNER, ref, safe, save, utcnow, verify
from ptcg_lab.io import atomic_json

KEY = "DM3"
DM1 = AUTONOMY / "activations/DM1-top100-deck-and-endgame-20261209"
DM2 = AUTONOMY / "activations/DM2-D1-top10-ppo-20261210"
DM2_RELEASE = ROOT / "releases/validation/dm2-d1-top10-ppo-20261210"
PARENT_RUN = "20261210T003333Z_dm2-d1-science-03_9dadf7"
PARENT = ROOT / "runs" / PARENT_RUN
PARENT_BUNDLE = ROOT / "agents/learned/dm2-D1-top10-ppo-endpoint"
REQUESTED_BC_ORIGIN = ROOT / "agents/learned/tr17-b-endpoint"
BC_ORIGIN = ROOT / "agents/learned/pb2-shared-support-v1"
PARENT_MODEL = "ac8b2d6b5d238cc5f53c757d217d505e42fdba98160142889efd6d326c3feda2"
BC_MODEL = "719132b13c568557f4df032b1a0d3349b6cf95d07228c67621de0ac888cdbcf0"
D1 = "888f4a92d8942b18a7d601f4cd587caf312f3a9771eda925da575fc97ad17489"
AUTHORITY = AUTONOMY / "authorizations" / f"{STAGE.name}.json"
CORPUS = AUTONOMY / "proposals/high-score-replays-plus10000-20261116"
HOLDOUT = ("b450c2ddc428", "f7a11c26ea3e", "9fc23c2b3b1b", "aa954ea019ea", "ddb0c0c25290", "3a66bfdc8a48")
LEAGUE = (
    ("888f4a92d894", 20), ("5f11d3b72fed", 18), ("e6107fa610f3", 5),
    ("6237e143a5c3", 15), ("deffb774eab7", 14), ("27d93fec501f", 8),
    ("43e36f74babd", 6), ("6d5d118c8d17", 4), ("a70ee44f2826", 4),
    ("cabd798b2c01", 3), ("d72a3e26a900", 3),
)
PANEL_A = ("888f4a92d894", "5f11d3b72fed", "6237e143a5c3", "deffb774eab7", "27d93fec501f",
           "43e36f74babd", "6d5d118c8d17", "cabd798b2c01")


def idle():
    state=load(AUTONOMY/"state.json")
    if (state.get("controller_thread_id")!=OWNER or state.get("active_run_id") or state.get("active_job")
            or state.get("current_user_pause") or (AUTONOMY/"job.lock").exists()):
        raise ValueError("DM3 needs the idle, unpaused sole controller")
    return state


def publish(state, message):
    phase=state["forward_phases"][KEY]
    state.update(current_phase=f"DM3_{phase['status'].upper()}",updated_at=utcnow(),next_action=message)
    lp=AUTONOMY/"latest-continuation.json"
    latest=load(lp)
    latest.update(at=state["updated_at"],current_phase=state["current_phase"],next_action=message,
                  active_run_id=state["active_run_id"],budget_snapshot=state["budget_used"],DM3=phase)
    atomic_json(AUTONOMY/"state.json",state)
    atomic_json(lp,latest)
