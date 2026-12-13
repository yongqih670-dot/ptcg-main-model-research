"""Sealed, complete-BO3 inference for the tightened original-D guard."""
from collections import Counter,defaultdict
from pathlib import Path
import gzip
import json
import time

import numpy as np
from scipy.special import expit

from ptcg_lab.io import read_json
from scripts.hs4_register import ref,verify
from scripts.pb2_d_rule_report import realization
from scripts.pb2_d_tight_control import AUTONOMY,STUDY,book,load,publish,put


def residual(row,model):
    event=row['first_eligible_guard']
    if event is None: return 0.
    beta=model['weights']
    center=(float(expit(beta[0]+sum(a*b for a,b in zip(beta[1:],event['features'],strict=True))))
            if beta is not None else model['constant'])
    return row['win_strict']-center


def interval(samples):
    return np.quantile(samples,[.025,.975]).tolist()


def statistic(plan,accepted):
    n=plan['n_per_arm_opponent_seat']; summaries={}; cells=[]
    groups=defaultdict(list)
    for row in accepted:
        t=row['task']; groups[t['arm'],t['opponent'],t['seat']].append(row)
    complete=len(accepted)==plan['n_complete_fixed'] and len(groups)==32 and {len(rs) for rs in groups.values()}=={n}
    rng=np.random.default_rng(202612088610); reps=20_000
    stochastic={}; averages={}
    for arm in ('D','TIGHT'):
        official=[]; adjusted=[]; count=Counter(); eligible=0; group_readouts=[]
        for (a,o,s),rows in sorted(groups.items()):
            if a!=arm: continue
            m=len(rows); wins=sum(r['win_strict'] for r in rows)
            hit=sum(r['first_eligible_guard'] is not None for r in rows); eligible+=hit
            cells.append({'arm':arm,'opponent':o,'physical_seat':s,'complete_BO3':m,'first_hits':hit,
                          'win_strict':wins,'wins_after_first_hit':sum(r['win_strict'] for r in rows if r['first_eligible_guard'])})
            count.update(r['bo3_result'] for r in rows)
            if complete:
                h=Counter(residual(r,plan['frozen_public_prognostic']) for r in rows)
                support=np.array(list(h)); probability=np.array(list(h.values()))/m
                official.append(rng.binomial(m,wins/m,size=reps)/m)
                adjusted.append((rng.multinomial(m,probability,size=reps)@support)/m)
                group_readouts.append([wins/m,float(probability@support)])
        total=sum(count.values())
        summaries[arm]={'n':total,'wins':count['win'],'draws':count['draw'],'losses':count['loss'],'strict_rate':
                        count['win']/total if total else None,'first_hit_BO3':eligible,
                        'first_hit_rate':eligible/total if total else None}
        if complete:
            averages[arm]=np.mean(group_readouts,axis=0); stochastic[arm]=[np.mean(x,axis=0) for x in (official,adjusted)]
    results={}
    if complete:
        points=averages['TIGHT']-averages['D']
        for name,i in (('ordinary',0),('primary_trigger_adjusted',1)):
            boot=stochastic['TIGHT'][i]-stochastic['D'][i]; lo,hi=interval(boot)
            results[name]={'point':float(points[i]),'CI95':[lo,hi],
              'direction':'gain' if lo>0 else 'loss' if hi<0 else 'unresolved',
              'gain_at_least_0p1_point_supported':lo>.001,'loss_at_least_0p1_point_supported':hi<-.001,
              'gain_of_0p1_point_excluded':hi<.001,'loss_of_0p1_point_excluded':lo>-.001}
    return complete,summaries,results,cells


def verify_effects(accepted,plan):
    from scripts.pb2_d_tight_actor import offered
    linked=[]; counts=defaultdict(Counter); reasons=defaultdict(Counter); fallback=[]
    for row in accepted:
        t=row['task']; arm=t['arm']; c=counts[arm]; hit=row['first_eligible_guard']
        # Compact no-trigger sources preserve their full official score and
        # rule ledger, so mechanical fallbacks have the complete denominator.
        if hit and not row.get('source'):
            raise ValueError('A triggered series has no required official replay')
        serie=read_json(verify(row['series'])); d,=serie['policy_diagnostics'][t['seat']]
        proof=d['rule_counts']; events=d['rule_events']
        qualifying=[e for e in events if e.get('tight_eligible')]
        if len(qualifying)!=proof.get('tight_eligible_effects',0) or bool(qualifying)!=bool(hit):
            raise ValueError('First qualifying native trigger does not match the official proof ledger')
        for e in events:
            if e['kind']=='KO' and e['proof']['status']=='fallback': reasons[arm][e['proof']['reason']]+=1
            if e['kind']=='KO' and e['overrides'] and (arm!='TIGHT' or not e.get('tight_eligible') or not offered(e['proof'])):
                raise ValueError('An official action was altered outside the narrower frozen condition')
        changed=proof.get('ko_changed_effects',0)
        if changed and not hit:
            raise ValueError('No change is permitted before the first eligible native root')
        c.update(eligible_effects=len(qualifying),changed_effects=changed,changed_BO3=bool(changed),
                 changed_prompts=proof.get('ko_changed_prompts',0),live_safety_fallback=proof.get('ko_live_fallback',0),
                 unconsumed_program=proof.get('ko_live_incomplete_target_program',0))
        if proof.get('ko_fallback') or proof.get('ko_live_fallback') or proof.get('ko_live_incomplete_target_program'):
            fallback.append({'source':row.get('source'),'official_series':row['series'],'slot':t['id'],'arm':arm,'rule_counts':proof})
        if changed: linked.append({**row,'series':serie})
    return {'scoped_rule_counts':{a:dict(v) for a,v in counts.items()},'proof_fallback_reasons':
            {a:dict(v) for a,v in reasons.items()},'retained_fallbacks':fallback,
            'observed_official_action_replay_audit':realization(linked)}


def percent(x):return f'{100*x:.3f}%'


def delta(x):
    a,b=x['CI95']; return f"{100*x['point']:+.3f} [{100*a:+.3f}, {100*b:+.3f}]"


def rendered(result):
    n=result['done']; arms=result['arm_summary']; e=result['effects']; traces=result['public_scope']; power=result['historical_power']
    text=['# 原版 PB2-D 收紧保击倒规则正式 BO3','',
          f"正式完成 {n:,} 场完整 BO3，原版与收紧规则各按同一冻结八对手和两席位配置。旧 5,600 场裸 D 的触发率 {100*power['coverage_fraction']:.2f}%，按小局收益折算的整场规划情景为 {100*power['chosen_target_BO3_effect_fraction']:+.3f} 个百分点。正式成绩来自新的真实完整 BO3。",
          '', '| 组别 | 胜／平／负 | 严格胜率 | 首次触发场数／覆盖率 | 实际改招场数／效果数 |','|---|---:|---:|---:|---:|']
    for a,nm in (('D','冻结裸 PB2-D'),('TIGHT','收紧保击倒')):
        r=arms[a]; v=traces['scoped_rule_counts'].get(a,{})
        text.append(f"| {nm} | {r['wins']:,}／{r['draws']:,}／{r['losses']:,} | {percent(r['strict_rate']) if r['n'] else '—'} | {r['first_hit_BO3']:,}／{percent(r['first_hit_rate']) if r['n'] else '—'} | {v.get('changed_BO3',0):,}／{v.get('changed_effects',0):,} |")
    if e:
        primary=e['primary_trigger_adjusted']; meaning={'gain':'有改善证据','loss':'有退步证据','unresolved':'方向未定'}[primary['direction']]
        text.extend(['',f"主要对照为正式 BO3 胜率差，经首次触发和冻结公开协变量调整后为 **{delta(primary)} 个百分点**。分层区间为 95%。{meaning}。普通分层胜率差为 {delta(e['ordinary'])} 个百分点。"])
        practical=[]
        if primary['gain_of_0p1_point_excluded']: practical.append('区间排除达到 +0.10 点的收益')
        if primary['loss_of_0p1_point_excluded']: practical.append('区间排除达到 −0.10 点的退步')
        if primary['gain_at_least_0p1_point_supported']: practical.append('区间支持至少 +0.10 点收益')
        if primary['loss_at_least_0p1_point_supported']: practical.append('区间支持至少 −0.10 点退步')
        if practical: text.append('。'.join(practical)+'。')
    else:
        text.extend(['',f"{len(result['unfilled_fixed_slots'])} 个固定槽缺少合格完整 BO3；冻结的正式推断条件尚未满足。"])
    b=result['attempt_fates']; a=traces['observed_official_action_replay_audit']
    text.extend(['',f"回查 {a['changed_series']:,} 场完整原生回放的 {a['matched_prompts'].get('KO',0):,} 次提交选项，核实实际命中。首次触发与胜负在整场级记账。技术失败 {b.get('technical_failure',0)}，受中断已启动尝试 {b.get('technical_interruption',0)}，策略协议失败 {b.get('policy_protocol_failure',0)}，接受补跑 {result['accepted_replacements']}。",
          '',f"实际 CPU 作业墙钟 {result['actual_cost']['cpu_job_wall_hours']:.2f} 小时。规则只改变保留原全部击倒目标并即时多拿奖的分配。其它策略和原始原生 BO3 参数固定。",
          '', '[样本量测算](BO3_SAMPLE_SIZE_AND_TRIGGER_CENSUS.json) · [赛前预注册](PREREGISTRATION.json) · [逐场回执、区间、分格和回退](FINAL_RESULT.json)',''])
    return '\n'.join(text)


def seal(state,phase,plan,ledger):
    start=time.monotonic(); accepted=[r for _,r in sorted(ledger.done.items())]
    complete,arms,effects,cells=statistic(plan,accepted)
    trace=verify_effects(accepted,plan)
    index=STUDY/'ATTEMPT_INDEX.jsonl.gz'
    def originals():
        for _,rs in sorted(ledger.attempts.items()):
            for _,r in sorted(rs.items()): yield r
    if index.exists():
        with gzip.open(index,'rt',encoding='utf8') as f:
            if any(a!=b for a,b in zip(map(json.loads,f),originals(),strict=True)):
                raise ValueError('Recovered linked attempt index failed exact identity')
    else:
        tmp=index.with_suffix('.partial')
        with gzip.open(tmp,'wt',encoding='utf8',compresslevel=4) as f:
            for r in originals(): f.write(json.dumps(r,separators=(',',':'))+'\n')
        tmp.replace(index)
    book(state,index); state['budget_used']['cpu_job_wall_hours']+=(time.monotonic()-start)/3600
    power=load(phase,'power')
    result={'frozen_plan':phase['formal_plan'],'historical_power':{k:power[k] for k in ('coverage_fraction','chosen_target_BO3_effect_fraction')},
           'done':len(accepted),'complete_scientific_comparison':complete,'arm_summary':arms,'effects':effects,'cells':cells,
           'public_scope':trace,'run_receipts':phase['runs'],'attempt_index':ref(index),'analysis_code':ref(Path(__file__).resolve()),
           'unfilled_fixed_slots':[t for i,t in ledger.slots.items() if i not in ledger.done],
           'attempt_fates':dict(Counter(r['status'] for a in ledger.attempts.values() for r in a.values())),
           'accepted_replacements':sum(r['attempt']>1 for r in accepted),
           'actual_cost':{k:v-phase['initial_budget'].get(k,0) for k,v in state['budget_used'].items() if isinstance(v,(int,float))}}
    put(state,phase,'result','FINAL_RESULT.json',result,'result_sealed','Write the formal comparison report')
    report=STUDY/'FINAL_REPORT.md'; report.write_text(rendered(result),encoding='utf8'); book(state,report)
    phase['report']=ref(report); phase['decision']=phase['result']
    with (AUTONOMY/'CURRENT_GOAL.md').open('a',encoding='utf8') as f:
        main=delta(effects['primary_trigger_adjusted']) if effects else '正式比较无效'
        f.write(f'\n\n### PB2-D 收紧保击倒正式 BO3\n\n验收 {len(accepted):,} 场。主要胜率差（百分点）{main}。见[结果]({report.relative_to(AUTONOMY).as_posix()})。\n')
    publish(state,phase,'archived','The fixed narrowed-guard official BO3 evaluation is sealed')
    verify(phase['report']); print(phase['report'],arms,effects,flush=True)
