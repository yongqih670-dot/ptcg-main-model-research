"""Seal the complete causal diagnosis and independent selection result."""
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json,read_json,utcnow
from scripts.hs4_attack_follow_control import FOLLOW,load,publish
from scripts.hs4_register import AUTONOMY,ref,verify
from scripts.hs4_value_control import LOCK

NAMES={'finish_prizes':'本次击倒预计拿完剩余奖赏',
       'avoid_ready_promotion':'预计拿完奖赏，或对手没有按公开能量与牌面伤害筛出的反击后排',
       'guard_prize_race':'预计拿完奖赏，或己方不会被眼前奖赏交换终结且有应对条件'}


def number(value,multiplier=100):
    return '—' if value is None else f'{value*multiplier:+.2f}'.replace('-','−')


def interval(values):
    return '—' if not values else ' 至 '.join(number(v) for v in values)


def contrast_table(dev,validation):
    labels={'diagonal_discrepancy':'旧回应减规则回应的攻击收益差',
        'promotion_factor':'只切换强制换前排',
        'response_factor':'只切换其余早期对手行动',
        'promotion_response_interaction':'换前排与其余回应的交互',
        'own_next_A_effect_after_rule':'规则回应下恢复 A 的下一回合',
        'own_next_A_effect_after_old':'旧回应下恢复 A 的下一回合'}
    lines=['| 干预 | 开发估计（95% 区间，百分点） | 独立估计（95% 区间，百分点） |','| --- | ---: | ---: |']
    for key,label in labels.items():
        a=dev['terminal_contrasts'][key]; b=validation['mechanism']['terminal_contrasts'][key]
        lines.append(f'| {label} | {number(a["point"])}（{interval(a["CI95"])}） | {number(b["point"])}（{interval(b["CI95"])}） |')
    return lines


def main():
    start=time.monotonic()
    with exclusive(LOCK):
        state,phase=load()
        if phase['status'] not in ('independent_not_admitted','formal_archived'):
            raise ValueError('Only a sealed terminal experiment can close')
        dev=read_json(verify(phase['development'])); val=read_json(verify(phase['independent_result']))
        census=read_json(verify(phase['census'])); verify(phase['independent_protocol'])
        transition=ref(FOLLOW/'ROUTE_TRANSITION_MECHANISMS.json'); process=read_json(verify(transition))
        route=read_json(verify(phase['routes']))
        if process['protocol']!=phase['protocol'] or process['authoritative_routes']!=route['journal']:
            raise ValueError('Detailed action transitions do not belong to the exact causal route')
        result=val['changed_root_estimands']['mixed']; ci=val['changed_conservative_CI95']
        formal=read_json(verify(phase['formal_result'])) if phase.get('formal_result') else None
        used=state['budget_used']; old=phase['baseline_budget_used']
        used['cpu_job_wall_hours']+=process['CPU_seconds']/3600
        used['new_workspace_artifacts_gib']+=verify(transition).stat().st_size/2**30
        bill={key:used[key]-old[key] for key in ('cpu_job_wall_hours','gpu_job_wall_hours','executed_research_experiments','new_workspace_artifacts_gib')}
        disposition='独立检验未达到正式赛准入。策略权重和攻击规则保留原版，正式 BO3 为零。'
        if formal:
            disposition=f'正式加权 BO3 已完成。相对冻结 A 的差值为 {number(formal["weighted_gain"])} 个百分点，95% 区间 {interval(formal["CI95"])}。'
        lines=['# 冻结 A 攻击的后续交换与公开选招条件','',disposition,'',
            f'开发阶段对 {census["sources"]} 场既有来源复现原 Linux 终局及逐回合奖赏，世界级一致率为 {100*dev["original_parity_fraction"]:.2f}%。'
            f'独立阶段生成 {val["source_BO3"]} 场完整 BO3，检出 {val["paired_BO3"]} 个最终配对来源，完整轨迹重复 {val["new_duplicates"]}。'
            '独立来源和配对使用 Windows CABT。它在前置夹具中复现了短期奖赏变化，个别相同种子的终局与 Linux 不一致，因此开发归因用原 Linux，独立结果仅做平台内配对。','',
            *contrast_table(dev,val),'',
            '每个估计都比较同起点攻击相对原动作的终局差。换前排与其余回应使用完整的交叉对照，恢复己方下一回合时只更换这一段后续策略。共享初始随机流后，路线长度不同可使后续随机事件分叉。区间按完整来源 BO3 聚类。','',
            '## 奖赏交换和后续展开','',
            '| 环境 | 己方当回合多拿 | 对手下一回合多拿 | 己方随后回合变化 | 对手下一回合进主菜单已有攻击 | A 随后回合进主菜单已有攻击 |',
            '| --- | ---: | ---: | ---: | ---: | ---: |']
        for context,result_set in (('开发',dev),('独立',val['mechanism'])):
            for arm,judge in (('rule_rule_A','规则'),('old_old_A','旧回应')):
                t=result_set['tactical_deltas'][arm]
                prizes=[number(t[k]['point'],1) for k in ('A/current_prize','opponent/next_prize','A/following_prize')]
                attacks=[number(t[k]['point']) for k in ('opponent/legal_attack_at_entry','A/legal_attack_at_entry')]
                lines.append(f'| {context}／{judge} | '+' | '.join(prizes+attacks)+' |')
        pstats=dev['first_forced_promotion_target']['attack']
        f=process['other_action_first_difference_families']
        lines+=['',
            f'开发世界中，两套回应都执行了可辨认的强制换前排 {pstats["both_have_forced_target"]} 次，其中 {pstats["different_forced_targets"]} 次选中了不同前排。'
            f' 在换前排固定为规则策略后，最常见的同菜单分歧是旧回应先用特性、规则回应先贴能，原动作路线上出现 {f["A"].get("ability vs attach",0)} 次，攻击路线上出现 {f["attack"].get("ability vs attach",0)} 次。'
            ' 具体行动序列和己方次回合的贴能、进化、检索和攻击计数见路线明细。']
        guard=val['guard']
        lines+=['','奖赏变化按张数计，主菜单合法攻击变化按百分点计。后者要求双方路线都到达该主菜单。','',
            '## 公开条件的独立检验','',
            f'本轮检验的唯一公开条件为「{NAMES[guard]}」。命中 {val["changed_sources"]} 个来源。选中局面的终局点估计为 {number(result["point"])} 个百分点，计入截断的 95% 区间为 {interval(ci)}。'
            f' 对所有触发局面，与始终攻击相比为 {number(val["all_trigger_estimands"]["guard_vs_always_attack"]["point"])} 个百分点，95% 区间 {interval(val["all_trigger_estimands"]["guard_vs_always_attack"]["CI95"])}。'
            f' 始终攻击相对冻结 A 的成对终局点估计为 {number(val["all_trigger_estimands"]["always_attack_vs_A"]["point"])} 个百分点，采用两套评估回应和冻结 A 的下一回合展开。'
            ' 它按牌面伤害和可见能量张数筛后排，颜色限制、效果、回合内检索和隐藏手牌无法由这个条件确认。','',
            '开发公开条件的支持量和双回应效果、同一合法菜单上的具体分歧、未晋级的完整门槛及可复现输入均在关联的机器可读报告。',
            '',f'本轮累计约 {bill["cpu_job_wall_hours"]*60:.1f} 分钟 CPU，GPU 为零。']
        out=FOLLOW/'ATTACK_FOLLOWUP.md'
        with out.open('x',encoding='utf-8',newline='\n') as handle:
            handle.write('\n'.join(lines)+'\n')
        target=FOLLOW/'FOLLOWUP_CLOSURE.json'
        keys=('authority','protocol','initial_protocol','windows_fixture','census','routes','budget','development',
              'development_attempt','local_engineering_fixture','independent_protocol','independent_budget','independent_attempt','independent_metrics',
              'independent_result','formal_result')
        evidence={key:phase[key] for key in keys if key in phase}
        evidence['detailed_route_transitions']=transition
        if phase.get('transport_resume'):
            evidence['transport_resume']=phase['transport_resume']
        for binding in evidence.values():
            verify(binding)
        atomic_json(target,{'at':utcnow(),'status':phase['status'],'report':ref(out),'evidence':evidence,'usage':bill,
            'official_BO3':formal['total_BO3'] if formal else 0,'optimizer_steps':0})
        with (AUTONOMY/'CURRENT_GOAL.md').open('a',encoding='utf-8',newline='\n') as handle:
            handle.write(f'\n\n### 2026-11-24 攻击后的换前排、奖赏交换与展开\n\n已完成原 Linux 配对归因和 {val["source_BO3"]} 场独立 BO3 来源。'
                f'固定公开条件命中 {val["changed_sources"]} 个配对，终局点估计 {number(result["point"])}，含截断区间 {interval(ci)}。{disposition}'
                '见 [完整报告](activations/HS4-hand-information-20261122/attack-followup-20261124/ATTACK_FOLLOWUP.md) 和 [封存收据](activations/HS4-hand-information-20261122/attack-followup-20261124/FOLLOWUP_CLOSURE.json)。\n')
        phase.update(status='closed_'+phase['status'],archive=ref(target),detailed_route_transitions=transition)
        publish(state,'CLOSED','Archive development and untouched independent evidence',start,[out,target])
        print(json.dumps({'archive':phase['archive'],'report':ref(out),'usage':bill}),flush=True)


if __name__=='__main__':
    main()
