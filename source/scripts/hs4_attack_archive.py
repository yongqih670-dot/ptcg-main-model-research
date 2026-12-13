"""Seal the attack rule result when development or independent validation fails."""
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json,read_json,utcnow
from scripts.hs4_attack_history import ATTACK,load,publish
from scripts.hs4_register import AUTONOMY,ref,verify
from scripts.hs4_value_control import LOCK


def points(value):
    return '—' if value is None else f'{100*value:+.2f}'.replace('-','−')


def rows(label,result):
    source=result['source_BO3']; trigger=result['trigger_BO3']; scores=result['scores']; primary=scores['combined'] or {}
    lohi=primary.get('conservative_CI95') or [None,None]
    coverage=primary.get('terminal_paired_coverage') or 0
    old,rules=(points((scores[evaluator] or {}).get('point')) for evaluator in ('old_responder','rule_responder'))
    robust=result['mechanics']['robust_KO_BO3']
    return (f'| {label} | {source:,} | {trigger} | {result["paired_BO3"]} | {robust} | {points(primary.get("point"))} | '
        f'{points(lohi[0])} 至 {points(lohi[1])} | {100*coverage:.2f}% | {old}／{rules} |')


def main():
    start=time.monotonic()
    with exclusive(LOCK):
        state,phase=load()
        stopping=('development_not_admitted','validation_not_admitted','formal_archived')
        if phase['status'] not in stopping:
            raise ValueError('No authorized attack terminal branch')
        history=read_json(verify(phase['history'])); corrected=read_json(verify(phase['corrected_history']))
        dev=read_json(verify(phase['development_result']))
        validation=read_json(verify(phase['validation_result'])) if phase.get('validation_result') else None
        formal=read_json(verify(phase['formal_result'])) if phase.get('formal_result') else None
        stop=phase['status']; usage=state['budget_used']; baseline=phase['baseline_budget_used']
        changed={k:usage[k]-baseline[k] for k in ('cpu_job_wall_hours','gpu_job_wall_hours','executed_research_experiments',
            'raw_replay_download_gib','new_workspace_artifacts_gib')}
        if stop=='formal_archived':
            result=('正式加权 BO3 达到晋级门槛。' if formal['passes_gate'] else '正式加权 BO3 未达到晋级门槛。')
        elif stop=='validation_not_admitted':
            result='开发配对通过，第二批独立留出未通过。正式 BO3 为零。'
        else:
            result='开发配对未通过。修复、第二批独立留出和正式 BO3 均未启动。'
        lines=['# 冻结 A 攻击击倒审计','',result,'',
            f'历史 {history["BO3"]} 场提供 {history["roots"]} 个局面。原生起点及合法菜单复现 {history["exact_native_pairs"]} 个。用公开场面血量变化和首次离场记录核实后，冻结 A 伤害、击倒和拿奖均一致 {corrected["factual_baseline_agreement"]} 个，替代攻击确认新增对方前排击倒 {corrected["strict_missed_native_KO"]} 个，全部未来牌序复验均通过 {corrected["permuted_all_strict"]} 个。历史真值只用于离线诊断。','',
            '| 数据 | 完整来源 BO3 | 触发 BO3 | 配对 BO3 | 稳健击倒 BO3 | 终局差（百分点） | 含截断的 95% 区间 | 终局成对覆盖 | 旧回应／规则回应（百分点） |',
            '| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |',rows('开发新来源',dev)]
        if validation:
            lines.append(rows('独立留出',validation))
        buckets=dev['subgroups']['A_action_family']; left,right=(dev['subgroups']['candidate_seat'].get(str(seat),{})
                                                                for seat in (0,1))
        dev_primary=dev['scores']['combined'] or {}
        lines+=['',f'历史 36 个决策中，冻结 A 直接结束回合 {corrected["original_end_turn"]} 次。新来源有 {buckets["end_turn"]["paired_BO3"]} 个直接结束和 {buckets["other_attack"]["paired_BO3"]} 个改选其他攻击的配对。加权触发为每百场 {100*dev["weighted_BO3_trigger_rate"]:.2f} 场。两席各有 {left.get("paired_BO3",0)} 和 {right.get("paired_BO3",0)} 个配对，稳健击倒各为 {left.get("robust_KO_BO3",0)} 和 {right.get("robust_KO_BO3",0)} 个。两臂共用公开局面、抽样世界和终局随机流。击倒核验和终局评分使用独立随机流。每场来源至多抽取一个决策点，统计按完整来源 BO3 聚类。']
        prizes=dev_primary.get('prize_gain_change')
        if prizes and all(n is not None for n in prizes.values()):
            lines+=['',f'在双方都到达终局的模拟配对中，替代攻击使己方当回合多拿 {prizes["own_this_turn"]:.2f} 张奖赏，对手下一回合多拿 {prizes["opponent_next_turn"]:.2f} 张，己方随后回合的变化为 {prizes["own_following_turn"]:+.2f} 张。']
        latest=validation or dev
        gate_text={'complete_new_sources_and_zero_duplicates':'无重复且完整的来源',
            'predeclared_opportunity_support':'至少 35 个配对来源','robust_native_KO_frequency_and_breadth':'至少 25 个稳健击倒来源并覆盖对手和两席',
            'native_and_terminal_coverage':'原生和终局覆盖','practical_paired_gain':'至少 +2.5 个百分点的终局差',
            'conservative_lower_above_zero':'含截断区间下界大于零','both_fixed_responders_positive':'两套固定回应都得到正点估计'}
        failures=[gate_text[key] for key,value in latest['gates'].items() if not value]
        if failures:
            lines+=['','本阶段未通过的门槛包括'+'、'.join(failures)+'。']
        if formal:
            ci=formal['CI95']
            lines+=['',f'正式 BO3 每臂 {formal["BO3_per_arm"]:,} 场，加权差为 {points(formal["difference"])} 个百分点，95% 区间为 {points(ci[0])} 至 {points(ci[1])}。']
        lines+=['',f'本轮已登记 {changed["executed_research_experiments"]} 个作业，计入约 {changed["cpu_job_wall_hours"]*60:.1f} 分钟 CPU，GPU 用量为零。']
        out=ATTACK/'ATTACK_STUDY.md'
        with out.open('x',encoding='utf-8',newline='\n') as stream:
            stream.write('\n'.join(lines)+'\n')
        documents=('history_protocol','history','corrected_history','history_report','history_runtime_repair','protocol','budget','server_storage_boundary',
            'source_retry_receipt','source_return_recovery','source_metrics','full_exclusions','paired_admission','holdout_metrics','development_result',
            'candidate','validation_protocol','validation_result','formal_result')
        evidence={key:phase[key] for key in documents if key in phase}
        for item in evidence.values():
            verify(item)
        target=ATTACK/'ATTACK_CLOSURE.json'
        atomic_json(target,{'at':utcnow(),'stop':stop,'report':ref(out),'evidence':evidence,
            'usage':changed,'optimizer_steps':0,'formal_BO3':formal['BO3_per_arm']*2 if formal else 0})
        primary=dev['scores']['combined'] or {}
        with (AUTONOMY/'CURRENT_GOAL.md').open('a',encoding='utf-8',newline='\n') as stream:
            stream.write(f'\n\n攻击击倒复验已封存。{result}开发阶段完成 {dev["source_BO3"]:,} 场新来源和 {dev["paired_BO3"]} 个单步配对，终局点估计为 {points(primary.get("point"))} 个百分点。见 [实验报告](activations/HS4-hand-information-20261122/attack-ko-20261124/ATTACK_STUDY.md) 和 [封存收据](activations/HS4-hand-information-20261122/attack-ko-20261124/ATTACK_CLOSURE.json)。\n')
        phase.update(status='closed_'+stop,closure=ref(target),study_report=ref(out))
        publish(state,'CLOSED','Archive the attack study as required by the preregistered decision',start,[out,target])
        print(json.dumps(read_json(target)),flush=True)


if __name__=='__main__':
    main()
