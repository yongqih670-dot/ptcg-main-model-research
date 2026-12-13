"""Old-bank diagnosis and bounded paired-mean inference for native adjudication."""
from collections import Counter
from pathlib import Path
import sys

import numpy as np
from scipy.special import logsumexp

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.hs2_early_control import AUTONOMY, STAGE as PARENT
from scripts.hs2_early_experiment import collect, load
from scripts.hs2_early_report import paired_arrays
from ptcg_lab.io import read_json

VALUES = np.array([-1., -.5, 0., .5, 1.])
FRACTIONS = np.array([.025, .05, .10, .20, .35, .50, .65, .80, .95])
TAIL_ALPHA = .05/6


def log_e(counts, values, null):
    factors = 1 + FRACTIONS[:, None] * (values-null)/(1+null)
    return logsumexp(np.asarray(counts) @ np.log(factors).T, axis=-1) - np.log(len(FRACTIONS))


def frequencies(sample, levels):
    return np.stack([(sample == v).sum(axis=-1) for v in levels], axis=-1)


def lower(sample, radius):
    levels = np.linspace(-1, 1, 4*radius+1)
    counts = frequencies(np.asarray(sample)/radius, levels)
    if counts.sum() != len(sample):
        raise ValueError('The bounded paired payoff sample must lie on its registered half-point grid')
    a, b = -1., 1.
    for _ in range(28):
        mid = (a+b)/2
        if log_e(counts, levels, mid) >= -np.log(TAIL_ALPHA):
            a = mid
        else:
            b = mid
    return radius*a


def interval(low_sample, high_sample, radius=1):
    return [lower(low_sample, radius), -lower(-np.array(high_sample), radius)]


def describe(low, high):
    a, b = interval(low[0], high[0]), interval(low[1], high[1])
    interaction = interval(low[1]-high[0], high[1]-low[0], 2)
    m = .05
    reversal = ((a[0] > m and b[1] < -m) or (b[0] > m and a[1] < -m))
    possible = ((a[1] > m and b[0] < -m) or (b[1] > m and a[0] < -m))
    small = max(map(abs, interaction)) < 2*m
    return {'intervals': [a, b], 'interaction_interval': interaction,
            'verified_reversal': reversal, 'practical_reversal_excluded': not possible or small,
            'small_interaction': small}


def old_bootstrap(banks, rng):
    """Design power at each cap, under empirical laws or predeclared effect scenarios."""
    samples = [paired_arrays(bank) for bank in banks]
    laws = [frequencies(d, VALUES)/len(d) for d, _, _ in samples]
    scenarios = {'empirical_old': laws, 'true_small_both_zero': [symmetric(p) for p in laws],
                 'true_opposite_10pp': [tilt(laws[0], .10), tilt(laws[1], -.10)],
                 'true_opposite_15pp': [tilt(laws[0], .15), tilt(laws[1], -.15)]}
    output = {}
    for name, (p, q) in scenarios.items():
        result = {}
        for n in (72, 128, 256, 384, 512, 768, 1024, 1536, 2048):
            x, y = rng.multinomial(n, p, 3000), rng.multinomial(n, q, 3000)
            def above(f, cutoff):
                return log_e(f, VALUES, cutoff) >= -np.log(TAIL_ALPHA)
            a, b = above(x, .05), above(y, .05)
            c, d = above(x[:, ::-1], .05), above(y[:, ::-1], .05)
            flip = (a & d) | (b & c)
            xp, yp = above(x, -.05), above(y, -.05)
            xn, yn = above(x[:, ::-1], -.05), above(y[:, ::-1], -.05)
            # Sufficient evidence to exclude each practically opposite ordering.
            no_flip = (xn | yp) & (yn | xp)
            result[str(n)] = {'flip_power': float(flip.mean()), 'exclusion_power_no_interaction_test': float(no_flip.mean()),
                              'halfwidth_each_normal_only': [1.96*float(np.sqrt(np.dot(z, VALUES**2)-np.dot(z, VALUES)**2)/np.sqrt(n)) for z in (p,q)]}
        output[name] = result
    return output


def symmetric(p):
    return (p+p[::-1])/2


def tilt(p, target):
    base = .999*p+.001/len(p)
    lo, hi = -30., 30.
    for _ in range(40):
        mid = (lo+hi)/2
        q = base*np.exp(mid*VALUES)
        q /= q.sum()
        if q@VALUES < target:
            lo = mid
        else:
            hi = mid
    return q


def legacy_audit(parent):
    full = load(parent, 'result')
    chosen = load(parent, 'extension_roster')['exact_extended_source_ids']
    archives = {name: collect(parent, name) for name in ('screen', 'confirm', 'extension')}
    rng = np.random.default_rng(202612070021)
    result = []
    for i in chosen:
        rs = [archives[stage][i] for stage in archives]
        source = next(r for r in full['roots'] if r['source_id'] == i)
        assert all(r['status'] == 'scored' for r in rs)
        sampled = [r['banks'] for r in rs]
        data = [[w for batch in sampled[1:] for w in batch[h]] for h in range(2)]
        assert list(map(len, data)) == [72, 72]
        by_batch = {}
        noise = []
        for stage, batch in zip(archives, sampled, strict=True):
            row = []
            for h in batch:
                d, e, complete = paired_arrays(h)
                a = np.array([w['arms']['0']['terminal'] for w in h if all(v['terminal'] is not None for v in w['arms'].values())])
                b = np.array([w['arms']['1']['terminal'] for w in h if all(v['terminal'] is not None for v in w['arms'].values())])
                row.append({'pairs': len(h), 'finished': int(sum(complete)), 'mean': float(d.mean()),
                            'paired_sd': float(d[complete].std(ddof=1)), 'censor': float(e.mean()),
                            'action0_sd': float(a.std(ddof=1)), 'action1_sd': float(b.std(ddof=1)),
                            'delta_histogram': {str(k): v for k, v in Counter(d[complete].tolist()).items()}})
            by_batch[stage] = row
        for h in data:
            d,e,complete = paired_arrays(h)
            a, b = (np.array([w['arms'][str(i)]['terminal'] for w, ok in zip(h, complete, strict=True) if ok]) for i in range(2))
            pair_se = (a-b).std(ddof=1)/len(a)**.5
            independent_se = np.sqrt(a.var(ddof=1)+b.var(ddof=1))/len(a)**.5
            noise.append({'point':float(d.mean()), 'censor_bounds':[float((d-e).mean()),float((d+e).mean())],
                          'complete_case_paired_se':float(pair_se), 'same_marginals_independent_seed_se':float(independent_se)})
        lowers, uppers = zip(*[(d-e, d+e) for d,e,_ in map(paired_arrays, data)], strict=True)
        result.append({'source_id': i, 'source': source['original_source'], 'step': source['root']['step'],
                       'card_ids': source['candidate_card_ids_in_score_order'], 'old_conservative_intervals': source['hand_delta_exact_conservative_intervals'],
                       'batches': by_batch, 'combined': noise, 'proposed_paired_evidence_bounds_old_only':describe(lowers,uppers),
                       'design_power_conditional_censor_neutral_and_optimistic': old_bootstrap(data,rng)})
    return result


if __name__ == '__main__':
    import json
    rows = legacy_audit(read_json(AUTONOMY/'state.json')['forward_phases'][PARENT])
    print(json.dumps([{k:r[k] for k in ('source_id','batches','combined','proposed_paired_evidence_bounds_old_only')} for r in rows]))
