"""Archive the actual disposition of the one sustained-attack hypothesis."""
import json
from collections import Counter, defaultdict
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json,read_json,utcnow
from scripts.hs4_attack_continuity_control import STUDY,load,publish
from scripts.hs4_attack_continuity_report import JUDGES,conditional_weights
from scripts.hs4_attack_follow_report import paired_boot,read_rows
from scripts.hs4_register import AUTONOMY,ref,verify
from scripts.hs4_value_control import LOCK

NAMES={'survive_ready':'原攻击者存活并可接着打','replacement_ready':'原攻击者或可上场的替补已具备攻击能量',
       'continuity_race':'接续可行且不会暴露最后的奖赏'}


def num(value,scale=100):
    return '—' if value is None else f'{value*scale:+.2f}'.replace('-','−')


def interval(values):
    return '—' if not values else ' 至 '.join(num(x) for x in values)


def rate(value):
    return '—' if value is None else f'{100*value:.2f}%'


def event_values(path, seat):
    first, reply, follow = path['prize_windows']
    own, opponent, next_own = first.get('A', 0), reply.get('opponent', 0), follow.get('A', 0)
    promotion = any(p['side']=='opponent' and p['offset']<=1 for p in path['promotions'])
    response_attacks = [a for a in path['attacks'][1] if a['side']==1-seat]
    response = any(a['effective'] for a in response_attacks)
    actions = path['own_action_counts'][2]
    return {
        'native_root_KO': path['root_target_KO'],
        'opponent_promoted': promotion,
        'opponent_effective_attack': response,
        'opponent_prize_after_promotion': (opponent>0) if promotion else None,
        'opponent_effective_attack_after_promotion': response if promotion else None,
        'A_root_prizes': own,
        'opponent_reply_prizes': opponent,
        'A_next_turn_prizes': next_own,
        'net_prizes_own_minus_opponent': own-opponent+next_own,
        'early_terminal': path['next_own_status']=='early_terminal',
        'A_next_turn_attach': bool(actions.get('attach')),
        'A_next_turn_retreat': bool(actions.get('retreat')),
        'A_next_turn_evolve': bool(actions.get('evolve')),
        'original_effective_attack': path['original_effective_attack'],
        'bench_replacement_effective_attack': path['replacement_from_root_bench'],
        'new_replacement_effective_attack': path['replacement_set_up_later'],
    }


def split_mechanisms(pairs,census,roster,stats):
    result={}
    weights=conditional_weights(census,pairs,roster)
    for judge in JUDGES:
        observations=[]; support=Counter()
        for row in pairs:
            values=defaultdict(list)
            for match in row['mechanics'].get(judge,()):
                support[match['status']]+=1
                if match['status']!='complete':
                    continue
                valid={}
                for arm in ('A','attack'):
                    path=match[arm]; support[arm+'/'+path['next_own_status']]+=1
                    if path['next_own_status']=='censored':
                        continue
                    valid[arm]=event_values(path,row['candidate_seat'])
                    for event,value in valid[arm].items():
                        values[arm+'/'+event].append(value)
                if len(valid)==2:
                    for event,a in valid['A'].items():
                        b=valid['attack'][event]
                        if a is not None and b is not None and not event.endswith('_after_promotion'):
                            values['attack_minus_A/'+event].append(float(b)-float(a))
            observations.append((row,values))
        labels=sorted({label for _,obs in observations for label in obs})
        result[judge]={'support':dict(support),'estimates':paired_boot(observations,weights,labels,stats)}
    return result


def main():
    began=time.monotonic()
    with exclusive(LOCK):
        state,phase=load()
        stop=phase['status']
        if stop not in ('development_negative','development_limited','blind_not_admitted','formal_infeasible','formal_archived'):
            raise ValueError('Expected a sealed terminal preregistered outcome')
        result=read_json(verify(phase['development'])) if phase.get('development') else None
        blind=read_json(verify(phase['blind_result'])) if phase.get('blind_result') else None
        formal=read_json(verify(phase['formal_result'])) if phase.get('formal_result') else None
        old=read_json(verify(phase['historical_check']))
        by=read_json(verify(phase['census_metrics']))
        cfg=read_json(verify(phase['protocol']))
        if stop=='development_negative' and (not result or result['admitted_guard'] is not None):
            raise ValueError('Development still admits a candidate')
        if result and result['fresh_blind_BO3_opened'] and not blind:
            raise ValueError('Blind evidence is missing')
        reasons={
            'development_negative':'开发未准入任何公开接续条件。冻结 A 保持原版，未启动全新盲验或正式 BO3。',
            'development_limited':'开发的覆盖或资源达到预注册限制。结果保留为证据不足，盲验与正式 BO3 均未启动。',
            'blind_not_admitted':'开发选出的条件在全新盲验未通过。冻结 A 保持原版，正式 BO3 为零。',
            'formal_infeasible':'已归档新盲验，完整 BO3 的影响范围、功效或预算未达到正式赛准入。',
            'formal_archived':'已完成冻结 A 对照，正式 BO3 终局与区间单列。'}
        lines=['# 击倒后能否接续进攻','',reasons[stop],'',
            f'旧档 {old["source_count"]} 个来源只用于开发诊断。A 真实跳过攻击的路线中，对手下回合拿奖率为 {100*old["labels"]["opponent_prize"]["fact_rate"]:.2f}%。旧训练回应和规则回应的历史估计分别为 {100*old["labels"]["opponent_prize"]["old_and_rule"]["old"]["mean"]:.2f}% 和 {100*old["labels"]["opponent_prize"]["old_and_rule"]["rule"]["mean"]:.2f}%。','',
            f'新开发共 {by["sources"]:,} 场完整 BO3，{by["trigger_BO3"]} 场触发，重复 {by["duplicates"]} 场。'
            '原动作和备选攻击从同一公开根、同一抽样世界开始，冻结 A 分别走完后续己方回合。机械标签和终局各使用独立随机流。']
        if phase.get('source_recovery'):
            source=read_json(verify(phase['source_metrics']))
            lines+=['',f'独立对手进程通信中断前已完成的 {source["original_accepted"]:,} 个排程全部保留。'
                     f'只按原排程补齐其余排程。原先的两条通信错误、后来额外发生的 {len(source["new_transport_failures"])} 条错误及原始支出均单独保留。'
                     '官方环境的游戏随机种子未暴露。']
        public_fixture=STUDY/'PUBLIC_ONLY_GUARD_FIXTURE.json'
        if public_fixture.is_file():
            proof=read_json(public_fixture)
            if not proof['passed'] or proof['protocol']!=phase['protocol']:
                raise ValueError('Public guard fixture differs from the frozen study')
            verify(proof['guard_runtime'])
            phase['public_guard_fixture']=ref(public_fixture)
            state['budget_used']['cpu_job_wall_hours']+=proof['cost_seconds']/3600
            state['budget_used']['new_workspace_artifacts_gib']+=public_fixture.stat().st_size/2**30
        if result:
            cal=result['calibration']; ck=cal['series_cluster_metrics']
            pc=lambda k:ck.get(k,{}).get('point')
            ci=ck.get('opp_prize/mean_bias',{}).get('CI95')
            pair_receipt=read_json(verify(phase['pairs_metrics']))
            roster=read_json(verify(cfg['source_roster']))
            comparison=split_mechanisms(read_rows(pair_receipt['journal']),read_rows(by['census']),roster,
                {'bootstrap':cfg['analysis']['bootstrap'],'seed':cfg['analysis']['bootstrap_seed']})
            mechanics_path=STUDY/'MECHANISMS_BY_RESPONSE.json'
            atomic_json(mechanics_path,{'at':utcnow(),'pairs':phase['pairs_metrics'],'census':phase['census_metrics'],
                'aggregation_runtime':ref(Path(__file__)),
                'scope':'Descriptive estimates from the preregistered mechanism stream, with source-level clustered intervals. '
                        'A promotion is an observed forced replacement. Conditional estimates after it compare descriptive subsets '
                        'and do not estimate a mediated causal effect. Net prizes are for the three-turn window, without conditioning on game length.',
                'responses':comparison})
            phase['mechanisms_by_response']=ref(mechanics_path)
            lines+=['','## 真实 A 路线的校准','',
                f'配对预测有 {cal["reproduced_factual_BO3"]} 个可用真实来源。新样本对手下回合拿奖率实测 {rate(pc("opp_prize/factual"))}，'
                f'旧训练回应 {rate(pc("opp_prize/old_prob"))}，规则回应 {rate(pc("opp_prize/rule_prob"))}。'
                f' 混合模拟为 {rate(pc("opp_prize/mean_prob"))}，偏差 {num(pc("opp_prize/mean_bias"))} 个百分点（95% 区间 {interval(ci)}）。'
                f' 预注册的绝对偏差门槛为 {100*cfg["analysis"]["max_absolute_factual_prize_probability_bias"]:.0f} 个百分点，'
                f'本轮{"通过" if cal["passed"] else "未通过"}。',
                f' 己方下回合实际发动攻击的真实／模拟率为 {rate(pc("A_attack_executed/factual"))}／{rate(pc("A_attack_executed/mean_prob"))}。'
                ' 机制里的真值只来自已经发生的 A 路线。其他动作效果均为配对模拟。','',
                '## 原攻击者、接替与奖赏','',
                '| 机械量 | A 原动作 | 强制一项合法攻击 |','| --- | ---: | ---: |']
            values=result['mechanics']['estimated']
            for key,label in (('root_target_KO','原目标击倒率'),('original_at_next_entry','原攻击者在己方次轮主菜单仍在场'),
                    ('next_own_entry_legal','己方次轮进主菜单即有合法攻击'),('next_own_attack_reached','己方次轮中到达合法攻击'),
                    ('next_own_attack_executed','己方次轮实际发动攻击'),('original_effective_attack','原攻击者在次轮有效攻击'),
                    ('replacement_effective_attack','接替者在次轮有效攻击'),('replacement_from_root_bench','根节点后排接替并有效攻击'),
                    ('replacement_set_up_later','根节点后新展开接替并有效攻击'),('prize_0','己方当回合拿奖（张）'),
                    ('prize_1','对方下一回合拿奖（张）'),('prize_2','己方下一回合拿奖（张）')):
                v=[num(values.get(arm+'/'+key,{}).get('point'),1 if key.startswith('prize') else 100) for arm in ('A','attack')]
                lines.append(f'| {label} | {v[0]} | {v[1]} |')
            lines+=['','率以百分数表示。提前终局和截断分别保留。原攻击者仍在场只在到达己方次轮时测量。','',
                    '## 两套回应的原生配对','',
                    '| 攻击相对结束回合 | 旧训练回应 | 规则回应 |','| --- | ---: | ---: |']
            for key,label in (('opponent_promoted','发生对手换前排（百分点）'),
                    ('opponent_effective_attack','对手下一回合有效反击（百分点）'),
                    ('opponent_reply_prizes','对手下一回合拿奖（张）'),
                    ('net_prizes_own_minus_opponent','三回合净拿奖（张）'),
                    ('A_next_turn_attach','己方下一回合贴能（百分点）'),
                    ('A_next_turn_evolve','己方下一回合进化（百分点）'),
                    ('A_next_turn_retreat','己方下一回合撤退（百分点）')):
                scale=1 if 'prizes' in key else 100
                values=[num(comparison[j]['estimates'].get('attack_minus_A/'+key,{}).get('point'),scale) for j in JUDGES]
                lines.append(f'| {label} | {values[0]} | {values[1]} |')
            lines+=['','按回应拆分的区间和换前排后的条件概率见 [机械分项](MECHANISMS_BY_RESPONSE.json)。换前排后的样本只用于描述。','',
                    '## 公开条件的选择折与审计折','',
                    '| 条件 | 折 | 改选来源数 | 对 A 局面终局差（百分点） | 旧训练／规则回应 | 对始终攻击 | 对旧条件 | 通过 |',
                    '| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |']
            for label,group in result['fold_comparisons'].items():
                for guard,entry in group.items():
                    ci=entry['conservative_changed_CI95']; point=entry['changed_root']['mixed']['point']
                    judge_points='／'.join(num(entry['changed_root'][j]['point']) for j in JUDGES)
                    lines.append(f'| {NAMES[guard]} | {label} | {entry["changed_sources"]} | {num(point)}（{interval(ci)}） | '
                                 f'{judge_points} | {num(entry["all_opportunities"]["vs_always"]["point"])} | '
                                 f'{num(entry["all_opportunities"]["vs_old"]["point"])} | {"是" if entry["passes"] else "否"} |')
            lines+=['','## 影响范围','',
                    '| 策略 | 至少改一次的源 BO3 | 改动的 A 决策／全部 A 决策 | 加权每百场改动场数 |',
                    '| --- | ---: | ---: | ---: |']
            for guard,change in result['source_level_exposure'].items():
                lines.append(f'| {NAMES.get(guard,guard)} | {change["source_BO3_changed"]} | '
                             f'{change["changed_decisions"]}／{change["total_A_decisions"]} | '
                             f'{num(change["weighted"]["BO3_any_change"]["point"])} |')
            lines+=['','全触发、改选和拒绝改选三组的原始统计分别保存在机器可读报告。作用于单局的模拟差值没有被换算成整场胜率。']
        if blind:
            lines+=['',f'盲验来源 {blind["source_BO3"]:,} 场。所选改动的点估计为 '
                     f'{num(blind["guard_stats"]["changed_root"]["mixed"]["point"])} 个百分点，计入截断的 95% 区间为 '
                     f'{interval(blind["guard_stats"]["conservative_changed_CI95"])}。']
        if formal:
            lines+=['',f'正式评测完整 BO3 {formal["formal_BO3"]:,} 场，差值 {num(formal["weighted_gain"])} 个百分点，区间 '
                        f'{interval(formal["CI95"])}。']
        used=state['budget_used']; baseline=phase['baseline_budget_used']
        consumption={k:used[k]-baseline[k] for k in ('cpu_job_wall_hours','gpu_job_wall_hours',
                                                     'executed_research_experiments','new_workspace_artifacts_gib')}
        consumption['cpu_job_wall_hours']+=(time.monotonic()-began)/3600
        lines+=['',f'实测预算约 {consumption["cpu_job_wall_hours"]:.2f} 小时 CPU，{consumption["executed_research_experiments"]} 个普通 raw，GPU 为零。']
        note=STUDY/'ATTACK_CONTINUITY.md'
        with note.open('x',encoding='utf-8',newline='\n') as f:
            f.write('\n'.join(lines)+'\n')
        outcome=STUDY/'CONTINUITY_CLOSURE.json'
        keys=('authority','inventory','protocol','budget','source_metrics','source_attempt','source_recovery',
            'source_recovery_attempt','historical_check',
            'measurement_binding','census_metrics','census_attempt','pairs_metrics','pairs_attempt','development',
            'blind_protocol','blind_result','formal_feasibility','formal_result','mechanisms_by_response','public_guard_fixture')
        evidence={k:phase[k] for k in keys if k in phase}
        for binding in evidence.values():
            verify(binding)
        atomic_json(outcome,{'at':utcnow(),'disposition':stop,'report':ref(note),'evidence':evidence,'consumption':consumption,
            'archive_runtime':ref(Path(__file__)),'archive_command':'.venv/Scripts/python.exe scripts/hs4_attack_continuity_archive.py',
            'expansions':phase.get('extra_sources',[]),'expansion_budgets':phase.get('expansion_authorizations',[]),
            'complete_development_BO3':by['sources'],'complete_blind_BO3':blind['source_BO3'] if blind else 0,
            'formal_BO3':formal['formal_BO3'] if formal else 0,'optimizer_steps':0})
        with (AUTONOMY/'CURRENT_GOAL.md').open('a',encoding='utf-8',newline='\n') as f:
            f.write('\n\n接续研究已封存。'+reasons[stop]+f'本轮完成 {by["sources"]:,} 场开发来源和 {by["trigger_BO3"]} 个公开触发来源。'
                    '见 [报告](activations/HS4-hand-information-20261122/attack-continuity-20261124/ATTACK_CONTINUITY.md) 与 [封存收据](activations/HS4-hand-information-20261122/attack-continuity-20261124/CONTINUITY_CLOSURE.json)。\n')
        phase.update(status='closed_'+stop,closure=ref(outcome),report=ref(note))
        publish(state,'CLOSED','Preserve all positive and negative evidence without adaptive sampling',began,
                [note,outcome,*([mechanics_path] if result else [])])
        print(json.dumps({'closure':phase['closure'],'report':phase['report'],'consumption':consumption}),flush=True)


if __name__=='__main__':
    main()
