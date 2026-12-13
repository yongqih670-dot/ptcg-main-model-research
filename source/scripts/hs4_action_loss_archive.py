"""Seal the frozen-A study at the registered negative development stop."""
from collections import Counter
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json, read_json, utcnow
from scripts.hs4_action_loss_control import GIB, STUDY, load, publish
from scripts.hs4_register import AUTONOMY, ref, verify
from scripts.hs4_value_control import LOCK

TITLES = {'start_budew_second': '后攻以含羞苞首发', 'search_dreepy': '开局检索多龙梅西亚',
          'recon_before_evolve': '进化前先用多龙奇能力', 'allocate_matching_energy': '把同一张能量贴给能利用它的对象',
          'promote_ready_attacker': '被击倒后换上已备能的攻击者', 'hammer_disable_active': '粉碎锤拆掉前排攻击所需的能量'}


def pct(value, signed=False):
    return '—' if value is None else (f'{100*value:+.2f}' if signed else f'{100*value:.2f}')


def interval(values):
    return f'[{pct(values[0], True)}, {pct(values[1], True)}]'


def archive():
    start = time.monotonic()
    with exclusive(LOCK):
        state, phase = load()
        if phase['status'] != 'negative_development':
            raise ValueError('The registered negative-development stop is not in effect')
        sources = read_json(verify(phase['inventory']))
        census = read_json(verify(phase['census']))
        decision = read_json(verify(phase['decision']))
        plan = read_json(verify(phase['protocol']))
        assert decision['frozen_candidate'] is None and decision['fresh_independent_opened_BO3'] == decision['formal_BO3'] == 0
        assert not any(v['pass'] for v in decision['estimates'].values())
        assert len({r['source_SHA256'] for r in sources['subjects']}) == census['development_BO3'] == 1536
        for key in ('sources', 'retired_research', 'exclusions', 'census_metric', 'pair_panel'):
            verify(phase[key])
        for binding in plan['runtime']:
            verify(binding)
        for record in phase['runs']:
            verify(record['attempt'])
            if record.get('metric'):
                verify(read_json(verify(record['metric']))['journal'])
        limits = read_json(AUTONOMY/'policy.json')
        used = state['budget_used']
        assert all(limits['budget'][k+'_max']-used[k]>=limits['budget'][k+'_reserved_final']
                   for k in ('cpu_job_wall_hours','gpu_job_wall_hours'))
        assert limits['budget']['executed_research_experiments_max']-used['executed_research_experiments']>=limits['stopping']['new_raw_research_runs_reserved_final']
        budget = {k: used[k]-phase['baseline_budget'][k] for k in ('cpu_job_wall_hours', 'gpu_job_wall_hours',
                                                                   'new_workspace_artifacts_gib','executed_research_experiments')}
        historical = Counter()
        for row in sources['all_source_cohorts']:
            historical.update(row['eligibility_counts'])
        lines = ['# 原版 A 的高频失分动作', '',
            f'从连续七批原版 A 的档案核对 {historical.total():,} 场 BO3，固定抽取 1,536 场历史开发来源。'
            f'其中 {census["result_counts"].get("win",0):,} 胜、{census["result_counts"].get("draw",0):,} 平、'
            f'{census["result_counts"].get("loss",0):,} 负。原版动作、牌表和完整轨迹指纹均与登记一致。'
            '全程明牌和普通全动作搜索对照另行封存。', '',
            '| 公开动作替代 | 发现每百场机会 | 发现每百场改招（95% 区间） | 开发复核每百场改招 | 可比局势中败局的超额改招率 | 未落后子组的超额改招率 |',
            '|---|---:|---:|---:|---:|---:|']
        for key, desc in sorted(census['families'].items(), key=lambda item: -item[1]['discovery']['rates']['change']['point']):
            d, r = desc['discovery'], desc['replication']
            rates = d['rates']
            exposure = rates['change']
            matched = d['matched_game_loss_excess']['point']
            not_trailing = d['matched_game_loss_excess_not_trailing']['point']
            lines.append(f'| {TITLES[key]} | {pct(rates["any_opportunity"]["point"])} | {pct(exposure["point"])} '
                         f'{interval(exposure["CI95"])} | {pct(r["rates"]["change"]["point"])} | {pct(matched, True)} | {pct(not_trailing, True)} |')
        lines.extend(['', '机会和改招以完整 BO3 去重。败局超额改招率单位为百分点。比较组按对手、席位、回合、'
                      '出招前奖赏、资源和手牌规模匹配。该差值描述关联，模拟配对另行检验改招的收益。', '',
                      '| 进入配对的动作 | 改招来源 | 条件终局差（95% 保守区间，百分点） | 终局覆盖 | 原生合法覆盖 | 全部开发 BO3 来源的局面收益代理值 |',
                      '|---|---:|---:|---:|---:|---:|'])
        for key in census['ranked_for_native']:
            scored = decision['estimates'][key]['combined']
            point = scored['point_on_scored_pairs']
            proxy = point * scored['weighted_exposure'] if point is not None else None
            lines.append(f'| {TITLES[key]} | {scored["scoring_source_BO3"]} | {pct(scored["point_on_scored_pairs"], True)} '
                         f'{interval(scored["conservative_CI95"])} | {pct(scored["uncensored_coverage"])}% | '
                         f'{pct(scored["native_legal_coverage"])}% | {pct(proxy, True)} |')
        if not census['ranked_for_native']:
            lines.append('| 无动作达到频率和覆盖要求 | — | — | — | — | — |')
        lines.extend(['', f'原生配对前精确复现 {decision["original_A_exact_action_calls"]:,} 次冻结 A 的实际选择。'
            '每个机制每个完整 BO3 只评分首次分歧。两臂共享抽样世界、后续策略和随机流，未终局的分支保留上下界。', '',
            '代理值以百分点表示，通过将分歧局面的模拟收益乘以整场改招暴露率得到，描述收益可能覆盖多少来源。'
            '整场胜率只可通过正式对战估计。', '',
            '没有候选通过预注册开发门槛，独立留出和正式 BO3 均为零。', '',
            f'实际消耗 {budget["cpu_job_wall_hours"]:.3f} CPU 作业小时、{budget["gpu_job_wall_hours"]:.3f} GPU 小时，'
            f'{budget["executed_research_experiments"]} 个登记作业。'])
        report = STUDY/'REPORT.md'
        with report.open('x', encoding='utf-8', newline='\n') as stream:
            stream.write('\n'.join(lines)+'\n')
        index = STUDY/'CLOSURE.json'
        atomic_json(index, {'at': utcnow(), 'status':'negative_development', 'report':ref(report), 'protocol':phase['protocol'],
            'source_inventory':phase['inventory'], 'census':phase['census'], 'decision':phase['decision'],
            'hand_research_closure':phase['retired_research'], 'runs':phase['runs'], 'actual_budget':budget,
            'formal_BO3':0, 'fresh_validation_BO3':0, 'final_reserves_verified':True})
        phase.update(report=ref(report), closure=ref(index))
        used['cpu_job_wall_hours'] += (time.monotonic()-start)/3600
        used['new_workspace_artifacts_gib'] += (report.stat().st_size+index.stat().st_size)/GIB
        publish(state, phase, 'closed_negative_development', 'No candidate met the locked pilot gates. Keep original A')
        with (AUTONOMY/'CURRENT_GOAL.md').open('a', encoding='utf-8') as stream:
            stream.write('\n冻结 A 动作诊断已结案，见 [实验报告](activations/HS4-hand-information-20261122/a-action-loss-20261128/REPORT.md)。\n')
        print(phase['closure'])


if __name__ == '__main__':
    archive()
