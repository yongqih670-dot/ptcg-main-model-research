"""Seal the native response diagnosis and its independent result."""
from collections import Counter
import json
from pathlib import Path
import sys
import time

import psutil

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json,read_json,utcnow
from scripts.hs4_attack_follow_report import read_rows
from scripts.hs4_register import AUTONOMY,ref,verify
from scripts.hs4_residual_prize_control import STUDY,load,publish
from scripts.hs4_value_control import LOCK


def point(x):
    return '—' if x is None else f'{100*x:+.2f}'.replace('-','−')


def band(bounds):
    return '—' if not bounds else ' 至 '.join(point(x) for x in bounds)


def rate(x):
    return '—' if x is None else f'{100*x:.2f}%'


def accept_attempts(phase):
    result=[]
    for mode,runs in phase['runs'].items():
        for run_id in runs:
            p=ROOT/'runs'/run_id; identity=read_json(p/'REGISTRATION.json')['identity']
            try:
                proc=psutil.Process(identity['pid'])
                if abs(proc.create_time()-identity['created'])<.05 and proc.is_running():
                    raise ValueError(f'Registered job remains active at closure: {run_id}')
            except psutil.NoSuchProcess:
                pass
            result.append({'mode':mode,'run_id':run_id,'attempts':ref(p/'attempts.json')})
    return result


def accept_independence(phase,result):
    p=read_json(verify(phase['blind_protocol']))
    forbidden=set(read_json(verify(p['preexisting_hashes']))['whole_source_and_trajectory_sha256'])
    all_sources=[]; all_pairs=[]; proof=[]
    for source_ref,native_ref,order_ref in zip(phase['source_metrics'],phase['blind_pair_metrics'],p['source_orders']):
        source=read_json(verify(source_ref['metrics'])); native=read_json(verify(native_ref)); order=read_json(verify(order_ref))
        manifest=read_json(verify(source['source_manifest']))
        verify(source['source_archive'])
        census=read_rows(native['census']); rows=read_rows(native['journal'])
        if (manifest['schedule']!=order['schedule'] or len(census)!=len(manifest['subjects'])
                or [x['source_SHA256'] for x in census if x['selected']]!=[x['source_SHA256'] for x in rows]
                or any(not r['native'] or not r['native']['rng_streams_disjoint'] for r in rows)):
            raise ValueError('Native paths lack the independently frozen source or random domains')
        all_sources.extend(census); all_pairs.extend(rows)
        disagreements=sum(r['native']['choice']['corrected']['index']!=r['native']['choice']['prior']['index'] for r in rows)
        proof.append({'source':source_ref['metrics'],'native':native_ref,'order':order_ref,
            'complete_BO3':len(census),'paired_BO3':len(rows),'transport_failures':len(source['transport_failures']),
            'selection_disagreements_vs_retreat':disagreements})
    cells=Counter((r['opponent_id'],r['candidate_seat']) for r in all_sources)
    if (len(all_sources)!=result['source_BO3'] or len(all_pairs)!=result['paired_trigger_BO3']
            or len(cells)!=16 or set(cells.values())!={len(all_sources)//16}):
        raise ValueError('Independent panel coverage does not match the report')
    for key in ('source_SHA256','public_trajectory_SHA256'):
        unique={x[key] for x in all_sources}
        if len(unique)!=len(all_sources) or unique&forbidden:
            raise ValueError('Whole-source or equivalent trajectory overlap detected')
    if result['early_negative_calibration']:
        interval=result['calibration']['corrected/bias']['CI95']; allowed=p['thresholds']['max_absolute_bias']
        if len(all_sources)!=p['first_joint_readout_sources'] or not (interval[1]<-allowed or interval[0]>allowed):
            raise ValueError('Early independent stop lacks the required negative calibration evidence')
    return proof


def main():
    began=time.monotonic()
    with exclusive(LOCK):
        state,phase=load(); status=phase['status']
        if status not in ('blind_not_admitted','blind_capacity_limited','repair_not_reproduced','formal_not_feasible','formal_archived'):
            raise ValueError('There is an unfinished required stage')
        d=read_json(verify(phase['legal_evidence'])); c=read_json(verify(phase['component_protocol']))
        m=read_json(verify(phase['component_development'])); result=read_json(verify(phase['blind_result'])) if phase.get('blind_result') else None
        formal=read_json(verify(phase['formal_result'])) if phase.get('formal_result') else None
        if (status=='formal_archived')!=bool(formal):
            raise ValueError('Formal stage and terminal evidence differ')
        if (status!='repair_not_reproduced')!=bool(result):
            raise ValueError('The independent test is required')
        independent=accept_independence(phase,result) if result else []
        attempts=accept_attempts(phase)
        policy=read_json(AUTONOMY/'policy.json'); used=state['budget_used']; baseline=phase['baseline_budget']
        for resource in ('cpu_job_wall_hours','gpu_job_wall_hours'):
            if policy['budget'][resource+'_max']-used[resource]<policy['budget'][resource+'_reserved_final']:
                raise ValueError('Final time reserve was used')
        if policy['budget']['executed_research_experiments_max']-used['executed_research_experiments']<policy['stopping']['new_raw_research_runs_reserved_final']:
            raise ValueError('Final job reserve was used')
        uses={k:used[k]-baseline[k] for k in ('cpu_job_wall_hours','gpu_job_wall_hours','executed_research_experiments','new_workspace_artifacts_gib')}
        uses['cpu_job_wall_hours']+=(time.monotonic()-began)/3600
        src=Counter(v['class'] for v in c['legal_rescue_sources'].values())
        hits=d['fully_replayed_BO3']; orig=m['all']; cells=m['changed_by_opponent']
        lines=['# 己方换位接攻击与残余拿奖低估','',
            '## 逐步原生重放','',
            f'181 个开发来源复现 2,896 个已修撤退回应预测。22 个双回应均漏判的正例有 {hits["unanimous_miss"]} 个'
            f'能完整重放真实路线，59 个其余正例对应 {hits["other_factual_positive"]} 个，100 个负例对应 {hits["factual_negative"]} 个。'
            '每个局面的四个事实牌序种子仍可在随机事件处分岔。','',
            f'换位目标类的单步干预挽回 10 个来源，包含己方和对方目标。严格筛出选择己方攻击者或使用「交换」的同类路线，'
            f'有 {sum(src.values())} 个不同来源，{src["unanimous_miss"]} 个属于最难的双回应全漏判组。'
            '这些干预从同一个已验证的事实前缀比较一个动作，后续由冻结回应续走。','',
            '## 单一修复','',
            '对手模拟在「交换」合法或已打开己方换位菜单时，只考虑投入后排已具备有色能量且按当前可见牌面能击倒前排的攻击者。'
            '攻击仍须出现在原生菜单中。旧撤退计划优先，抓人和其他回应保持父版。','',
            f'配对开发有 {m["changed_source_BO3"]} 个来源实际执行，分布为 '+ '、'.join(f'{k} {v} 场' for k,v in cells.items())+'。'
            f'拿奖预测 {rate(orig["mean/original"]["point"])} → {rate(orig["mean/candidate"]["point"])}，'
            f'变化 {point(orig["mean/gain"]["point"])} 个百分点（95% 区间 {band(orig["mean/gain"]["CI95"])}）。'
            f'事实负例的预测变化 {point(m["three_factual_strata"]["factual_negative"]["all"]["mean/gain"]["point"])} 个百分点。']
        if result:
            cal=result['calibration']; selection=result['selection']; delta=selection['point_and_CI_changed']
            alternative=selection['all_opportunities']['corrected_vs_prior']
            gain=cal['prediction_increase']
            disagreements=sum(x['selection_disagreements_vs_retreat'] for x in independent)
            lines+=['','## 新独立留出','',
                f'{result["source_BO3"]:,} 场全新完整 BO3，{result["paired_trigger_BO3"]} 个触发来源。事实拿奖 {rate(cal["fact"]["point"])}，'
                f'已修撤退回应 {rate(cal["prior"]["point"])}，再修己方换位后 {rate(cal["corrected"]["point"])}。'
                f'配对增加 {point(gain["point"])} 个百分点（95% 区间 {band(gain["CI95"])}）。'
                f'新偏差 {point(cal["corrected/bias"]["point"])} 个百分点（95% 区间 {band(cal["corrected/bias"]["CI95"])}）。','',
                f'新搜索相对 A 在 {selection["changed_source_BO3"]} 个改招来源的模拟单局终局差为 '
                f'{point(delta.get("mixed",{}).get("point"))} 个百分点（计入截断的 95% 区间 {band(selection["CI95_conservative"])}）。'
                f'在全部触发局面，相对已修撤退搜索为 {point(alternative["point"])} 个百分点'
                f'（95% 区间 {band(alternative["CI95"])}），两者实际选招分歧 {disagreements} 场。','',
                f'拿奖校准{"达到" if all(result["checks"]["calibration"].values()) else "未达到"}门槛，'
                f'选招{"达到" if all(result["checks"]["action_selection"].values()) else "未达到"}门槛。'
                '上述终局均为独立随机流成对模拟得分。']
            if result['early_negative_calibration']:
                lines+=['','拿奖偏差区间完全位于可接受范围之外，触发预注册负向停止。']
        if formal:
            lines+=['',f'正式席位平衡 BO3 共 {formal["BO3"]:,} 场。加权差 {point(formal["gain"])} 个百分点（95% 区间 {band(formal["CI95"])}）。']
        else:
            lines+=['','正式 BO3 为零。']
        lines+=['',f'计费 CPU 作业时间 {uses["cpu_job_wall_hours"]:.2f} 小时，GPU {uses["gpu_job_wall_hours"]:.2f} 小时，'
                   f'{uses["executed_research_experiments"]} 个普通作业。']
        report=STUDY/'RESIDUAL_PRIZE_REPORT.md'
        with report.open('x',encoding='utf-8',newline='\n') as output:
            output.write('\n'.join(lines)+'\n')
        evidence={k:phase[k] for k in ('previous','protocol','budget','audit','legal_evidence','component_protocol','component',
               'component_development','fixture','blind_protocol','blind_interim_result','blind_tail_budget','blind_result','formal_result') if k in phase}
        for i in evidence.values():
            verify(i)
        closed=STUDY/'RESIDUAL_PRIZE_CLOSURE.json'
        atomic_json(closed,{'at':utcnow(),'status':status,'report':ref(report),'closed_attempts':attempts,'evidence':evidence,
                'independent_source_integrity':independent,'independent_BO3':result['source_BO3'] if result else 0,
                'formal_BO3':formal['BO3'] if formal else 0,'optimizer_steps':0,'actual_budget':uses,'archive_runtime':ref(Path(__file__))})
        with (AUTONOMY/'CURRENT_GOAL.md').open('a',encoding='utf-8',newline='\n') as writer:
            writer.write('\n本轮封存。唯一修复为己方换位到已备能的攻击者。'
                         f'新独立来源 {result["source_BO3"] if result else 0} 场，正式 BO3 {formal["BO3"] if formal else 0} 场。'
                         '见 [报告](activations/HS4-hand-information-20261122/residual-prize-20261125/RESIDUAL_PRIZE_REPORT.md)。\n')
        phase.update(status='closed_'+status,archive=ref(closed),report=ref(report))
        publish(state,'CLOSED','Archive authenticated independent joint gates and actual per-run cost',began,(report,closed))
        print(json.dumps({'closure':phase['archive'],'status':phase['status'],'BO3':result['source_BO3'] if result else 0,
                          'formal':formal['BO3'] if formal else 0,'budget':uses}),flush=True)


if __name__=='__main__':
    main()
