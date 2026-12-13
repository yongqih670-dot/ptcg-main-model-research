"""Verify the paired joint gates and seal the response study."""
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
from scripts.hs4_joint_prize_audit import STUDY,load,publish,read_rows
from scripts.hs4_register import AUTONOMY,ref,verify
from scripts.hs4_value_control import JOB_LOCK,LOCK


def point(v):
    return '—' if v is None else f'{100*v:+.2f}'


def rate(v):
    return '—' if v is None else f'{100*v:.2f}%'


def interval(value):
    return '—' if not value else ' 至 '.join(point(x) for x in value)


def validate_independence(phase,result):
    plan=read_json(verify(phase['blind_protocol']))
    excluded=set(read_json(verify(plan['preexisting_hashes']))['whole_source_and_trajectory_sha256'])
    rows=[]; sources=[]; proof=[]
    for input_,native,order in zip(phase['source_metrics'],phase['blind_pair_metrics'],plan['source_orders']):
        m=read_json(verify(input_['metrics'])); a=read_json(verify(native)); t=read_json(verify(order))
        manifest=read_json(verify(m['source_manifest'])); verify(m['source_archive'])
        b=read_rows(a['census']); s=read_rows(a['journal'])
        if (manifest['schedule']!=t['schedule'] or m['source_BO3']!=len(b) or len(b)!=t['source_BO3']
                or [r['source_SHA256'] for r in b if r['selected']]!=[r['source_SHA256'] for r in s]
                or any(not r['native']['rng_streams_disjoint'] for r in s)):
            raise ValueError('Frozen whole-source cohort or independent score bank differs')
        rows.extend(s); sources.extend(b)
        positive_joint=0; dual_miss_joint=0
        for row in s:
            native_row=row['native']; choices=native_row['choice']; banks=native_row['probability']
            if row['factual_prizes']<=0 or choices['prior']['index']==choices['corrected']['index']:
                continue
            before,after=([v for bank in banks[arm].values() for v in bank] for arm in ('prior','corrected'))
            if None not in (*before,*after) and sum(after)>sum(before):
                positive_joint+=1
                dual_miss_joint+=not any(before)
        proof.append({'source':input_['metrics'],'pairs':native,'frozen_order':order,'source_BO3':len(b),'paired_BO3':len(s),
                      'transport_failures':len(m['transport_failures']),
                      'joint_factual_positive_sources':positive_joint,'joint_from_dual_miss':dual_miss_joint})
    pair=sum(r['native']['choice']['prior']['index']!=r['native']['choice']['corrected']['index'] for r in rows)
    if (len(sources)!=result['source_BO3'] or len(rows)!=result['paired_trigger_BO3']
            or pair!=result['incremental_selection']['disagreement_BO3']):
        raise ValueError('Archived comparisons do not match the whole-source result')
    cells=Counter((r['opponent_id'],r['candidate_seat']) for r in sources)
    if len(cells)!=16 or set(cells.values())!={len(sources)//16}:
        raise ValueError('Independent source opponent-seat balance differs')
    for key in ('source_SHA256','public_trajectory_SHA256'):
        unique={r[key] for r in sources}
        if len(unique)!=len(sources) or unique&excluded:
            raise ValueError('Fresh cohort overlaps a previously opened source or trajectory')
    if result['early_negative_calibration']:
        ci=result['calibration']['corrected/bias']['CI95']; margin=plan['thresholds']['max_absolute_bias']
        if len(sources)!=plan['first_joint_readout_sources'] or not (ci[1]<-margin or ci[0]>margin):
            raise ValueError('The frozen interim stop is not supported')
    return proof


def terminal_attempts(phase):
    attempts=[]
    for kind,runs in phase['runs'].items():
        for r in runs:
            out=ROOT/'runs'/r; identity=read_json(out/'REGISTRATION.json')['identity']
            try:
                p=psutil.Process(identity['pid'])
                if abs(p.create_time()-identity['created'])<.05 and p.is_running():
                    raise ValueError(f'Live run at closure: {r}')
            except psutil.NoSuchProcess:
                pass
            m=ref(out/'attempts.json'); verify(m); attempts.append({'run_id':r,'kind':kind,'attempts':m})
    return attempts


def main():
    started=time.monotonic()
    with exclusive(LOCK):
        s,p=load(); stage=p['status']
        if stage not in ('no_joint_candidate','blind_not_admitted','blind_capacity_limited','formal_not_feasible','formal_archived'):
            raise ValueError('There is unfinished eligible work')
        d=read_json(verify(p['legal_evidence'])); dev=read_json(verify(p['development_result']))
        screen=read_json(verify(p['screen_protocol']))
        independent=read_json(verify(p['blind_result'])) if p.get('blind_result') else None
        formal=read_json(verify(p['formal_result'])) if p.get('formal_result') else None
        if (stage=='no_joint_candidate')!=(not dev['candidate_admitted']):
            raise ValueError('Closure admission contradicts matched development')
        if (stage!='no_joint_candidate')!=bool(independent) or (stage=='formal_archived')!=bool(formal):
            raise ValueError('Required independent or formal evidence is missing')
        proof=validate_independence(p,independent) if independent else []
        attempts=terminal_attempts(p)
        pol=read_json(AUTONOMY/'policy.json'); used=s['budget_used']; old=p['baseline_budget']
        if JOB_LOCK.exists() or s['active_job'] or pol['budget']['executed_research_experiments_max']-used['executed_research_experiments'] < pol['stopping']['new_raw_research_runs_reserved_final']:
            raise ValueError('Protected job reserve or sole ownership failed')
        for key in ('cpu_job_wall_hours','gpu_job_wall_hours'):
            if pol['budget'][key+'_max']-used[key]<pol['budget'][key+'_reserved_final']:
                raise ValueError('Protected time reserve failed')
        budget={k:used[k]-old[k] for k in ('cpu_job_wall_hours','gpu_job_wall_hours','executed_research_experiments','new_workspace_artifacts_gib')}
        budget['cpu_job_wall_hours']+=(time.monotonic()-started)/3600
        cal=dev['calibration_and_selection']['calibration']; gain=cal['prediction_increase']
        lines=['# 合法反击、拿奖预测和选招分歧','',
            '## 原生证据','',
            f'上一轮 3,072 个完整来源中有 162 个触发。14 个双漏判正例有 {d["fully_replayed_BO3"]["unanimous_miss"]} 个完整重放。'
            '所有 2,592 个撤退基线采样预测精确复现。旧 22 个双漏判只用于交叉核对。','',
            f'跨两轮共有 {len(screen["witnesses"])} 个来源的固定前缀单步干预支持及时把多龙奇进化成多龙巴鲁托 ex。'
            '进化须在原生菜单可选，且仅在可见能量和牌面已提供拿奖路线时提前。后续操作仍由已修撤退回应决定。','',
            '## 同公开世界开发复核','',
            f'修复使拿奖预测升 {point(gain["point"])} 个百分点（95% 区间 {interval(gain["CI95"])}）。'
            f'相对撤退搜索有 {len(dev["paired_selection_disagreements"])} 个选招分歧，'
            f'其中 {len(dev["joint_source_ids"])} 个是真实拿奖且修复补回预测的同一来源。']
        if independent:
            c=independent['calibration']; z=independent['incremental_selection']; sel=independent['selection']; a=sel['all_opportunities']
            dx=z['point_and_CI_on_disagreements'].get('mixed',{}).get('point')
            gain=c['prediction_increase']; v=sel['point_and_CI_changed'].get('mixed',{}).get('point')
            joint=sum(u['joint_factual_positive_sources'] for u in proof)
            dual=sum(u['joint_from_dual_miss'] for u in proof)
            lines+=['','## 全新独立留出','',
                f'{independent["source_BO3"]:,} 个全新完整来源，{independent["paired_trigger_BO3"]} 个触发。真实拿奖 {rate(c["fact"]["point"])}，'
                f'撤退基线 {rate(c["prior"]["point"])}，进化修复后 {rate(c["corrected"]["point"])}。'
                f'同世界配对预测提升 {point(gain["point"])} 个百分点（95% 区间 {interval(gain["CI95"])}）。'
                f'剩余偏差 {point(c["corrected/bias"]["point"])} 个百分点（95% 区间 {interval(c["corrected/bias"]["CI95"])}）。','',
                f'相对撤退搜索有 {z["disagreement_BO3"]} 个选招分歧，其成对模拟单局终局差为 {point(dx)} 个百分点'
                f'（计入截断的 95% 区间 {interval(z["CI95_conservative"])}）。其中 {joint} 个事实拿奖来源也补回了模拟预测，'
                f'{dual} 个是撤退基线两种回应全部漏判。'
                f'全触发对撤退基线为 {point(a["corrected_vs_prior"]["point"])} 个百分点'
                f'（95% 区间 {interval(a["corrected_vs_prior"]["CI95"])}），'
                f'对冻结 A 为 {point(a["corrected_vs_A"]["point"])} 个百分点'
                f'（95% 区间 {interval(a["corrected_vs_A"]["CI95"])}）。','',
                f'在 {sel["changed_source_BO3"]} 个相对 A 改招的局面，模拟单局差 {point(v)} 个百分点'
                f'（计入截断的 95% 区间 {interval(sel["CI95_conservative"])}）。'
                f'对撤退基线的分歧覆盖 {z["by_opponent"]} 个对手，两个席位分别 {z["by_seat"].get("0",0)} 和 {z["by_seat"].get("1",0)} 场。']
            if independent['early_negative_calibration']:
                lines+=['','校准偏差整个区间仍在允许范围之外，触发预注册负向停止。']
        lines+=['',f'正式 BO3 {formal["BO3"] if formal else 0} 场。计费 CPU 作业 {budget["cpu_job_wall_hours"]:.2f} 小时，'
                   f'GPU {budget["gpu_job_wall_hours"]:.2f} 小时，普通作业 {budget["executed_research_experiments"]} 个。']
        doc=STUDY/'JOINT_PRIZE_REPORT.md'
        with doc.open('x',encoding='utf-8',newline='\n') as f:
            f.write('\n'.join(lines)+'\n')
        evidence={key:p[key] for key in ('protocol','audit','legal_evidence','screen_protocol','screen','development_result',
                         'blind_protocol','blind_interim_result','blind_tail_budget','blind_result','formal_result') if key in p}
        for item in evidence.values():
            verify(item)
        dest=STUDY/'JOINT_PRIZE_CLOSURE.json'
        atomic_json(dest,{'at':utcnow(),'status':stage,'report':ref(doc),'evidence':evidence,'attempts':attempts,
            'independent_source_integrity':proof,'fresh_independent_BO3':independent['source_BO3'] if independent else 0,
            'formal_BO3':formal['BO3'] if formal else 0,'actual_budget':budget,'archive_runtime':ref(Path(__file__))})
        with (AUTONOMY/'CURRENT_GOAL.md').open('a',encoding='utf-8',newline='\n') as f:
            f.write('\n联合复核封存。见 [报告](activations/HS4-hand-information-20261122/joint-prize-20261126/JOINT_PRIZE_REPORT.md) 和 '
                    '[封存收据](activations/HS4-hand-information-20261122/joint-prize-20261126/JOINT_PRIZE_CLOSURE.json)。\n')
        p.update(status='closed_'+stage,archive=ref(dest),report=ref(doc))
        publish(s,'CLOSED','Seal exact single mechanism, both independent gates and real compute usage',started,(doc,dest))
        print(json.dumps({'archive':p['archive'],'status':p['status'],'budget':budget}),flush=True)


if __name__=='__main__':
    main()
