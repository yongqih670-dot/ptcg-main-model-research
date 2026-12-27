"""FP return and calibration calculations for complete recurrent games.

The sequence validator comes from the same FP snapshot. No trainer or GPU imports.
"""
import numpy as np


def complete_sequences(decisions):
    """Reject shuffled, partial, duplicated or mixed-version recurrent games."""
    sequences, current, seen = [], [], set()
    identity = None
    policy_version = None
    for i, decision in enumerate(decisions):
        key = tuple(decision.get(k) for k in ('series_id', 'round', 'learner_seat', 'policy_version'))
        if any(v is None for v in key):
            raise ValueError('Recurrent decisions need complete game/policy identity')
        if policy_version is None:policy_version=key[-1]
        if key[-1]!=policy_version:raise ValueError('Mixed recurrent policy versions')
        if type(decision.get('sequence_start')) is not bool or type(decision.get('terminal')) is not bool:
            raise ValueError('Sequence boundary flags must be booleans')
        if type(decision.get('sequence_index')) is not int or decision['sequence_index']!=len(current):
            raise ValueError('Missing, duplicated or reordered recurrent decision')
        if not isinstance(decision.get('steps'),list) or not decision['steps']:
            raise ValueError('Recurrent decision has no conditional steps')
        if not current:
            if not decision.get('sequence_start') or key in seen:
                raise ValueError('Missing sequence start or duplicate game')
            identity = key
            seen.add(key)
        elif decision.get('sequence_start') or key != identity:
            raise ValueError('Discontinuous recurrent game')
        current.append(i)
        if decision['terminal']:
            sequences.append(current)
            current = []
    if current or not sequences:
        raise ValueError('Only complete games may enter recurrent PPO')
    return sequences


def dual_lambda_gae(
    decisions: list[dict],
    gamma: float = 1.0,
    lam_actor: float = 0.95,
    lam_critic: float = 0.98,
    *,
    value_key: str = "old_value",
) -> tuple[np.ndarray, np.ndarray]:
    """Compute (actor_advantages, critic_returns) respecting exact episode boundaries."""
    n = len(decisions)
    if n == 0:
        raise ValueError("dual_lambda_gae requires non-empty decisions")
    complete_sequences(decisions)

    values = np.array([float(d[value_key]) for d in decisions], dtype=np.float64)
    rewards = np.array([float(d["reward"]) for d in decisions], dtype=np.float64)
    terminals = np.array([bool(d["terminal"]) for d in decisions], dtype=bool)

    adv_actor = np.zeros(n, dtype=np.float64)
    adv_critic = np.zeros(n, dtype=np.float64)
    last_a = 0.0
    last_c = 0.0
    next_v = 0.0

    for i in reversed(range(n)):
        cont = 0.0 if terminals[i] else 1.0
        delta = rewards[i] + gamma * cont * next_v - values[i]
        last_a = delta + gamma * lam_actor * cont * last_a
        last_c = delta + gamma * lam_critic * cont * last_c
        adv_actor[i] = last_a
        adv_critic[i] = last_c
        next_v = values[i]

    returns = (adv_critic + values).astype(np.float32)
    return adv_actor.astype(np.float32), returns

def critic_calibration_metrics(decisions: list[dict], *, value_key: str = "old_value") -> dict:
    """Measure critic calibration (MSE, R2, bias, corr) split by game progress."""
    seqs = complete_sequences(decisions)
    buckets = {"early": ([], []), "mid": ([], []), "late": ([], []), "all": ([], [])}
    for seq in seqs:
        terminal_r = float(decisions[seq[-1]]["reward"])
        length = len(seq)
        for pos, idx in enumerate(seq):
            v = float(decisions[idx][value_key])
            frac = pos / max(length - 1, 1)
            key = "early" if frac < 1.0 / 3.0 else "mid" if frac < 2.0 / 3.0 else "late"
            buckets[key][0].append(v)
            buckets[key][1].append(terminal_r)
            buckets["all"][0].append(v)
            buckets["all"][1].append(terminal_r)

    report = {}
    for key, (vs_list, rs_list) in buckets.items():
        if not vs_list:
            continue
        vs = np.asarray(vs_list, dtype=np.float64)
        rs = np.asarray(rs_list, dtype=np.float64)
        mse = float(np.mean((vs - rs) ** 2))
        var_r = float(np.var(rs))
        r2 = float(1.0 - mse / (var_r + 1e-12))
        corr = float(np.corrcoef(vs, rs)[0, 1]) if np.std(vs) > 1e-9 and np.std(rs) > 1e-9 else 0.0
        report[key] = {
            "count": len(vs_list),
            "mean_v": float(vs.mean()),
            "mean_r": float(rs.mean()),
            "bias": float(vs.mean() - rs.mean()),
            "mse": mse,
            "r2": r2,
            "corr": corr,
        }
    return report
