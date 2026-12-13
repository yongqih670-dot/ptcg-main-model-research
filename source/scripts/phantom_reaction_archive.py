"""Seal the completed public own-front decision and accounting."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json, read_json, utcnow
from scripts.hs4_register import ref, verify
from scripts.looking_prior_control import GIB, LOCK, state_for_study
from scripts.phantom_reaction_audit import STAGE, STUDY, publish


def delta(item):
    if not item:
        return '无可评分改招'
    lower, upper = item['censoring_inclusive_95']
    return f'{100*item["point"]:+.2f} 个百分点，95% 区间 [{100*lower:+.2f}, {100*upper:+.2f}]'


def archive():
    with exclusive(LOCK):
        state = state_for_study()
        phase = state['forward_phases'][STAGE]
        if phase['status']!='independent_not_admitted':
            raise ValueError('A failing fixed independent cohort is required for this closure')
        result = read_json(verify(phase['terminal_result']))
        protocol = read_json(verify(phase['protocol']))
        if result['admitted'] or result['complete_source_BO3']!=protocol['blind_sources']:
            raise ValueError('Cannot archive an admitted or incomplete cohort')
        diagnosis = read_json(verify(protocol['paired_diagnosis']))['summaries']
        counts = result['path_counts']
        attempts = [read_json(verify(r['attempt']))[0] for r in phase['runs']]
        hours = sum(r['counted_execution_seconds'] for r in attempts)/3600
        spend = state['budget_used']['new_workspace_artifacts_gib']-phase['initial_budget']['new_workspace_artifacts_gib']
        roots = result['roots_by_status']
        n = result['complete_source_BO3']
        failed = [key for key, value in result['gates'].items() if not value]
        table = []
        columns = ('promoted_different_counter_after_KO', 'original_front_KO_only_after_redirect',
                   'original_front_KO_with_same_counter', 'reserve_line_cost_not_restored')
        for key, label in (('added','原招零奖、改贴后拿奖'),('exact_tie','两臂拿奖张数持平')):
            row = diagnosis[key]
            flags = ' | '.join(str(row['path_flags'][k]) for k in columns)
            table.append(f'| {label} | {row["pairs"]} | {row["source_BO3"]} | {flags} |')
        report = STUDY/'INDEPENDENT_READOUT.md'
        with report.open('x', encoding='utf-8') as handle:
            handle.write('\n'.join([
                '# 选择新前排时避开已付足费用的反杀',
                '',
                '| 旧重放组 | 配对世界 | 源 BO3 | 原前排被击倒后上来不同反击手 | 改贴后才反杀我方原前排 | 其中同一反击手 | 原后排接续确实缺那种能量 |',
                '| --- | ---: | ---: | ---: | ---: | ---: | ---: |',
                *table,
                '',
                '上述路径指标可以重叠，派生世界按源 BO3 归组。原后排接续缺能是我方后一回合的结果。持平对照按根和评分批次抽样，不能充作完整面板的频率估计。',
                '',
                '选择新前排时，如果对手现前排已付足的一击能击倒原选择，才转投可存活、已付足的牌面输出至少相同、且奖赏价值不更高的合法后排。可见威胁以牌面伤害和能量费用计算。',
                f'独立复验 {n:,} 场新 BO3，16 个对手席位格各 {n//16} 场。{result["changed_sources"]} 场实际改招，共 {roots["changed"]} 次。原适用范围 {roots["changed"]+roots["unchanged"]} 次，所有选新前排提示 {roots["promotions"]} 次。',
                '',
                f'- 实际改招终局差 {delta(result["actual_change_terminal_delta"])}。',
                f'- 全部适用换位局面终局差 {delta(result["all_opportunities_terminal_delta"])}。',
                f'- 全部选新前排提示终局差 {delta(result["all_promotions_terminal_delta"])}。',
                f'- {result["complete_pairs"]}/{result["scheduled_world_pairs"]} 对完成双臂终局。{result["confirmed_native_new_active_pairs"]} 对原生确认两臂各选定预设的新前排。',
                f'- 新前排在对手回应窗口内被击倒的配对世界为原招 {counts.get("base_promoted_KO_in_reply",0)}、改招 {counts.get("candidate_promoted_KO_in_reply",0)}。我方接着打出攻击分别为 {counts.get("base_first_upcoming_own_attack",0)} 和 {counts.get("candidate_first_upcoming_own_attack",0)}。',
                f'- 对手下一回合拿奖的配对世界为原招 {counts.get("base_opponent_prize",0)}、改招 {counts.get("candidate_opponent_prize",0)}。稳健正来源 {result["robust_sources"]} 场。',
                '',
                f'终局按完整源 BO3 分层重抽并计入截断。研究窗口后沿用同一冻结规则续打。结果衡量单局模拟终局，训练更新与正式 BO3 均为零。',
                f'本轮 {len(attempts)} 个受控 CPU 作业累计 {hours:.3f} 墙钟小时，新增工作区归档约 {spend:.3f} GiB。',
            ])+'\n')
        dest = STUDY/'STAGE_DECISION.json'
        diagnosis_note = STUDY/'DIAGNOSIS.md'
        atomic_json(dest, {'at':utcnow(),'classification':'no_independent_admission','protocol':phase['protocol'],
                           'diagnostic':protocol['paired_diagnosis'],'independent_result':phase['terminal_result'],
                           'diagnosis_note':ref(diagnosis_note),
                           'readout':ref(report),'failed_gates':failed,'runs':phase['runs'],
                           'registered_CPU_job_hours':hours,'artifact_delta_GiB':spend,'formal_BO3':0,'training_updates':0})
        phase['decision'] = ref(dest)
        state['budget_used']['new_workspace_artifacts_gib'] += (report.stat().st_size+dest.stat().st_size+
                                                               diagnosis_note.stat().st_size)/GIB
        publish(state,phase,'archived_no_admission','Archive the single public own-front hypothesis at the frozen gate.')
        print(phase['decision'],failed,flush=True)


if __name__=='__main__':
    archive()
