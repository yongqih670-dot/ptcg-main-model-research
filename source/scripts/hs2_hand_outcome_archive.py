"""Seal the separately measured forecast and native action-ranking results."""
import gzip
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json, read_json, utcnow
from scripts.hs2_hand_outcome_control import publish
from scripts.hs2_hand_outcome_data import STAGE, STUDY
from scripts.hs4_register import AUTONOMY, ref, verify
from scripts.looking_prior_control import GIB, LOCK, state_for_study


def signed_metric(value):
    low,high=value['95_interval']
    return f'{value["point"]:+.5f} [{low:+.5f}, {high:+.5f}]'


def sort_effect(value):
    if value is None:
        return '不可判定'
    low,high=value['censoring_inclusive_95']
    return f'{100*value["point"]:+.2f} [{100*low:+.2f}, {100*high:+.2f}]'


def archive(final):
    if final:
        from scripts.hs2_hand_outcome_revealed_control import STAGE as stage, STUDY as study, publish as output
    else:
        stage,study,output=STAGE,STUDY,publish
    with exclusive(LOCK):
        state=state_for_study()
        phase=state['forward_phases'][stage]
        if phase['status'] in ('archived','archived_preliminary'):
            print(phase['decision'],flush=True)
            return
        if phase['status']!='sorting_complete_reported':
            raise ValueError('Both scientific reports must be present and verified before closure')
        prediction=read_json(verify(phase['prediction_report']))
        ranking=read_json(verify(phase['sorting_report']))
        endpoints=read_json(verify(phase['endpoints']))
        axis=ref(STUDY/'ACTOR_AXIS_FIXTURE.json')
        verify(axis)
        budget=state['budget_used']
        initial=phase['initial_budget']
        previous=state['forward_phases'][STAGE] if final else None
        registered=phase['runs'] if previous is None else [*previous['runs'],*phase['runs']]
        walls=sum(read_json(verify(r['attempt']))[0]['wall_seconds'] for r in registered)
        local_walls=sum(read_json(verify(r['attempt']))[0]['wall_seconds'] for r in phase['runs'])
        objects=budget['new_workspace_artifacts_gib']-initial['new_workspace_artifacts_gib']
        f0=ranking['comparison_counts'].get('factual',{})
        f1=ranking['comparison_counts'].get('compatible_alternate',{})
        joint=ranking['comparison_counts'].get('two_hands',{})
        lines=[
            '# HS2 当前手牌对小局胜负预测和动作排序的影响'+('' if final else '（预备对照）'),
            '',
            f'训练各臂共用 {endpoints["training_BO3_each_arm"]:,} 场历史 BO3 和 {endpoints["training_frames_each_arm"]:,} 帧，冻结原 HS2 状态编码器。公开与真牌各训练两枚配对种子，每枚各完成 {endpoints["paired_seeds"][0]["updates_per_arm"]} 次更新。',
            f'主留出来自 11 月 13–15 日官方原件中事先排除 HS1、HS2 及既有重点审计来源后的独立余集。{prediction["complete_scored_BO3"]} 场完整 BO3，{prediction["frames"]:,} 帧。按完整来源等权，分日聚类重抽。留出的平局帧有 {prediction["label_counts_loss_draw_win"].get("1",0)} 帧。真实平局与两席视角另用技术夹具核验。',
            '',
            '## A　小局胜负预测',
            '',
            '| 模型 | 三类 Brier | Log loss | 准确率 | 胜率 ECE |',
            '| --- | ---: | ---: | ---: | ---: |',
        ]
        if final:
            known=mismatch=0
            with gzip.open(verify(prediction['raw_paired_frames']),'rt',encoding='utf-8') as reader:
                for line in reader:
                    for frame in json.loads(line)['frames']:
                        known+=bool(frame['public_revealed_count'])
                        mismatch+=bool(frame['public_revealed_mismatch'])
            preliminary=read_json(verify(previous['prediction_report']))
            lines[2:2]=[
                f'两组共同输入公开日志可追踪的对手当前手牌身份。{known:,}/{prediction["frames"]:,} 帧含这类信息，{mismatch} 帧的追踪身份与事后真值核验有差异。事后真值未用于修正公开输入或筛样。',
                f'初次两组仅共享原 HS2 状态编码，独立 Brier 差 {signed_metric(preliminary["primary_Brier_gain"])}。该附属结果保留在另一批来源上，现按共同公开已知牌输入的复验作主结论。',
                '',
            ]
        for arm,title in (('frozen_HS2','原冻结 HS2'),('off','等额重训，无牌'),('truth','等额重训，当前真牌')):
            item=prediction['metrics'][arm]
            lines.append(f'| {title} | {item["Brier"]:.5f} | {item["log_loss"]:.5f} | {100*item["accuracy"]:.2f}% | {item["win_ECE_10_bins"]:.5f} |')
        lines+=['',
                f'真牌的 Brier 改善为 {signed_metric(prediction["primary_Brier_gain"])}，相对降幅 {100*prediction["relative_Brier_decrease"]:.2f}%。',
                f'Log loss 改善为 {signed_metric(prediction["secondary_log_loss_gain"])}。改善按无牌减真牌计算，方括号为 95% 区间。预注册最小有用 Brier 差为 {prediction["useful_Brier"]:.3f}。',
                '',
                '## B　小规模动作排序',
                '',
                f'{ranking["fixed_balanced_BO3_sources"]} 场新生成完整 BO3，八名冻结对手、两席各四场。只比较同一张基本能量贴给不同合法目标。先按公开信息定候选，再用单步分支的状态胜负头打分；独立采样的原生终局负责裁判。',
                *(['公开已知牌校正于初次排序结果揭晓前登记。校正后的两组只重算选招分数，逐场复核并共用最初锁定的候选、世界种子与独立终局裁判。'] if final else []),
                '',
                '| 当前手牌条件 | 可评分根 | 真牌与无牌改选数 | 真牌相对无牌 | 真牌相对原首选 | 无牌相对原首选 |',
                '| --- | ---: | ---: | ---: | ---: | ---: |']
        for part,title,counts in (('factual','实际手牌',f0),('compatible_alternate','另一手相容牌',f1)):
            values=ranking['conditional_terminal_deltas'].get(part,{})
            effects=[sort_effect(values.get(key)) for key in ('truth_minus_off','truth_minus_original','off_minus_original')]
            lines.append(f'| {title} | {counts.get("roots",0)} | {counts.get("off_truth_disagreements",0)} | '+' | '.join(effects)+' |')
        lines+=['',
                '差值为相对小局模拟终局得分的百分点，区间计入截断，按完整源 BO3 在对手和席位内重抽。',
                f'事实手牌下，真牌臂正确／错误为 {f0.get("truth_right",0)}／{f0.get("truth_wrong",0)}，无牌臂为 {f0.get("off_right",0)}／{f0.get("off_wrong",0)}。动作参考方向不确定 {f0.get("uncertain",0)} 根。',
                f'两手均可评分 {joint.get("scored",0)} 根，真牌模型排序翻转 {joint.get("truth_ranking_flips",0)} 根，独立终局支持真实反转 {joint.get("independently_supported_flips",0)} 根。',
                '',
                f'本阶段新增归档约 {objects:.3f} GiB，受控 CPU 作业 {local_walls/3600:.3f} 墙钟小时。计入预备阶段共 {walls/3600:.3f} 小时。主留出与排序来源互斥，正式整场强度评测为零。']
        report=study/'FINAL_REPORT.md'
        with report.open('x',encoding='utf-8') as file:
            file.write('\n'.join(lines)+'\n')
        path=study/'FINAL_DECISION.json'
        atomic_json(path,{'at':utcnow(),'classification':'both_independent_studies_reported' if final else 'preliminary_original_public_encoder',
           'preliminary_decision':previous.get('decision') if previous else None,'protocol':phase['protocol'],
           'inventory':phase['inventory'],'paired_endpoints':phase['endpoints'],'forecast':phase['prediction_report'],
           'native_sorting':phase['sorting_report'],'actor_axis_fixture':axis,'report':ref(report),
           'engineering_recovery':{k:phase[k] for k in ('fixture_correction','readout_correction','readout_json_correction') if k in phase},
           'registered_runs':registered,'budget_at_open':initial,'CPU_job_wall_seconds':walls,
           'stage_CPU_job_wall_seconds':local_walls,
           'workspace_artifacts_GiB_before_report':objects,'formal_BO3':0})
        phase['decision']=ref(path)
        budget['new_workspace_artifacts_gib']+=(path.stat().st_size+report.stat().st_size+
                                               (0 if final else verify(axis).stat().st_size))/GIB
        output(state,phase,'archived' if final else 'archived_preliminary',
               'Forecast and ranking results sealed; the shared public revealed-card repeat is primary.')
        if final:
            with (AUTONOMY/'CURRENT_GOAL.md').open('a',encoding='utf-8') as file:
                file.write('\n\n### HS2 当前手牌的小局胜负预测与动作排序\n\n'
                       f'{prediction["complete_scored_BO3"]} 场独立官方留出中，当前真牌 Brier 改善 '
                       f'{signed_metric(prediction["primary_Brier_gain"])}。'
                       f'另以 {ranking["fixed_balanced_BO3_sources"]} 场独立原生来源复验贴能排序，'
                       f'事实手牌可评分 {f0.get("roots",0)} 根。两项均已归档。'
                       '见 [研究报告](activations/HS2-current-hand-revealed-20261206/FINAL_REPORT.md) '
                       '与 [终态记录](activations/HS2-current-hand-revealed-20261206/FINAL_DECISION.json)。\n')
        print(phase['decision'],ref(report),flush=True)


if __name__=='__main__':
    archive('--primary' in sys.argv)
