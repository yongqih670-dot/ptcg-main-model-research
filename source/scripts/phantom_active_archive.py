"""Archive the prespecified independent Phantom Dive attachment decision."""
from collections import Counter, defaultdict
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json, read_json, utcnow
from scripts.hs4_register import AUTONOMY, ref, verify
from scripts.looking_prior_control import GIB, LOCK, state_for_study
from scripts.phantom_active_control import STAGE, STUDY, publish, rows


def percentage(value):
    return f'{100*value:+.2f}'


def interval(result):
    if result is None:
        return '没有可计分机会'
    lower, upper = result['censoring_inclusive_95']
    return f'{percentage(result["point"])} 个百分点，95% 区间 [{percentage(lower)}, {percentage(upper)}]'


def cell_summary(source_rows, details):
    summaries = defaultdict(Counter)
    for row in source_rows:
        t = row['task']
        stats = summaries[t['opponent'], t['seat']]
        stats.update(sources=1, changed_sources=bool(row['opportunities']), in_scope=row['in_scope'],
                     manual_attaches=row['manual_attach'], changed_roots=len(row['opportunities']))
    for row in details:
        t = row['task']
        key = t['opponent'], t['seat']
        summaries[key].update(scored_roots=1, robust_sources=row['robust'])
        if row['banks']:
            verify(row['banks'])
    return [{'opponent': o, 'seat': seat, **stats} for (o, seat), stats in sorted(summaries.items())]


def archive():
    started = time.monotonic()
    with exclusive(LOCK):
        state = state_for_study()
        phase = state['forward_phases'][STAGE]
        if phase['status'] != 'independent_not_admitted':
            raise ValueError('Only close after the frozen independent thresholds reject the rule')
        result = read_json(verify(phase['terminal_result']))
        plan = read_json(verify(phase['protocol']))
        if result['admitted'] or result['complete_source_BO3'] != plan['blind_sources']:
            raise ValueError('Cannot close a changed roster or an admitted candidate')
        sources = rows(phase, 'survey')
        cells = cell_summary(sources, result['details'])
        attempts = [read_json(verify(r['attempt']))[0] for r in phase['runs']]
        hours = sum(r['counted_execution_seconds'] for r in attempts)/3600
        artifacts = state['budget_used']['new_workspace_artifacts_gib']-phase['initial_budget']['new_workspace_artifacts_gib']
        gates = result['gates']
        n = len(sources)
        hits = result['changed_sources']
        roots = result['roots_by_status']
        mechanism = Counter(result['path_counts'])
        outcomes = Counter()
        for row in result['details']:
            outcomes.update(row['paired']['signed_pairs'])
        failed = [key for key, value in gates.items() if not value]
        failed_names = {'mechanical_pairs': '原生补齐费用', 'public_coverage': '可公开重建覆盖',
                        'terminal_pair_coverage': '终局完成率', 'robust_sources': '稳健正来源与跨对手及席位覆盖',
                        'actual_change_gain': '实际改招终局收益', 'all_candidate_gain': '全部适用局面终局收益',
                        'maximum_series_exposure': '完整 BO3 影响范围'}
        out = STUDY/'INDEPENDENT_READOUT.md'
        body = [
            '# 单次贴能补齐 Phantom Dive 的独立复验',
            '',
            f'完成 {n:,} 场新源 BO3，八个对手与两个席位各 {n//16} 场。规则在 {hits} 场改变 {roots["changed"]} 次选招，每百场 {100*hits/n:.2f} 场，分母包括未触发来源。',
            f'共有 {roots["manual"]:,} 次手动贴能，{roots["changed"]+roots["unchanged"]:,} 次进入预注册适用范围。其中 {result["score_source_count"]} 个独立来源被选入终局配对。',
            '',
            f'- 实际改招终局差为 {interval(result["actual_change_terminal_delta"])}。',
            f'- 全部适用贴能局面终局差为 {interval(result["all_opportunities_terminal_delta"])}。',
            f'- 全部手动贴能局面的敏感性结果为 {interval(result["all_manual_attachments_terminal_delta"])}。',
            f'- {result["complete_pairs"]:,}/{result["scheduled_world_pairs"]:,} 对得到两臂终局；{result["exact_payment_pairs"]:,} 对原生确认仅改招补齐费用。完整 BO3 作为分层重抽单位，区间计入截断。',
            f'- 相对冻结 DH1-off，改招后当回合 Phantom Dive 实际执行 {mechanism["candidate_current_phantom_used"]} 对，原招 {mechanism["base_current_phantom_used"]} 对。下一我方回合分别为 {mechanism["candidate_next_phantom_used"]} 和 {mechanism["base_next_phantom_used"]} 对。各臂对手拿奖分别为 {mechanism["candidate_opponent_prize"]}/{mechanism["candidate_known_opponent_prize"]} 与 {mechanism["base_opponent_prize"]}/{mechanism["base_known_opponent_prize"]}。',
            f'- 派生世界逐对收益为正 {outcomes["up"]} 对、负 {outcomes["down"]} 对、持平 {outcomes["tie"]} 对。稳健正来源 {result["robust_sources"]} 场，要求至少 12 场且满足对手及席位覆盖。',
            '',
            '未通过的预注册门槛为'+'、'.join(failed_names[k] for k in failed)+'。本项封存，训练更新和正式 BO3 都为零。单局配对终局用已校准的冻结裁判，双方从根节点各自续走，窗口后沿用原规则续打。派生世界不充作整场强度结果。',
            '',
            f'本轮独立作业共 {len(attempts)} 个，实际 CPU 作业墙时 {hours:.3f} 小时，新增归档约 {artifacts:.3f} GiB（写本摘要前）。',
        ]
        with out.open('x', encoding='utf-8') as handle:
            handle.write('\n'.join(body)+'\n')
        dest = STUDY/'STAGE_DECISION.json'
        atomic_json(dest, {'at': utcnow(), 'classification': 'independent_public_attachment_no_admission',
                           'protocol': phase['protocol'], 'frozen_base': plan['frozen_DH1_off'],
                           'diagnosis': plan['diagnosis'], 'old_census': plan['old_opportunity_census'],
                           'independent_result': phase['terminal_result'], 'readout': ref(out), 'cells': cells,
                           'failed_gates': failed, 'training_updates': 0, 'formal_BO3': 0,
                           'runs': phase['runs'], 'cpu_registered_job_hours': hours,
                           'additional_artifact_gib_before_archive': artifacts})
        phase['decision'] = ref(dest)
        state['budget_used']['new_workspace_artifacts_gib'] += (out.stat().st_size+dest.stat().st_size)/GIB
        state['budget_used']['cpu_job_wall_hours'] += (time.monotonic()-started)/3600
        publish(state, phase, 'archived_no_admission',
                'Archive the fixed last-color rule. No supported correction advances to training or formal BO3.')
        print(phase['decision'], failed, flush=True)


if __name__ == '__main__':
    archive()
