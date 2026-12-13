"""Archive both independently requested late-state results and actual use."""
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json, read_json, utcnow
from scripts.hs2_late_control import STAGE, STUDY, publish
from scripts.hs4_register import AUTONOMY, ref, verify
from scripts.looking_prior_control import GIB, LOCK, state_for_study


def brier_effect(row):
    point=row['paired_Brier_gain']
    lower,upper=row['paired_Brier_95']
    return f'{point:+.5f} [{lower:+.5f}, {upper:+.5f}]'


def score_effect(row):
    if row is None:
        return '无实际改选可估'
    point=100*row['paired_score_difference']
    lower,upper=(100*x for x in row['censoring_inclusive_95'])
    return f'{point:+.2f} [{lower:+.2f}, {upper:+.2f}]'


def run():
    with exclusive(LOCK):
        state=state_for_study()
        phase=state['forward_phases'][STAGE]
        if phase['status']!='actions_reported':
            raise ValueError('Both late forecast and native ranking reports are required before archival')
        forecast=read_json(verify(phase['forecast']))
        action=read_json(verify(phase['action_readout']))
        protocol=read_json(verify(phase['protocol']))
        native=read_json(verify(phase['action_binding']))
        p=forecast['prespecified_strata']
        sessions=[read_json(verify(row['attempt']))[0] for row in phase['runs']]
        hours=sum(r['wall_seconds'] for r in sessions)/3600
        disk=state['budget_used']['new_workspace_artifacts_gib']-phase['initial_budget']['new_workspace_artifacts_gib']
        c=forecast['late_minus_nonlate']
        contrast=f'{c["late_minus_nonlate_Brier_gain"]:+.5f} [{c["95_interval"][0]:+.5f}, {c["95_interval"][1]:+.5f}]'
        document=['# HS2 当前手牌的晚期定向复验', '',
                  f'冻结同一公开组、真牌组和公开日志的已知手牌追踪。主事实留出 {forecast["admitted_factual_BO3"]} 场完整官方 BO3，按整场和来源日期配对重抽。动作另用 {action["complete_BO3"]} 场原版 A 的正式引擎回放作来源，八个对手两席平衡。两个来源池及全部旧学习和检验来源已按轨迹指纹隔离。',
                  '',
                  '## A　事实小局胜负预测',
                  '',
                  '| 预定组 | 源 BO3 | 评分帧 | 无牌 Brier | 真牌 Brier | 配对改善及 95% 区间 |',
                  '| --- | ---: | ---: | ---: | ---: | ---: |']
        for key,title in (('late_11_plus','第 11 回合起'),('nonlate_1_to_10','第 1–10 回合'),
                          ('late_and_unknown_6_plus','第 11 回合起，未识别 6 张以上')):
            row=p[key]
            document.append(f'| {title} | {row["complete_source_BO3"]} | {row["physical_frames"]} | '
                            f'{row["off_Brier"]:.5f} | {row["truth_Brier"]:.5f} | {brier_effect(row)} |')
        document+=['',
                   f'晚期减非晚期的 Brier 改善差为 {contrast}。预先登记的绝对实用效应边界为 ±{protocol["forecast_practical_Brier_gain"]:.3f}。',
                   f'晚期权重占全部完整来源权重的 {100*p["late_11_plus"]["fraction_of_whole_BO3_weight"]:.2f}%。两次历史预测留出从样本和阈值选择中隔离，已归档的晚期结果只用来制定假设和估计精度。',
                   '',
                   '## B　原生 Boss’s Orders 目标排序',
                   '',
                   '同一次 Boss’s Orders 选定目标。候选为冻结 A 原选、以及按公开 HP、奖赏价值、原生选单顺序固定的另一个合法目标。动作后的一步叶子保留同一行动者和对手同一手牌。每组选择预算相同，候选终局用独立的两个 12 世界评分批次。未重建的根依预注册回退到 A，并保存最坏情形区间。',
                   '',
                   '| 事实手牌条件 | 真牌 vs 无牌，全部合格 | 真牌 vs 无牌，实际改选 | 真牌 vs A，全部合格 | 无牌 vs A，全部合格 |',
                   '| --- | ---: | ---: | ---: | ---: |']
        for key,title in (('late','第 11 回合起'),('nonlate','第 1–10 回合')):
            row=action['estimates'][key]['factual']
            vals=(row['truth_minus_off']['eligible'],row['truth_minus_off']['changed'],
                  row['truth_minus_A']['eligible'],row['off_minus_A']['eligible'])
            document.append(f'| {title} | '+' | '.join(score_effect(v) for v in vals)+' |')
        document+=['','终局分数以百分点表示。方括号为 95% 区间，计入模拟截断，聚类单位为完整来源 BO3。','']
        for g,title in (('late','晚期'),('nonlate','非晚期')):
            row=action['coverage_and_choices'][g]
            a,b,c=row['population'],row['factual'],row['reversal']
            document.append(f'{title} {a["eligible_sources"]} 场触发，{a["eligible_roots"]} 个合格根。'
                 f'有 {b.get("covered",0)}/{b.get("enrolled",0)} 根可为两组评分，'
                 f'真牌和无牌改选 {b.get("truth_off_changes",0)} 根。'
                 f'独立终局确认 {b.get("terminal_completed",0)}/{b.get("terminal_scheduled",0)} 对。'
                 f'两手相容牌均可评分 {c.get("two_compatible_hands",0)} 根，模型翻转 {c.get("model_flip",0)} 根，'
                 f'独立确认最佳候选翻转 {c.get("independent_reference_flip",0)} 根。')
        document+=['',f'受控 CPU 作业 {len(sessions)} 个，累计 {hours:.3f} 墙钟小时，新增归档约 {disk:.3f} GiB。正式强度赛和训练更新均为零。']
        report=STUDY/'FINAL_REPORT.md'
        with report.open('x',encoding='utf-8') as handle:
            handle.write('\n'.join(document)+'\n')
        dest=STUDY/'FINAL_DECISION.json'
        atomic_json(dest,{'at':utcnow(),'forecast_protocol':phase['protocol'],'action_protocol':phase['action_binding'],
           'old_mapping_protocol':phase['mapping_binding'],'forecast':phase['forecast'],'action':phase['action_readout'],
           'tactical_decision':action['decision'],'report':ref(report),'runs':phase['runs'],
           'CPU_wall_hours':hours,'new_workspace_gib':disk,'training_updates':0,'formal_strength_BO3':0})
        phase['decision']=ref(dest)
        state['budget_used']['new_workspace_artifacts_gib']+=(dest.stat().st_size+report.stat().st_size)/GIB
        publish(state,phase,'archived','Both pre-registered late-state comparisons are archived')
        with (AUTONOMY/'CURRENT_GOAL.md').open('a',encoding='utf-8') as file:
            file.write('\n\n### HS2 晚期当前手牌定向复验\n\n'
               f'新官方事实留出 {forecast["admitted_factual_BO3"]} 场的晚期 Brier 差 '
               f'{brier_effect(p["late_11_plus"])}，非晚期为 {brier_effect(p["nonlate_1_to_10"])}。'
               f'另一批 {action["complete_BO3"]} 场冻结 A 来源验证 Boss’s Orders 目标排序。'
               '见 [定向复验](activations/HS2-late-current-hand-20261206/FINAL_REPORT.md) 与 '
               '[归档](activations/HS2-late-current-hand-20261206/FINAL_DECISION.json)。\n')
        print(phase['decision'],action['decision'],hours,flush=True)


if __name__=='__main__':
    run()
