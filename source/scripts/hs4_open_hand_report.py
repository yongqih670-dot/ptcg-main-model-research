"""Validate the whole schedule and archive the complete-BO3 result."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json, read_json, read_series, utcnow
from ptcg_lab.volume_statistics import bootstrap_cells
from scripts.hs4_open_hand_control import STUDY, load, publish, verify_frozen_inputs
from scripts.hs4_register import AUTONOMY, ref, verify
from scripts.hs4_value_control import LOCK

ARMS = ('normal', 'open')
OUTCOMES = {'win': 1., 'draw': .5, 'loss': 0.}


def scores(rows, schedule, weights, seed):
    expected = {task['slot']: task for block in schedule for task in block}
    if len(expected) != sum(map(len, schedule)) or {r['series_id']: r['task'] for r in rows} != expected:
        raise ValueError('The completed BO3 set differs from the preregistration')
    if len(rows) != len(expected) or len({r['replay']['sha256'] for r in rows}) != len(rows):
        raise ValueError('The experiment contains duplicate BO3 entries')
    counts = Counter((task['arm'], task['opponent'], task['seat']) for task in expected.values())
    groups, wdl, behavior, cells = defaultdict(list), defaultdict(Counter), defaultdict(Counter), defaultdict(Counter)
    for row in sorted(rows, key=lambda row: row['series_id']):
        task = row['task']
        arm, opponent, seat = (task[k] for k in ('arm', 'opponent', 'seat'))
        if row['framework_status'] != ['DONE', 'DONE']:
            raise ValueError('An incomplete BO3 entered the results')
        verify(row['replay'])
        result = row['result']
        groups[arm, opponent, seat].append(OUTCOMES[result])
        wdl[arm][result] += 1
        cells[opponent, seat][arm+'_'+result] += 1
        behavior[arm].update(row['stats'])
    means, samples = bootstrap_cells(groups, counts, seed)
    win_means, win_samples = bootstrap_cells({key: [float(value == 1.) for value in scores]
                                               for key, scores in groups.items()}, counts, seed)

    def weighted(values, arm):
        return sum(weights[opp] / 2 * values[arm, opp, seat] for opp in weights for seat in (0, 1))

    def interval(samples):
        return np.quantile(weighted(samples, 'open') - weighted(samples, 'normal'), [.025, .975]).tolist()

    per_arm = {}
    for arm in ARMS:
        n = wdl[arm].total()
        per_arm[arm] = {'complete_BO3': n, **{kind: wdl[arm][kind] for kind in OUTCOMES},
            'strict_win_rate': wdl[arm]['win']/n, 'weighted_strict_win_rate': weighted(win_means, arm),
            'weighted_score': weighted(means, arm),
            'search': dict(behavior[arm])}
    return {'arms': per_arm,
        'open_minus_normal_weighted_score': per_arm['open']['weighted_score'] - per_arm['normal']['weighted_score'],
        'score_difference_ci95': interval(samples),
        'open_minus_normal_weighted_win': per_arm['open']['weighted_strict_win_rate'] - per_arm['normal']['weighted_strict_win_rate'],
        'strict_win_difference_ci95': interval(win_samples),
        'strata': [{'opponent': opp, 'seat': seat, 'opponent_weight': weights[opp],
                    'per_arm_BO3': counts['normal', opp, seat], **dict(cells[opp, seat]),
                    'score_open_minus_normal': means['open', opp, seat] - means['normal', opp, seat]}
                   for opp in weights for seat in (0, 1)],
        'bootstrap_replicates': 20000, 'bootstrap_unit': 'complete independent BO3, stratified by arm, opponent and seat'}


def report():
    with exclusive(LOCK):
        state, phase = load()
        if phase['status'] != 'evaluation_ready':
            raise ValueError('The registered jobs are not finished')
        protocol = read_json(verify(phase['protocol']))
        for item in protocol['runtime']:
            verify(item)
        inputs = verify_frozen_inputs(protocol['inputs'])
        attempts = phase['runs']
        finished = [run for run in attempts if run['mode'] == 'evaluation' and run.get('metrics')]
        if sorted(run['block'] for run in finished) != list(range(len(protocol['blocks']))):
            raise ValueError('Some fixed evaluation jobs are missing')
        rows = []
        for run in finished:
            metrics = read_json(verify(run['metrics']))
            if metrics['protocol'] != phase['protocol'] or metrics['block'] != run['block']:
                raise ValueError('The registered job protocol differs')
            rows.extend(read_series(verify(metrics['journal'])))
        result = scores(rows, protocol['blocks'], inputs['opponent_weights'], protocol['bootstrap_seed'])
        used = state['budget_used']
        delta = {key: used[key]-phase['baseline_budget'][key] for key in (
            'cpu_job_wall_hours', 'gpu_job_wall_hours', 'executed_research_experiments', 'new_workspace_artifacts_gib')}
        result.update(at=utcnow(), protocol=phase['protocol'], attempts=attempts, real_budget=delta)
        result_path = STUDY / 'RESULTS.json'
        atomic_json(result_path, result)
        lines = ['# 全程明牌 BO3 对照', '', '每组 1,640 场，按同一八对手面板及每个对手下的两个席位运行。'
            '两组使用相同冻结 A 与选招器，只有明牌组可按出招时的对方当前手牌约束抽样。', '',
            '| 组别 | 胜 | 平 | 负 | BO3 胜率 | 加权 BO3 得分 |', '|---|---:|---:|---:|---:|---:|']
        for arm, title in [('normal', '正常'), ('open', '明牌')]:
            a = result['arms'][arm]
            lines.append(f'| {title} | {a["win"]} | {a["draw"]} | {a["loss"]} | {a["strict_win_rate"]:.2%} | {a["weighted_score"]:.2%} |')
        gain = 100*result['open_minus_normal_weighted_score']
        lower, upper = (100*point for point in result['score_difference_ci95'])
        win_gain = 100 * result['open_minus_normal_weighted_win']
        win_lower, win_upper = (100 * point for point in result['strict_win_difference_ci95'])
        lines.extend(['', f'明牌减正常为 {gain:+.2f} 个百分点，95% 区间 [{lower:+.2f}, {upper:+.2f}]。'
            'BO3 得分按胜 1、平 0.5、负 0 加权，区间按策略、对手和席位独立重抽完整 BO3。',
            f'只计胜场时，加权胜率差为 {win_gain:+.2f} 个百分点，95% 区间 [{win_lower:+.2f}, {win_upper:+.2f}]。', ''])
        for arm, title in [('normal', '正常组'), ('open', '明牌组')]:
            s = result['arms'][arm]['search']
            lines.append(f'{title}有 {s["live_decisions"]:,} 次实战选招，{s["choice_prompts"]:,} 次可选动作，'
                         f'其中 {s["scored_grids"]:,} 次完成搜索并计分，{s.get("scored_setup_grids",0):,} 次发生在开局。')
        open_stats = result['arms']['open']['search']
        lines.extend(['', f'明牌组逐次读取 {open_stats["hand_reads"]:,} 次当前手牌，完成 '
            f'{open_stats["scored_conditioned_grids"]:,} 次以该手牌为条件的搜索。'
            '当原生世界无法重建时，选招器回退到公共先验或冻结 A，明牌的实际可用范围以这些覆盖数字为准。', '',
            f'实际 CPU 作业 {delta["cpu_job_wall_hours"]:.2f} 小时，GPU {delta["gpu_job_wall_hours"]:.2f} 小时，'
            f'归档 {delta["new_workspace_artifacts_gib"]:.2f} GiB。'])
        path = STUDY / 'REPORT.md'
        with path.open('x', encoding='utf-8', newline='\n') as out:
            out.write('\n'.join(lines)+'\n')
        phase.update(result=ref(result_path), report=ref(path))
        publish(state, phase, 'closed', 'The complete matched current-hand evaluation is archived')
        with (AUTONOMY / 'CURRENT_GOAL.md').open('a', encoding='utf-8') as out:
            out.write('\n全程明牌对照已完成，见 [报告](activations/HS4-hand-information-20261122/open-hand-bo3-20261128/REPORT.md)。\n')
        print(json.dumps({'result': phase['result'], 'report': phase['report'], 'arms': result['arms'],
                          'difference_pp': gain, 'CI95_pp': [lower, upper], 'cost': delta}), flush=True)


if __name__ == '__main__':
    report()
