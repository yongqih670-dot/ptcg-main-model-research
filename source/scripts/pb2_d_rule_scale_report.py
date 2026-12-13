"""Independent complete-BO3 analysis for the fixed four-arm replication."""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import time

import numpy as np

from ptcg_lab.io import read_json
from scripts.hs4_register import ref, verify
from scripts.pb2_d_rule_control import book
from scripts.pb2_d_rule_overlay import ARMS
from scripts.pb2_d_rule_report import ARM_LABEL, diagnostics, exposure, realization
from scripts.pb2_d_rule_scale_control import AUTONOMY, STUDY, publish, put

CONTRASTS={
    'BOTH_minus_D':(('BOTH',1),('D',-1)),
    'KO_minus_D':(('KO',1),('D',-1)),
    'ENERGY_minus_D':(('ENERGY',1),('D',-1)),
    'KO_minus_ENERGY':(('KO',1),('ENERGY',-1)),
    'interaction':(('BOTH',1),('KO',-1),('ENERGY',-1),('D',1)),
}
ENDPOINTS=('BOTH_minus_D','KO_minus_D','ENERGY_minus_D','KO_minus_ENERGY')
LABELS={'KO_minus_ENERGY':'仅击倒 − 仅贴能','interaction':'组合 − 仅击倒 − 仅贴能 + 裸 D',
        **{f'{a}_minus_D':f'{ARM_LABEL[a]} − 裸 D' for a in ('BOTH','KO','ENERGY')}}


def run_statistics(rows):
    groups=defaultdict(list)
    for r in rows:
        t=r['task']; groups[t['arm'],t['opponent'],t['seat']].append(r)
    valid=len(rows)==22400 and len(groups)==64 and {len(cell) for cell in groups.values()}=={350}
    data=defaultdict(list)
    for row in rows:
        data[row['task']['arm']].append(row)
    rng=np.random.default_rng(202612075691)
    means={}; reps={}; cells=[]; stats={}; contrasts={}
    for arm in ARMS:
        arm_rows=data[arm]
        w=Counter(r['series']['result'] for r in arm_rows); n=len(arm_rows)
        live=exposure(arm_rows)
        stats[arm]={'n':n,'win':w['win'],'draw':w['draw'],'loss':w['loss'],
                    'win_rate':w['win']/n if n else None,
                    'half_draw_score':(w['win']+.5*w['draw'])/n if n else None,'public_exposure':live}
        samples=[]; points=[]
        for (a,o,s),g in sorted(groups.items()):
            if a!=arm: continue
            c=Counter(r['series']['result'] for r in g)
            w=np.array([c['win'],c['draw'],c['loss']]); m=len(g)
            cells.append({'arm':a,'opponent':o,'seat':s,'n':m,'win':int(w[0]),'draw':int(w[1]),'loss':int(w[2]),
                          'rules':exposure(g)})
            if valid:
                points.append(w/m); samples.append(rng.multinomial(m,w/m,20_000)/m)
        if valid:
            means[arm]=np.mean(points,axis=0)
            reps[arm]=np.mean(samples,axis=0)
            stats[arm]['strict_win_CI95']=np.quantile(reps[arm][:,0],[.025,.975]).tolist()
    if valid:
        for name, design in CONTRASTS.items():
            x=sum(factor*means[arm] for arm,factor in design)
            draws=sum(factor*reps[arm] for arm,factor in design)
            row={'strict_delta':float(x[0]),'strict_CI95':np.quantile(draws[:,0],[.025,.975]).tolist(),
                 'half_draw_score_delta':float(x[0]+.5*x[1]),
                 'half_draw_CI95':np.quantile(draws[:,0]+.5*draws[:,1],[.025,.975]).tolist()}
            secondary=name in ENDPOINTS[1:]
            if secondary:
                row['secondary_family_CI9833']=np.quantile(draws[:,0],[.05/6,1-.05/6]).tolist()
            interval=row['secondary_family_CI9833'] if secondary else row['strict_CI95']
            lo,hi=interval
            row.update(direction='improvement' if lo>0 else 'regression' if hi<0 else 'unresolved',
                       improvement_at_least_5pp=lo>.05, regression_at_least_5pp=hi<-.05,
                       excludes_improvement_5pp=hi<.05, excludes_regression_5pp=lo>-.05)
            contrasts[name]=row
    return valid,stats,contrasts,cells


def regularize_accepted(plan, ledger):
    output=[]
    for key,r in sorted(ledger.done.items()):
        t=r['task']; item={**r,'series':read_json(verify(r['series']))}
        s=item['series']; d=diagnostics(item)['rule_counts']
        identity=s['identities'][t['seat']]
        if (identity['model_sha256']!=plan['D']['model_sha256'] or identity['rule_arm']!=t['arm']
            or (not ARMS[t['arm']][0] and d.get('ko_changed_prompts'))
            or (not ARMS[t['arm']][1] and d.get('energy_changed'))):
            raise ValueError(f'A valid source differs from its assigned intervention: {key}')
        output.append(item)
    return output


def format_ci(interval):
    return '['+', '.join(f'{100*x:+.2f}' for x in interval)+']'


def magnitude(effect):
    d={'improvement':'有改善证据','regression':'有退步证据','unresolved':'方向未定'}[effect['direction']]
    if effect['improvement_at_least_5pp']:
        return d+'，区间支持超过 5 点的收益'
    if effect['regression_at_least_5pp']:
        return d+'，区间支持超过 5 点的退步'
    if effect['excludes_improvement_5pp'] and effect['excludes_regression_5pp']:
        return d+'，可排除正负 5 点'
    if effect['excludes_improvement_5pp']:
        return d+'，可排除收益达到 5 点'
    if effect['excludes_regression_5pp']:
        return d+'，可排除退步达到 5 点'
    return d+'，5 点幅度仍未排除'


def report_text(result):
    body=['# 原版 PB2-D 两条公开规则独立扩大复验','',
          '四组共用冻结 PB2-D 权重、原始牌表、八个冻结对手和两席位。每个对手／席位格计划每组 350 场。前次 256 场／组完全排除。原生随机种子未开放，按非配对完整 BO3 分层重抽。','',
          '| 组别 | 完整场 | 胜／平／负 | 严格胜率 | 平计半分得分 |','|---|---:|---:|---:|---:|']
    valid=result['all_normal_slots_complete']
    for a,r in result['arm_summary'].items():
        p=f"{100*r['win_rate']:.2f}%" if r['n'] else '—'
        q=f"{100*r['half_draw_score']:.2f}%" if r['n'] else '—'
        body.append(f"| {ARM_LABEL[a]} | {r['n']} | {r['win']}／{r['draw']}／{r['loss']} | {p} | {q} |")
    e=result['contrasts']
    if valid:
        body.extend(['','| 胜率差（百分点） | 点估计 | 95% 区间 | 三项次要对比同时区间 | 结论 |',
                     '|---|---:|---:|---:|---|'])
        for k in ENDPOINTS:
            v=e[k]; adjusted=format_ci(v['secondary_family_CI9833']) if k in ENDPOINTS[1:] else '—'
            body.append(f"| {LABELS[k]} | {100*v['strict_delta']:+.2f} | {format_ci(v['strict_CI95'])} | {adjusted} | {magnitude(v)} |")
        x=e['interaction']
        body.extend(['',f"描述性交互 {100*x['strict_delta']:+.2f} 点，95% 区间 {format_ci(x['strict_CI95'])}。次要对比按三项同时区间判断，单开间优劣使用直接对比。"])
    else:
        body.extend(['',f"{len(result['unfilled_slots'])} 个固定槽位未得到正常完整 BO3。保留全量失败凭据，正式四臂推断不成立。"])
    body.extend(['','| 组别 | 击倒适用次数／场 | 击倒改选效果／场 | 贴能适用次数／场 | 贴能改选次数／场 | 两条都改过的场 | 机械核验回退次数／场 |',
                 '|---|---:|---:|---:|---:|---:|---:|'])
    for arm,r in result['arm_summary'].items():
        x=r['public_exposure']; n=x['event_count']; b=x['BO3_count']
        def f(key): return f'{n.get(key,0)}／{b.get(key,0)}'
        body.append(f"| {ARM_LABEL[arm]} | {f('ko_applicable')} | {f('ko_changed_effects')} | {f('energy_applicable')} | {f('energy_changed')} | {b.get('both_changed_same_BO3',0)} | {f('ko_fallback')} |")
    both=result['arm_summary']['BOTH']['public_exposure']['BO3_count']
    trace=result['realized_action_replays']; costs=result['actual_cost']; fails=result['attempt_status']
    body.extend(['',f"组合组两条规则同小局改选 {both.get('both_changed_same_small_game',0)} 场，同回合 {both.get('both_changed_in_same_turn',0)} 场。按实际首改顺序，击倒先于贴能 {both.get('first_KO_then_ENERGY',0)} 场，贴能先于击倒 {both.get('first_ENERGY_then_KO',0)} 场。场数分母包括所有正常完整场。规则关闭时仍记影子适用。",
                 '',f"回查 {trace['changed_series']:,} 场官方原生回放，逐一匹配 {trace['matched_prompts'].get('KO',0):,} 次击倒分配改选和 {trace['matched_prompts'].get('ENERGY',0):,} 次贴能改选。按完整效果核算击倒改选。",
                 '',f"技术失败 {fails.get('technical_failure',0)} 个，受中断的已启动尝试 {fails.get('technical_interruption',0)} 个，策略协议失败 {fails.get('policy_protocol_failure',0)} 个，最终接受的第二次尝试 {result['accepted_replacements']} 个。CPU 作业墙钟消耗 {costs['cpu_job_wall_hours']:.2f} 小时。",
                 '', '[预注册与赛程](PREREGISTRATION.json) · [完整结果与原始回执](FINAL_RESULT.json)', ''])
    return '\n'.join(body)


def archive(state,phase,plan,ledger):
    started=time.monotonic()
    rows=regularize_accepted(plan,ledger)
    valid,stats,effects,cells=run_statistics(rows)
    act=realization(rows)
    attempt_index=STUDY/'ATTEMPT_INDEX.jsonl.gz'
    def index_rows():
        for i, rs in sorted(ledger.attempts.items()):
            for _,r in sorted(rs.items()):
                yield r
    recovery=None
    if attempt_index.exists():
        # This immutable index can outlive a failed final rendering. Reuse it
        # only after checking every record against the accepted raw receipts.
        with gzip.open(attempt_index,'rt',encoding='utf8') as f:
            if any(a!=b for a,b in zip(map(json.loads,f),index_rows(),strict=True)):
                raise ValueError('Existing attempt index differs from the accepted raw receipts')
        last_ticket=verify(phase['runs'][-1]['attempt'])
        elapsed=max(0.,attempt_index.stat().st_mtime-last_ticket.stat().st_mtime)
        recovery={'retained_existing_attempt_index':ref(attempt_index),'prior_archive_seconds_from_file_times':elapsed}
    else:
        temp=attempt_index.with_suffix('.partial')
        with gzip.open(temp,'wt',encoding='utf8',compresslevel=4) as f:
            for r in index_rows():
                f.write(json.dumps(r,ensure_ascii=False,separators=(',',':'))+'\n')
        temp.replace(attempt_index)
    book(state,attempt_index)
    elapsed=time.monotonic()-started+(recovery['prior_archive_seconds_from_file_times'] if recovery else 0.)
    state['budget_used']['cpu_job_wall_hours']+=elapsed/3600
    cost={k:v-phase['initial_budget'].get(k,0) for k,v in state['budget_used'].items() if isinstance(v,(float,int))}
    result={'preregistration':phase['protocol'],'analysis_runtime':ref(Path(__file__).resolve()),
            'sole_controller_job_receipts':phase['runs'],'per_attempt_index':ref(attempt_index),
            'archive_recovery':recovery,
            'complete_BO3':len(rows),'all_normal_slots_complete':valid,
            'unfilled_slots':[t for i,t in ledger.slots.items() if i not in ledger.done],
            'attempt_status':dict(Counter(r['status'] for rs in ledger.attempts.values() for r in rs.values())),
            'accepted_replacements':sum(r['attempt']==2 for r in ledger.done.values()),
            'realized_action_replays':act,'arm_summary':stats,'contrasts':effects,'cells':cells,'actual_cost':cost,
            'small_study_not_pooled':True,'native_rng_not_paired':True,'no_extra_training_or_promotion':True}
    put(state,phase,'result','FINAL_RESULT.json',result,'result_sealed','Write the complete frozen comparison report')
    report=STUDY/'FINAL_REPORT.md'; report.write_text(report_text(result),encoding='utf8'); book(state,report)
    with (AUTONOMY/'CURRENT_GOAL.md').open('a',encoding='utf8') as f:
        relative=report.relative_to(AUTONOMY).as_posix()
        main=f"{100*effects['BOTH_minus_D']['strict_delta']:+.2f} 点" if valid else '完整四组推断无效'
        f.write(f'\n\n### PB2-D 两条公开规则 5,600 场／组扩大复验\n\n共 {len(rows):,} 场独立完整 BO3，组合相对裸 D 的严格胜率差 {main}。详见[归档]({relative})。\n')
    phase['report']=ref(report); phase['decision']=phase['result']
    publish(state,phase,'archived','The prespecified 22,400-slot independent replication is sealed')
    verify(phase['report'])
    print(phase['report'],{a:(v['win'],v['draw'],v['loss']) for a,v in stats.items()},effects,flush=True)
