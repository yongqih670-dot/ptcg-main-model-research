"""FP variant. Priority (1-p)**beta * (p+c0) with a uniform sampling floor."""
from __future__ import annotations

from dataclasses import dataclass, field
import math


@dataclass
class OpponentEMA:
    wins: float = 0.0
    games: float = 0.0
    total_wins: int = 0
    total_losses: int = 0
    total_draws: int = 0

    def winrate(self, prior_alpha: float = 2.0) -> float:
        return (self.wins + prior_alpha) / (self.games + 2.0 * prior_alpha)


@dataclass
class PFSPScheduler:
    opponent_ids: list[str]
    beta: float = 2.0
    c0: float = 0.15
    floor_mass: float = 0.15
    ema_decay: float = 0.85
    prior_alpha: float = 2.0
    stats: dict[str, OpponentEMA] = field(default_factory=dict)

    def __post_init__(self):
        if not self.opponent_ids or len(set(self.opponent_ids)) != len(self.opponent_ids):
            raise ValueError("PFSPScheduler requires unique opponents")
        if not (0.0 <= self.floor_mass <= 1.0):
            raise ValueError("floor_mass must lie in [0, 1]")
        if not (0.0 < self.ema_decay <= 1.0):
            raise ValueError("ema_decay must lie in (0, 1]")
        for oid in self.opponent_ids:
            self.stats.setdefault(oid, OpponentEMA())

    def begin_update(self) -> None:
        """Apply exponential decay so EMA tracks current learner strength."""
        for st in self.stats.values():
            st.wins *= self.ema_decay
            st.games *= self.ema_decay

    def observe(self, opponent_id: str, reward: float) -> None:
        """Record a completed BO3 outcome (reward > 0 win, < 0 loss, == 0 draw)."""
        st = self.stats.setdefault(opponent_id, OpponentEMA())
        score = 1.0 if reward > 0 else 0.0 if reward < 0 else 0.5
        st.wins += score
        st.games += 1.0
        if reward > 0:
            st.total_wins += 1
        elif reward < 0:
            st.total_losses += 1
        else:
            st.total_draws += 1

    def priority(self, p: float) -> float:
        p_clamped = min(1.0, max(0.0, float(p)))
        return ((1.0 - p_clamped) ** self.beta) * (p_clamped + self.c0)

    def weights(self) -> dict[str, float]:
        k = len(self.opponent_ids)
        raw = [self.priority(self.stats[oid].winrate(self.prior_alpha)) for oid in self.opponent_ids]
        total = sum(raw)
        if total <= 0.0 or not math.isfinite(total):
            return {oid: 1.0 / k for oid in self.opponent_ids}
        floor_each = self.floor_mass / k
        adaptive_mass = 1.0 - self.floor_mass
        return {oid: floor_each + adaptive_mass * (u / total) for oid, u in zip(self.opponent_ids, raw)}

    def summary(self) -> dict[str, dict]:
        w = self.weights()
        return {
            oid: {
                "weight": round(w[oid], 5),
                "ema_wr": round(self.stats[oid].winrate(self.prior_alpha), 4),
                "total_w": self.stats[oid].total_wins,
                "total_l": self.stats[oid].total_losses,
                "total_d": self.stats[oid].total_draws,
            }
            for oid in self.opponent_ids
        }

    def state_dict(self) -> dict:
        return {
            "opponent_ids": list(self.opponent_ids),
            "beta": self.beta,
            "c0": self.c0,
            "floor_mass": self.floor_mass,
            "ema_decay": self.ema_decay,
            "prior_alpha": self.prior_alpha,
            "stats": {
                oid: {
                    "wins": st.wins,
                    "games": st.games,
                    "total_wins": st.total_wins,
                    "total_losses": st.total_losses,
                    "total_draws": st.total_draws,
                }
                for oid, st in self.stats.items()
            },
        }

    @classmethod
    def from_state_dict(cls, data: dict) -> "PFSPScheduler":
        sched = cls(
            opponent_ids=list(data["opponent_ids"]),
            beta=float(data["beta"]),
            c0=float(data["c0"]),
            floor_mass=float(data["floor_mass"]),
            ema_decay=float(data["ema_decay"]),
            prior_alpha=float(data["prior_alpha"]),
        )
        for oid, st in data.get("stats", {}).items():
            sched.stats[oid] = OpponentEMA(**st)
        return sched


def history_snapshot_weights(history_len: int, window: int = 16) -> list[float]:
    """Recency-focused weights over historical self snapshots (avoids over-sampling weak v0)."""
    if history_len <= 0:
        return []
    if window < 1:
        raise ValueError("Expected positive window")
    start = max(0, history_len - window)
    weights = [0.0] * history_len
    # Linearly rising weight across recent window, tiny floor for older snapshots if any.
    for i in range(start, history_len):
        weights[i] = float(i - start + 1)
    if start > 0:
        recent_sum = sum(weights[start:])
        old_each = (0.10 * recent_sum) / start
        for i in range(start):
            weights[i] = old_each
    total = sum(weights)
    return [w / total for w in weights]


def dual_seat_bo3_weights(w_latest: float, w_hist: float) -> tuple[float, float, float]:
    """Correct for two collected seats. Decision shares still depend on game lengths."""
    if not (0 <= w_latest <= 1 and 0 <= w_hist <= 1 - w_latest):
        raise ValueError("Invalid mixture")
    w_latest = float(w_latest)
    w_hist = float(w_hist)
    w_fixed = max(0.0, 1.0 - w_latest - w_hist)
    raw_latest = 0.5 * w_latest
    denom = raw_latest + w_hist + w_fixed
    if denom <= 0.0:
        raise ValueError("Invalid self_weights sum")
    return raw_latest / denom, w_hist / denom, w_fixed / denom
