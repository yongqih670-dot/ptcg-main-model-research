"""FP offline comparison tools. Inputs must be complete series."""
import numpy as np


def bootstrap_diff_ci(scores_a: np.ndarray, scores_b: np.ndarray, n_boot: int = 20000, seed: int = 12345) -> dict:
    """Paired differences only. Never pair independent deals by row number."""
    scores_a, scores_b = (np.asarray(v, dtype=float) for v in (scores_a, scores_b))
    if (not scores_a.size or scores_a.ndim != 1 or scores_a.shape != scores_b.shape
            or not all(np.isfinite(v).all() for v in (scores_a, scores_b)) or n_boot < 1):
        raise ValueError("Expected two aligned finite samples")
    rng = np.random.default_rng(seed)
    n = len(scores_a)
    diff = scores_b - scores_a
    means = np.empty(n_boot)
    for start in range(0, n_boot, 256):
        block = means[start:start + 256]
        idx = rng.integers(0, n, size=(len(block), n))
        block[:] = diff[idx].mean(axis=1)
    lo, hi = np.quantile(means, [0.025, 0.975])
    return {
        'mean_a': float(scores_a.mean()),
        'mean_b': float(scores_b.mean()),
        'diff': float(diff.mean()),
        'ci95': [float(lo), float(hi)],
        'p_gt_0': float((means > 0).mean()),
    }


def stratified_scores(counts, n_boot=10000, seed=12345):
    """Equal stratum weights. Order count triples as wins, draws, losses.

    Adapted from the independent evaluation helper. Use distinct random streams
    for different arms. Results are samples, not a test of paired differences.
    """
    if not counts or n_boot < 1:
        raise ValueError("Missing strata or draws")
    rng = np.random.default_rng(seed)
    out = np.zeros(n_boot)
    for cell in counts:
        if len(cell) != 3 or any(type(n) is not int or n < 0 for n in cell) or not sum(cell):
            raise ValueError("Invalid WDL stratum")
        n = sum(cell)
        draws = rng.multinomial(n, np.asarray(cell) / n, size=n_boot)
        out += (draws[:, 0] + .5 * draws[:, 1]) / n
    return out / len(counts)
