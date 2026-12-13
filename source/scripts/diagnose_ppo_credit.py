"""Bounded posthoc scalar diagnostics from already committed learner trajectories.

No simulation, model inference, gradient updates, selection, or state mutation.
Outcome-derived targets here are analysis labels, never additional actor inputs.
"""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import sys
import time
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ptcg_lab.io import atomic_json, read_json, sha256, utcnow


def scalars(decisions, gamma, lam):
    """Preserve every round boundary; reject incomplete or mixed trajectories."""
    result = []
    current = []
    for d in decisions:
        if current and any(d[k] != current[0][k] for k in ('series_id', 'round', 'learner_seat', 'policy_version')):
            raise ValueError('Round boundary without terminal marker')
        if not d['terminal'] and d['reward'] != 0:
            raise ValueError('This diagnostic requires terminal-only rewards')
        current.append(d)
        if not d['terminal']:
            continue
        reward = float(d['reward'])
        if reward not in (-1., 0., 1.):
            raise ValueError('Unexpected terminal reward')
        advantage = 0.
        next_value = 0.
        backwards = []
        for distance, item in enumerate(reversed(current)):
            value = float(item['old_value'])
            if not np.isfinite(value):
                raise ValueError('Non-finite stored value')
            delta = float(item['reward']) + gamma * next_value - value
            advantage = delta + gamma * lam * advantage
            backwards.append({'distance': distance, 'value': value,
                'mc_return': reward * gamma ** distance,
                'gae_target': advantage + value, 'advantage': advantage,
                'terminal_reward_coefficient': (gamma * lam) ** distance})
            next_value = value
        result.extend(reversed(backwards))
        current = []
    if current:
        raise ValueError('Incomplete final round')
    return result


def aggregate(rows):
    if not rows:
        return {'decisions': 0}
    a = {k: np.array([r[k] for r in rows], dtype=np.float64) for k in rows[0]}
    variance = np.var(a['mc_return'])
    return {
        'decisions': len(rows), 'represented_rounds': int((a['distance'] == 0).sum()),
        'distance_to_terminal_quantiles': dict(zip(('p50', 'p90', 'p99'), np.quantile(a['distance'], [.5, .9, .99]).tolist())),
        'fraction_distance_at_least_20': float(np.mean(a['distance'] >= 20)),
        'fraction_distance_at_least_60': float(np.mean(a['distance'] >= 60)),
        'fraction_direct_terminal_reward_coefficient_below_0_05': float(np.mean(a['terminal_reward_coefficient'] < .05)),
        'mean_old_value': float(a['value'].mean()), 'mean_mc_return': float(a['mc_return'].mean()),
        'mc_value_rmse': float(np.sqrt(np.mean((a['mc_return'] - a['value']) ** 2))),
        'mc_value_explained_variance': float(1 - np.var(a['mc_return'] - a['value']) / variance) if variance > 1e-12 else None,
        'gae_target_rmse_from_mc': float(np.sqrt(np.mean((a['gae_target'] - a['mc_return']) ** 2))),
        'mean_absolute_gae_advantage': float(np.mean(np.abs(a['advantage']))),
    }


def diagnose(run, output, per_version=8, max_versions=12, max_seconds=45):
    started = time.monotonic()
    if not 1 <= per_version <= 8 or not 1 <= max_versions <= 12 or not 1 <= max_seconds <= 45:
        raise ValueError('Lightweight analysis bounds exceeded')
    run = run.resolve()
    output = output.resolve()
    if run.parent != ROOT / 'runs' or not output.is_relative_to(ROOT / 'research/autonomy/engineering'):
        raise ValueError('Unexpected analysis path')
    if output.exists():
        raise ValueError('Do not overwrite an earlier analysis')
    config = read_json(run / 'config.json')
    if config.get('job_kind') != 'train_ppo':
        raise ValueError('Expected an existing PPO training run')
    updates = read_json(run / 'training-updates.json')
    selected = []
    for update in sorted(updates, key=lambda x: x['version'])[:max_versions]:
        for sid in sorted(update['series_ids'])[:per_version]:
            selected.append((update['version'] - 1, sid))
    # Freeze the sampling protocol before opening trajectories. Inclusion never
    # depends on rewards, value errors, opponent outcomes, or current model score.
    protocol = {'at': utcnow(), 'run_id': run.name, 'selected': selected,
                'selection': 'first complete committed series by ID in first committed policy versions',
                'series_per_version_max': per_version, 'versions_max': max_versions,
                'wall_seconds_max': max_seconds, 'config_sha256': sha256(run / 'config.json'),
                'no_model_inference_or_optimization': True, 'no_promotion_evidence': True}
    atomic_json(output.with_suffix('.protocol.json'), protocol)
    import torch
    torch.set_num_threads(1)
    grouped = defaultdict(list)
    evidence = []
    partial = False
    for version, sid in selected:
        if time.monotonic() - started >= max_seconds:
            partial = True
            break
        summary_path = run / 'series' / f'{sid:06d}.json'
        summary = read_json(summary_path)
        path = (run / summary['trajectory_path']).resolve()
        if not path.is_relative_to(run / 'rollouts') or summary['statuses'] != ['DONE', 'DONE']:
            raise ValueError('Not a complete local committed BO3')
        if sha256(path) != summary['trajectory_sha256']:
            raise ValueError('Committed trajectory changed')
        # These are locally generated, hash-verified immutable training shards.
        data = torch.load(path, map_location='cpu', weights_only=False)
        if data['series_id'] != sid or data['policy_version'] != version:
            raise ValueError('Wrong trajectory identity')
        decisions = data['decisions']
        if any(d['series_id'] != sid or int(d['policy_version']) != version for d in decisions):
            raise ValueError('Mixed decision identity')
        rows = scalars(decisions, config['ppo']['gamma'], config['ppo']['gae_lambda'])
        grouped[version].extend(rows)
        evidence.append({'series_id': sid, 'policy_version': version, 'sha256': summary['trajectory_sha256'],
                         'summary_sha256': sha256(summary_path), 'decisions': len(rows)})
        del data, decisions
    report = {'at': utcnow(), 'run_id': run.name, 'protocol_sha256': sha256(output.with_suffix('.protocol.json')),
        'observed_seconds': time.monotonic() - started, 'partial_due_to_analysis_time_bound': partial,
        'gamma': config['ppo']['gamma'], 'lambda': config['ppo']['gae_lambda'],
        'evidence': evidence, 'per_version': {str(v): aggregate(rows) for v, rows in grouped.items()},
        'pooled': aggregate([r for rows in grouped.values() for r in rows]),
        'promotion_eligible': False, 'strength_conclusion': None,
        'limits': ['Small deterministic training-only sample, not independent evaluation.',
                   'Policy and opponent distributions change across versions; differences are not causal evidence.',
                   'Direct terminal coefficient is algebraic only; bootstrapped TD terms also carry credit.',
                   'Values were stored before the corresponding PPO update; no new model inference performed.']}
    atomic_json(output, report)
    return report


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('run', type=Path)
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    report = diagnose(args.run, args.output)
    print(json.dumps({k: report[k] for k in ('run_id', 'observed_seconds', 'partial_due_to_analysis_time_bound', 'pooled')}))
