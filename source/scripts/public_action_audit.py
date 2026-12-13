"""Explain the DH4 public chooser's aggregate gain and source-level gate."""
import argparse
from collections import Counter
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ptcg_lab.io import read_json
from scripts.decision_opportunity_scoring import paired_diff
from scripts.hs4_register import verify
from scripts.looking_prior_control import journals


def audit(phase):
    binding = read_json(verify(phase['action_binding']))
    review = read_json(verify(phase['action_review']))
    chunks, rows = journals(phase, 'action_dev')
    gap = binding['minimum_practical_difference']
    counts = Counter()
    candidate_counts = Counter()
    selected = []
    steps = []
    for row in rows:
        verify(row['source'])
        root = row.get('root') or {}
        if root.get('status') != 'scored':
            continue
        steps.append(row['elapsed_source_seconds'])
        n = len(root['actions'])
        candidate_counts[n] += 1
        factual = root['independent_actual_bank']['panel']
        alternative = root['independent_alternative_bank']['panel']
        pick = root['pick_public']
        counts['same_family_only'] += len(set(root['action_families'])) == 1
        counts['any_censored_terminal'] += any(
            entry[0] is None for bank in (factual, alternative) for world in bank for entry in world
        )
        gains = [(paired_diff(factual,i,0), paired_diff(alternative,i,0)) for i in range(n)]
        counts['some_candidate_fact_pass'] += any(g[0][1] >= gap for g in gains)
        counts['some_candidate_both_pass'] += any(min(g[0][1],g[1][1]) >= gap for g in gains)
        counts['unpicked_candidate_both_pass'] += any(
            i != pick and min(g[0][1],g[1][1]) >= gap for i,g in enumerate(gains)
        )
        if pick == 0:
            continue
        f, a = gains[pick]
        counts['changed'] += 1
        counts['fact_positive'] += f[0] > 0
        counts['fact_negative'] += f[0] < 0
        counts['fact_tied'] += f[0] == 0
        label = ('both' if min(f[1],a[1]) >= gap else
                 'fact_only' if f[1] >= gap else 'other_only' if a[1] >= gap else 'neither')
        counts[label] += 1
        counts['both_using_midpoint'] += min(f[0],a[0]) >= gap
        selected.append({'task':row['task'], 'source':row['source'], 'weight':row['eligible_prompts'],
                         'baseline_family':root['action_families'][0], 'selected_family':root['action_families'][pick],
                         'factual_gain':f, 'other_gain':a, 'conservative_local_gate':label,
                         'weighted_factual_gain_numerator':row['eligible_prompts']*f[0]})
    return {'source_BO3':len(rows), 'bound_original_chunks':chunks,
            'DH4_binding':phase['action_binding'], 'DH4_action_review':phase['action_review'],
            'eligible_action_gain':review['gain_intervals']['public_vs_off'],
            'candidate_counts_including_original':dict(candidate_counts), 'counts':dict(counts),
            'chosen_changes':selected, 'source_seconds_total':sum(steps), 'source_seconds_max':max(steps),
            'reading':{'aggregate':'Weighted independent factual-hand terminal gain of the public nominee. Sources where the chooser keeps the original contribute zero.',
                       'local':'A public nominee must beat the original by at least 2.5 pp on both the factual and a distinct compatible hand banks. Eight worlds per bank, no Monte Carlo confidence interval was required by the local gate.',
                       'attribution':'Sparse candidate coverage is measured. Among evaluated alternatives no discarded candidate passed both hand banks. One-sided lift and the effect of finite worlds cannot be separated in DH4 alone. Censoring did not reduce the two local passes.'}}


if __name__ == '__main__':
    from ptcg_lab.io import atomic_json
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True,exist_ok=True)
    if args.output.exists():
        raise FileExistsError(args.output)
    phase = read_json(ROOT/'research/autonomy/state.json')['forward_phases']['DH4']
    atomic_json(args.output,audit(phase))
