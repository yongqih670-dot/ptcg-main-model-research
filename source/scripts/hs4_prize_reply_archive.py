"""Archive the verified response diagnosis, repair, and independent outcome."""
import json
from pathlib import Path
import sys
import time

import psutil

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json,read_json,utcnow
from scripts.hs4_prize_reply_control import STUDY,load,publish
from scripts.hs4_register import AUTONOMY,ref,verify
from scripts.hs4_value_control import LOCK


def point(x,scale=100):
    return '—' if x is None else f'{x*scale:+.2f}'.replace('-','−')


def interval(ci):
    return '—' if ci is None else ' 至 '.join(point(x) for x in ci)


def rate(x):
    return '—' if x is None else f'{100*x:.2f}%'


def no_live_runs(phase):
    result=[]
    for mode,runs in phase['runs'].items():
        for rid in runs:
            path=ROOT/'runs'/rid
            i=read_json(path/'REGISTRATION.json')['identity']
            try:
                p=psutil.Process(i['pid'])
                if abs(p.create_time()-i['created'])<.05 and p.is_running():
                    raise ValueError(f'Owned process is still live: {rid}')
            except psutil.NoSuchProcess:
                pass
            receipt=ref(path/'attempts.json')
            result.append({'mode':mode,'run_id':rid,'attempts':receipt})
    return result


def main():
    began=time.monotonic()
    with exclusive(LOCK):
        state,phase=load(); status=phase['status']
        terminal={'mechanical_repair_failed','independent_not_feasible','blind_not_admitted',
                  'blind_capacity_limited','formal_not_feasible','formal_archived'}
        if status not in terminal:
            raise ValueError('The requested independent branch has a required stage remaining')
        d=read_json(verify(phase['diagnostics']))
        m=read_json(verify(phase['component_development']))
        blind=read_json(verify(phase['blind_result'])) if phase.get('blind_result') else None
        formal=read_json(verify(phase['formal_result'])) if phase.get('formal_result') else None
        if (status in ('blind_not_admitted','blind_capacity_limited','formal_not_feasible','formal_archived'))!=bool(blind):
            raise ValueError('Closure stage differs from the archived independent evidence')
        if (status=='formal_archived')!=bool(formal):
            raise ValueError('Formal terminal evidence is required when claimed')
        bases=d['calibration']['complete']['metrics']; exact=d['calibration']['verified_positive_exact']['metrics']
        replay_positive=d['factual_positive_native_end_witnesses']
        lines=['# 冻结 A 结束回合后的对手拿奖低估','',
               '## 真实回放与原生复现','',
               f'诊断覆盖 {d["calibration"]["complete"]["source_BO3"]} 个完整源 BO3，'
               f'真实拿奖率 {rate(bases["fact"]["point"])}，原训练回应 {rate(bases["public/old"]["point"])}，'
               f'原规则回应 {rate(bases["public/rule"]["point"])}。'
               f'原采样的 {d["public_reference_prediction_parity"]["equal"]:,} 个结果与上一轮一致。','',
               '| 条件 | 原训练回应 | 原规则回应 |','| --- | ---: | ---: |']
        for key,name in (('public','原公开分布'),('actual_hand','固定当前真手牌，未来仍抽样'),
                ('exact_cards_shuffled','固定事实资源，牌序重排'),('exact_draw_prefix','固定事实资源和洗牌前抽牌前缀'),
                ('exact','固定事实资源和原始牌序，随机效果仍重采样')):
            vals=[rate(bases[f'{key}/{j}']['point']) for j in ('old','rule')]
            lines.append(f'| {name} | {vals[0]} | {vals[1]} |')
        lines+=['',f'{replay_positive["unique_source_BO3"]} 个事实拿奖来源通过逐步原生重放，'
                f'两套回应在这些可重放随机世界的拿奖率分别为 {rate(exact["exact_witness/old/hit"]["point"])} 和 '
                f'{rate(exact["exact_witness/rule/hit"]["point"])}。'
                '这些世界的漏判主要发生在到达可发动的事实攻击之前。分岔处涉及撤退、贴能、检索和能力选择。'
                '逐步复现覆盖不到所有真实正例，随机效果分岔与动作失败单列。','',
                '真实手牌和抽牌前缀只进入隔离诊断。采样中包含所有曾用手牌是复现原路线的必要条件，'
                '同一世界仍可能存在其他合法拿奖路线。','',
                '## 单一回应修复','',
                '允许已具备公开击倒条件的后排通过合法撤退上场，必要时先做一次当前菜单允许的基础能量附着。'
                '其余回应保持各自父版，A 本身未动。','',
                f'同世界开发对照在 {m["changed_source_BO3"]} 个来源执行了该攻击。'
                f'混合拿奖率 {rate(m["all"]["mean/original"]["point"])} → {rate(m["all"]["mean/candidate"]["point"])}，'
                f'差值 {point(m["all"]["mean/gain"]["point"])} 个百分点，95% 区间 {interval(m["all"]["mean/gain"]["CI95"])}。']
        if blind:
            cal=blind['calibration']; action=blind['selection']; stats=action['point_and_CI_changed']
            b=cal.get('corrected/bias',{})
            lines+=['','## 预注册独立留出','',
                f'覆盖 {blind["source_BO3"]:,} 场完整源 BO3，{blind["paired_trigger_BO3"]} 个触发来源，'
                f'{blind["factual_calibration_source_BO3"]} 个事实校准来源。',
                f'对手事实拿奖率 {rate(cal.get("fact",{}).get("point"))}，'
                f'旧模拟 {rate(cal.get("prior",{}).get("point"))}，新模拟 {rate(cal.get("corrected",{}).get("point"))}。'
                f'修复后偏差 {point(b.get("point"))} 个百分点，95% 区间 {interval(b.get("CI95"))}。','',
                f'相对冻结 A 有 {action["changed_source_BO3"]} 个改选来源，'
                f'这些局面的配对终局差 {point(stats.get("mixed",{}).get("point"))} 个百分点，'
                f'计入截断的 95% 区间 {interval(action["CI95_conservative"])}。'
                '终局判断使用与选招完全独立的随机流。此处的差值为单局模拟得分。','',
                '两项独立门槛及全部触发局面对 A 与旧搜索的对照保存在机器可读结果。']
            if blind['early_negative_calibration']:
                lines+=['','本轮触发预注册的负向停止条件。拿奖偏差的整个区间落在允许范围之外；首次读数同时报告选招。']
        if formal:
            lines+=['',f'正式评测共 {formal["BO3"]:,} 场完整对照。加权差 {point(formal["gain"])} 个百分点，'
                    f'95% 区间 {interval(formal["CI95"])}。']
        else:
            lines+=['','正式 BO3 为零。']
        checks=no_live_runs(phase)
        baseline=phase['baseline_budget_used']; used=state['budget_used']
        spent={key:used[key]-baseline[key] for key in ('cpu_job_wall_hours','gpu_job_wall_hours',
                                                      'executed_research_experiments','new_workspace_artifacts_gib')}
        spent['cpu_job_wall_hours']+=(time.monotonic()-began)/3600
        lines+=['',f'实际计费 {spent["cpu_job_wall_hours"]:.2f} 小时 CPU，GPU {spent["gpu_job_wall_hours"]:.2f} 小时，'
                   f'{spent["executed_research_experiments"]} 个普通作业。']
        document=STUDY/'PRIZE_REPLY_REPORT.md'
        with document.open('x',encoding='utf-8',newline='\n') as f:
            f.write('\n'.join(lines)+'\n')
        fields=('parent','protocol','budget','fixture_accepted','audit_metrics','diagnostics','component_protocol','component_metrics',
                'component_development','planning_protocol','planning_result','blind_protocol','blind_interim_result','blind_tail_budget',
                'blind_result','formal_feasibility','formal_result')
        evidence={key:phase[key] for key in fields if key in phase}
        for item in evidence.values():
            verify(item)
        closure=STUDY/'PRIZE_REPLY_CLOSURE.json'
        atomic_json(closure,{'at':utcnow(),'status':status,'report':ref(document),'evidence':evidence,'terminal_attempts':checks,
            'new_independent_BO3':blind['source_BO3'] if blind else 0,'formal_BO3':formal['BO3'] if formal else 0,
            'optimizer_steps':0,'actual_budget':spent,'archive_runtime':ref(Path(__file__))})
        with (AUTONOMY/'CURRENT_GOAL.md').open('a',encoding='utf-8',newline='\n') as f:
            f.write('\n独立项目已封存。192 个旧来源的资源干预和逐步重放支持回应路线瓶颈。'
                    f'实际全新留出 {blind["source_BO3"] if blind else 0} 场，正式 BO3 {formal["BO3"] if formal else 0} 场。'
                    '见 [实验报告](activations/HS4-hand-information-20261122/prize-reply-20261125/PRIZE_REPLY_REPORT.md) '
                    '和 [封存收据](activations/HS4-hand-information-20261122/prize-reply-20261125/PRIZE_REPLY_CLOSURE.json)。\n')
        phase.update(status='closed_'+status,archive=ref(closure),report=ref(document))
        publish(state,'CLOSED','Preserve the exact measured result and preregistered decision',began,(document,closure))
        print(json.dumps({'closure':phase['archive'],'status':phase['status'],'independent_BO3':blind['source_BO3'] if blind else 0,
                          'formal_BO3':formal['BO3'] if formal else 0,'budget':spent}),flush=True)


if __name__=='__main__':
    main()
