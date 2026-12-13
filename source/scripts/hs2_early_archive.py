"""Verify sealed early-HS2 outputs and archive descriptive score movements."""
from collections import Counter, defaultdict
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json, utcnow
from scripts.hs2_early_control import AUTONOMY, LOCK, STAGE, STUDY, book, publish, state_for_study
from scripts.hs2_early_experiment import collect, load
from scripts.hs4_register import ref, verify


def movement(start, end):
    shifts = [b - a for a, b in zip(start, end, strict=True)]
    return {'action_score_shift': shifts, 'common_average_shift': sum(shifts)/2,
            'margin_shift_action0_minus_action1': shifts[0]-shifts[1],
            'both_scores_move_same_direction': shifts[0]*shifts[1] > 0}


def terminal_absolute_scores(banks, expected):
    scores = []
    for i in range(2):
        values = [w['arms'][str(i)]['terminal'] for w in banks]
        total = sum(v for v in values if v is not None)
        missing = expected-sum(v is not None for v in values)
        scores.append({'point_censor_neutral': (total+missing/2)/expected,
                       'censor_bounds': [total/expected, (total+missing)/expected]})
    return scores


def case_movements(final, confirmed, extension):
    output = []
    for row in final['roots']:
        token = row['source_id']
        per_hand = []
        scores = row['model_score_changes']
        model = movement(*scores['condition_scores']) if scores else None
        banks = [r['banks'] for r in (confirmed.get(token), extension.get(token)) if r and r['status'] == 'scored']
        expected = row['expected_confirmation_pairs_per_hand']
        if expected:
            for i in range(2):
                world = [w for batch in banks for w in batch[i]]
                per_hand.append(terminal_absolute_scores(world, expected))
        judge = None
        if per_hand:
            vectors = [[s['point_censor_neutral'] for s in hand] for hand in per_hand]
            delta = [v[0]-v[1] for v in vectors]
            if any(abs(a-b) > 1e-10 for a, b in zip(delta, row['hand_delta_action0_minus1_censor_neutral'], strict=True)):
                raise ValueError(f'Sealed confirmation and absolute-score audit differ for {token}')
            judge = movement(*vectors)
        output.append({'source_id': token, 'root_step': row['root']['step'],
                       'cards_in_score_order': row['candidate_card_ids_in_score_order'],
                       'independent_confirmation_absolute_scores': per_hand,
                       'independent_confirmation_movement': judge, 'HS2_state_utility_movement': model,
                       'paired_confirmed_action_margin_bounds': row['hand_delta_exact_conservative_intervals'],
                       'confirmed_practical_reversal': row['reference_verified_practical_reversal'],
                       'confirmed_small_interaction': row['small_hand_action_interaction_certified'],
                       'reversal_unresolved': row['reference_unresolved_practical_reversal']})
    return output


def point_interval(row):
    if row['point'] is None:
        return '无改选样本'
    lo, hi = row['CI95_with_censor']
    return f"{100*row['point']:+.2f} [{100*lo:+.2f}, {100*hi:+.2f}]"


def archive():
    with exclusive(LOCK):
        state = state_for_study()
        phase = state['forward_phases'][STAGE]
        if phase['status'] != 'archived':
            raise ValueError('The primary experiment must reach its fixed terminal state first')
        if 'movement' in phase or 'report' in phase:
            raise ValueError('The supplementary audit is already archived')
        final = load(phase, 'result')
        early = load(phase, 'decomposition')['exploratory_menu_and_realized_action_breakdown']
        plan = load(phase, 'action_binding')
        for r in plan['runtime']:
            verify(r)
        confirmed, extension = (collect(phase, k) for k in ('confirm', 'extension'))
        rows = case_movements(final, confirmed, extension)
        counts = {}
        for k in ('independent_confirmation_movement', 'HS2_state_utility_movement'):
            vals = [r[k] for r in rows if r[k] is not None]
            counts[k] = {'roots': len(vals), 'same_direction_descriptive': sum(v['both_scores_move_same_direction'] for v in vals),
                         'opposite_direction_descriptive': sum(v['action_score_shift'][0]*v['action_score_shift'][1] < 0 for v in vals),
                         'mean_absolute_common_shift': sum(abs(v['common_average_shift']) for v in vals)/len(vals),
                         'mean_absolute_margin_shift': sum(abs(v['margin_shift_action0_minus_action1']) for v in vals)/len(vals)}
        strata = defaultdict(Counter)
        for r in final['roots']:
            t = r['original_source']['task']
            p = r['policy']['current_hand_minus_public']
            strata[t['opponent'], t['seat']].update(roots=1, changed=p['differs_in_either_hand'],
                roots_four_cells=r['both_hands_both_action_cells_finish'], verified=r['reference_verified_practical_reversal'],
                unresolved=r['reference_unresolved_practical_reversal'])
        movement_file = STUDY/'SCORE_MOVEMENT_AUDIT.json'
        report_file = STUDY/'FINAL_REPORT.md'
        if movement_file.exists() or report_file.exists():
            raise ValueError('The supplementary audit files already exist')
        atomic_json(movement_file, {'at': utcnow(), 'primary_binding': phase['result'],
            'method': 'Descriptive movements between the two naturally sampled hands. Absolute terminal scores use independent confirmation only. Missing outcomes are centered at 0.5 and their [0,1] bounds are carried per score. Directional sample movements have no additional significance threshold. Only the primary root confidence bounds certify practical reversal.',
            'movement_counts': counts, 'panel_seat_coverage': [{'opponent': k[0], 'seat': k[1], **v}
                                                              for k, v in sorted(strata.items())], 'roots': rows})

        freq = final['root_frequencies']
        n = final['sampled_root_count']
        def count(key):
            return freq[key]['count']
        all_early = early['all_early']
        lines = [
            '# HS2 早期两手牌、两动作原生反事实复验', '',
            f"900 场旧回放的 {all_early['frames']:,} 个早期预测帧均通过观察哈希校验。真手牌让三类 Brier 降低 {all_early['Brier_gain']:.6f}，95% 区间 [{all_early['95_exploratory'][0]:.6f}, {all_early['95_exploratory'][1]:.6f}]。主菜单和选牌入手贡献 {100*early['main']['fraction_all_early_Brier_gain']:.1f}% 和 {100*early['to_hand']['fraction_all_early_Brier_gain']:.1f}%。",
            '', f"新生成 {final['whole_BO3']} 场完整 BO3，覆盖八对手与两席。其中 {final['eligible_BO3']} 场有多龙奇二选一，合计 {final['eligible_decisions_in_whole_census']} 次。只比较选一张已经看到的牌入手，按源抽取 {n} 个局面。每个局面使用两手从同一可行库存自然抽样的不同当前手牌。后续抽牌未知。",
            '', f"两手两招四格均至少完成一次终局的局面 {count('both_hands_both_action_cells_finish')}/{n}。两手都至少完成一对同世界续打的局面 {count('both_hands_have_completed_pairs')}/{n}，两手的方向都能独立判定的局面 {count('both_directions_practically_resolved')}/{n}。确认完成 {final['terminal_complete_confirmation_pairs']:,}/{final['terminal_scheduled_confirmation_pairs']:,} 对。",
            '', f"确认实用翻转 {count('reference_verified_practical_reversal')} 个。排除两边各超过 5 个百分点的实用翻转 {count('reference_practical_reversal_excluded')} 个，其中手牌造成的动作收益差变化可界定在 10 个百分点以内的局面 {count('small_hand_action_interaction_certified')} 个。还有 {count('reference_unresolved_practical_reversal')} 个局面无法判断实用翻转。",
            '', f"HS2 随手牌改首选 {count('model_reversal')} 个局面，对终局确认翻转捕获 {count('model_captured_verified_reversal')} 个、漏掉 {count('model_missed_verified_reversal')} 个。其提出的翻转有 {count('model_verified_wrong_reversal')} 个与独立终局证据不符。",
            '', '| 对照 | 改选局面 | 改选手牌条件 | 全部局面终局差 | 改选手牌条件终局差 |',
            '|---|---:|---:|---:|---:|',
        ]
        for key, label in (('current_hand_minus_public', '读手 HS2 对公开 HS2'), ('current_hand_minus_A', '读手 HS2 对冻结 A'),
                           ('public_minus_A', '公开 HS2 对冻结 A')):
            row = final['policy_comparisons'][key]
            lines.append(f"| {label} | {row['changed_roots']}/{n} | {row['changed_hand_conditions']}/{2*n} | {point_interval(row['all_eligible_root_scores'])} | {point_interval(row['changed_hand_condition_scores'])} |")
        lines.extend(['', '收益单位为小局终局得分百分点，平局计半分。区间按完整源 BO3 分层，并纳入截断上下界。前段续打使用冻结 A 与冻结对手，之后两臂均使用同一规则策略。',
                      '', f"确认阶段有 {counts['independent_confirmation_movement']['same_direction_descriptive']} 个局面两招的样本终局得分随手牌同向变化。逐局的共同得分变化、相对优势变化与确认区间见 [得分变化审计](SCORE_MOVEMENT_AUDIT.json)。样本同向移动只作描述。",
                      '', f"消耗 {final['actual_cost_through_result']['cpu_job_wall_hours']:.2f} CPU 作业墙钟小时。冻结模型未训练，本轮无正式强度 BO3。",
                      '', '[预注册](ACTION_PREREGISTRATION.json) · [旧预测分解](EARLY_WDL_DECOMPOSITION.json) · [终局主结果及可复查原始回执](FINAL_RESULT.json)', ''])
        report_file.write_text('\n'.join(lines), encoding='utf-8')
        phase.update(movement=ref(movement_file), report=ref(report_file), decision=phase['result'])
        index = AUTONOMY/'CURRENT_GOAL.md'
        short_path = STUDY.relative_to(AUTONOMY).as_posix()
        with index.open('a', encoding='utf-8') as handle:
            handle.write(f"\n\n### HS2 早期两手牌、两动作反事实复验\n\n128 场新的完整 BO3 中抽取 {n} 个多龙奇二选一局面。确认 {count('reference_verified_practical_reversal')} 个实用翻转，{count('reference_unresolved_practical_reversal')} 个仍未决。详见 [复验报告]({short_path}/FINAL_REPORT.md)、[原始回执与主结果]({short_path}/FINAL_RESULT.json) 和 [得分变化审计]({short_path}/SCORE_MOVEMENT_AUDIT.json)。\n")
        book(state, movement_file, report_file)
        publish(state, phase, 'archived', 'Early HS2 experiment and descriptive movement audit are sealed')
        print(phase['report'], phase['movement'])


if __name__ == '__main__':
    archive()
