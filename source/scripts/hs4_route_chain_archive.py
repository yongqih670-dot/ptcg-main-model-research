"""Seal the three failure diagnoses and the joint response decision."""
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from ptcg_lab.fo_v2.durable import exclusive
from ptcg_lab.io import atomic_json,read_json,utcnow
from scripts.hs4_route_chain import STUDY,load,publish
from scripts.hs4_register import AUTONOMY,ref,verify
from scripts.hs4_value_control import LOCK,JOB_LOCK
from scripts.hs4_joint_prize_archive import validate_independence,terminal_attempts


def number(v):
    return '—' if v is None else f'{100*v:+.2f}'


def interval(v):
    return '—' if not v else ' 至 '.join(number(x) for x in v)


def rate(v):
    return '—' if v is None else f'{100*v:.2f}%'


def main():
    start=time.monotonic()
    with exclusive(LOCK):
        s,p=load(); stage=p['status']
        if stage not in ('no_joint_candidate','blind_not_admitted','blind_capacity_limited','formal_not_feasible','formal_archived'):
            raise ValueError('A required authorized stage remains')
        d=read_json(verify(p['chain_evidence'])); dev=read_json(verify(p['development_result']))
        blind=read_json(verify(p['blind_result'])) if p.get('blind_result') else None
        formal=read_json(verify(p['formal_result'])) if p.get('formal_result') else None
        if (stage=='no_joint_candidate')!=(not dev['candidate_admitted']) or (stage!='no_joint_candidate')!=bool(blind):
            raise ValueError('Development admission and independent closure differ')
        if (stage=='formal_archived')!=bool(formal):
            raise ValueError('Missing formal endpoint')
        independent=validate_independence(p,blind) if blind else []
        attempts=terminal_attempts(p)
        counts=d['hard_intervention_observations']; c=dev['calibration_and_selection']['calibration']
        lines=['# 资源、合法反击与选招阈值','',
            '最新 7,168 场对局只用于开发，448 个触发来源全部保留，其中 25 个是在进化修复后两种回应均漏判的真实拿奖来源。','',
            f'在这 25 场中，{counts["missing_literal_factual_hand_resource_in_all_public_worlds"]} 场的八个公开世界均缺少事实路线用过的初始手牌。'
            f'固定真实当前手牌、继续抽样未来后，{counts["actual_hand_intervention_found_prize"]} 场出现模拟拿奖。'
            '缺少事实用牌只说明原路线缺资源，其他合法路线仍可能存在。','',
            f'有 {counts["full_factual_route_verified"]} 场通过逐步原生重放。'
            f'其中 {counts["full_route_verified_but_free_exact_response_never_scores"]} 场在同样事实资源和牌序下自主模拟仍不拿奖。'
            '这提供了合法路线执行失败的直接证据。以上计数存在重叠。','',
            f'撤退搜索原先已在 {counts["retreat_search_already_attack"]} 场选择攻击；进化修复在 '
            f'{counts["previous_evolution_still_same_retreat_choice"]} 场保持了原选招。补回拿奖不能自动推出选招改变。','',
            '## 唯一开发修复','',
            '只补当前合法攻击可击倒的 Boss’s Orders 后排抓人路线，使用行动者当时可见的手牌、能量、场面和原生合法菜单。'
            '比较对象为已修撤退回应，所有来源、候选、模型与评估设置按预登记绑定。','',
            f'开发拿奖预测 {rate(c["prior"]["point"])} → {rate(c["corrected"]["point"])}，'
            f'配对变化 {number(c["prediction_increase"]["point"])} 个百分点'
            f'（95% 区间 {interval(c["prediction_increase"]["CI95"])}）。'
            f'共 {len(dev["paired_selection_disagreements"])} 个实际选招分歧，'
            f'{len(dev["joint_source_ids"])} 个事实拿奖来源同时补回预测和改变选招。']
        if blind:
            cal=blind['calibration']; inc=blind['incremental_selection']; v=inc['point_and_CI_on_disagreements']
            whole=blind['selection']['all_opportunities']
            lines+=['','## 全新独立留出','',
                f'完成 {blind["source_BO3"]:,} 场完整 BO3，{blind["paired_trigger_BO3"]} 个触发来源。'
                f'事实拿奖 {rate(cal["fact"]["point"])}，撤退基线 {rate(cal["prior"]["point"])}，修复后 '
                f'{rate(cal["corrected"]["point"])}。偏差 {number(cal["corrected/bias"]["point"])} 个百分点'
                f'（95% 区间 {interval(cal["corrected/bias"]["CI95"])}）。','',
                f'相对撤退搜索有 {inc["disagreement_BO3"]} 个选招分歧，分歧局面的模拟终局差 '
                f'{number(v.get("mixed",{}).get("point"))} 个百分点'
                f'（计入截断的 95% 区间 {interval(inc["CI95_conservative"])}）。'
                f'全触发相对撤退基线 {number(whole["corrected_vs_prior"]["point"])} 个百分点'
                f'（95% 区间 {interval(whole["corrected_vs_prior"]["CI95"])}），'
                f'相对 A {number(whole["corrected_vs_A"]["point"])} 个百分点'
                f'（95% 区间 {interval(whole["corrected_vs_A"]["CI95"])}）。']
        else:
            lines+=['','没有候选通过同来源联合开发条件，全新独立留出为零。']
        lines+=['',f'正式 BO3 {formal["BO3"] if formal else 0} 场。']
        used=s['budget_used']; initial=p['baseline_budget']
        spent={k:used[k]-initial[k] for k in ('cpu_job_wall_hours','gpu_job_wall_hours','executed_research_experiments','new_workspace_artifacts_gib')}
        spent['cpu_job_wall_hours']+=(time.monotonic()-start)/3600
        policy=read_json(AUTONOMY/'policy.json')
        for name in ('cpu_job_wall_hours','gpu_job_wall_hours'):
            assert policy['budget'][name+'_max']-used[name]>=policy['budget'][name+'_reserved_final']
        assert not JOB_LOCK.exists()
        lines+=['',f'实测 CPU 作业 {spent["cpu_job_wall_hours"]:.2f} 小时，GPU {spent["gpu_job_wall_hours"]:.2f} 小时，'
                f'普通作业 {spent["executed_research_experiments"]} 个。']
        file=STUDY/'ROUTE_CHAIN_REPORT.md'
        with file.open('x',encoding='utf-8',newline='\n') as f:
            f.write('\n'.join(lines)+'\n')
        evidence={k:p[k] for k in ('protocol','audit','chain_evidence','screen_protocol','screen','development_result',
                                  'blind_protocol','blind_result','formal_result') if k in p}
        for item in evidence.values(): verify(item)
        out=STUDY/'ROUTE_CHAIN_CLOSURE.json'
        atomic_json(out,{'at':utcnow(),'status':stage,'evidence':evidence,'report':ref(file),'attempts':attempts,
            'independence':independent,'fresh_independent_BO3':blind['source_BO3'] if blind else 0,
            'formal_BO3':formal['BO3'] if formal else 0,'actual_budget':spent,'archive_runtime':ref(Path(__file__))})
        with (AUTONOMY/'CURRENT_GOAL.md').open('a',encoding='utf-8',newline='\n') as f:
            f.write('\n本轮按联合门槛封存。见 [报告](activations/HS4-hand-information-20261122/route-chain-20261127/ROUTE_CHAIN_REPORT.md) '
                    '和 [封存](activations/HS4-hand-information-20261122/route-chain-20261127/ROUTE_CHAIN_CLOSURE.json)。\n')
        p.update(status='closed_'+stage,archive=ref(out),report=ref(file))
        publish(s,'closed','Archive causal-chain evidence and independently gated conclusion',start,(file,out))
        print(p['archive'],spent,flush=True)


if __name__=='__main__':
    main()
