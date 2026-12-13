"""Whole-BO3 inference and rule-exposure accounting for the four fixed arms."""
from collections import Counter, defaultdict

import numpy as np

from scripts.hs4_register import ref, verify
from scripts.pb2_d_rule_control import AUTONOMY, STUDY, bind, book, load, publish, rows_for
from scripts.pb2_d_rule_overlay import ARMS
from scripts.pb2_d_rule_worker import load_gzip

ARM_LABEL={'D':'裸 PB2-D','KO':'D + 保关键击倒','ENERGY':'D + 补前排能量','BOTH':'D + 两条规则'}


def diagnostics(row):
    diag,=row['series']['policy_diagnostics'][row['task']['seat']]
    return diag


def realization(rows):
    """Independently match every logged override to an action sent in the native replay."""
    total=Counter(); audited=[]
    for r in rows:
        expected=[]
        for event in diagnostics(r)['rule_events']:
            if event['kind']=='KO':
                expected.extend(('KO', a['at'], 14, a['sent']) for a in event['overrides'])
            elif event['changed']:
                expected.append(('ENERGY',event['at'],0,event['offer']['action']))
        if not expected: continue
        ep=load_gzip(verify(r['source'])); seat=r['task']['seat']; steps=ep['steps']; found=[]
        cursor=0
        for i, nodes in enumerate(steps[:-1]):
            if cursor==len(expected): break
            node=nodes[seat]; view=node['observation']
            if node['status']!='ACTIVE' or not view.get('select'): continue
            current=view['current']; name,stamp,context,sent=expected[cursor]
            here=[current['round'],current['turn'],current['turnActionCount']]
            if here!=stamp or view['select']['context']!=context: continue
            got=steps[i+1][seat]['action']
            if isinstance(got,dict): got=got['action']
            if got!=sent: continue
            total[name]+=1; found.append({'rule':name,'step':i,'sent':sent}); cursor+=1
        if cursor!=len(expected):
            raise ValueError(f'Logged overrides do not match the exact official replay for {r["task"]["id"]}')
        audited.append({'slot':r['task']['id'],'source':r['source'],'overrides':found})
    return {'matched_prompts':dict(total),'changed_series':len(audited),'sources':audited}


def exposure(rows):
    totals=Counter(); series=Counter(); reasons=Counter()
    for r in rows:
        diag=diagnostics(r); stats=diag['rule_counts']; totals.update(stats)
        for key,value in stats.items(): series[key]+=value>0
        ko=[]; energy=[]; sequence=[]
        for event in diag['rule_events']:
            if event['kind']=='KO':
                if event['proof']['status']=='fallback': reasons[event['proof']['reason']]+=1
                if event['overrides']:
                    ko.extend(tuple(a['at']) for a in event['overrides']); sequence.append('KO')
            elif event['changed']:
                energy.append(tuple(event['at'])); sequence.append('ENERGY')
        if ko and energy:
            series['both_changed_same_BO3']+=1
            series['both_changed_same_small_game']+=bool({k[0] for k in ko}&{e[0] for e in energy})
            series['both_changed_in_same_turn']+=bool({k[:2] for k in ko}&{e[:2] for e in energy})
            series['first_KO_then_ENERGY' if sequence[0]=='KO' else 'first_ENERGY_then_KO']+=1
    return {'event_count':dict(totals),'BO3_count':dict(series),'fallback_reasons':dict(reasons)}


def summarize(rows):
    grouped=defaultdict(list)
    for r in rows:
        t=r['task']; grouped[t['arm'],t['opponent'],t['seat']].append(r)
    rng=np.random.default_rng(202612074579)
    boot={}; summaries={}; by_cell=[]
    valid=len(rows)==1024 and len(grouped)==64 and {len(v) for v in grouped.values()}=={16}
    for arm in ARMS:
        r=[x for x in rows if x['task']['arm']==arm]
        counts=Counter(x['series']['result'] for x in r); n=len(r)
        stats=exposure(r)
        summ={'complete_BO3':n,'wins':counts['win'],'draws':counts['draw'],'losses':counts['loss'],
              'strict_win_point':counts['win']/n if n else None,
              'half_draw_point':(counts['win']+.5*counts['draw'])/n if n else None,
              'rule_exposure':stats}
        samples=[]
        for (a,o,s),cell in sorted(grouped.items()):
            if a!=arm: continue
            c=Counter(t['series']['result'] for t in cell)
            w=np.array([c['win'],c['draw'],c['loss']]); n_cell=len(cell)
            by_cell.append({'arm':a,'opponent':o,'seat':s,'n':n_cell,'win':int(w[0]),'draw':int(w[1]),'loss':int(w[2]),
                            **exposure(cell)})
            if valid: samples.append(rng.multinomial(n_cell,w/n_cell,20_000)/n_cell)
        if valid:
            boot[arm]=np.mean(samples,axis=0)
            summ['strict_win_CI95']=np.quantile(boot[arm][:,0],[.025,.975]).tolist()
        summaries[arm]=summ
    effects={}
    if valid:
        def summary(terms):
            delta=sum(coef*boot[arm] for coef,arm in terms)
            strict=sum(coef*summaries[arm]['strict_win_point'] for coef,arm in terms)
            half=sum(coef*summaries[arm]['half_draw_point'] for coef,arm in terms)
            return {'strict_win_point':strict,'strict_win_CI95':np.quantile(delta[:,0],[.025,.975]).tolist(),
                    'half_draw_point':half,'half_draw_CI95':np.quantile(delta[:,0]+.5*delta[:,1],[.025,.975]).tolist()}
        for treatment in ('BOTH','KO','ENERGY'):
            effects[treatment+'_minus_D']=summary(((1,treatment),(-1,'D')))
        effects['interaction_descriptive']=summary(((1,'BOTH'),(-1,'KO'),(-1,'ENERGY'),(1,'D')))
    return valid,summaries,effects,by_cell


def p(v):
    return f'{100*v:.2f}%'


def gain(effect):
    x=effect['strict_win_point']; a,b=effect['strict_win_CI95']
    return f'{100*x:+.2f} [{100*a:+.2f}, {100*b:+.2f}]'


def conclusion(effect):
    a,b=effect['strict_win_CI95']; point=effect['strict_win_point']
    if b<-.05: return '区间支持至少 5 个百分点的退步。'
    if b<0: return '区间低于零，存在退步证据。'
    if a>0: return '区间高于零，有正向证据。'
    if point>0: return '点估计为正，区间跨零，方向未定。'
    return '区间包含零，小幅收益或退步均未定。'


def archive(state,phase):
    plan=load(phase,'formal_binding'); terminal=rows_for(phase,'formal')
    promised={r['id']:r for r in plan['schedule']}
    if len(terminal)!=1024 or {r['task']['id']:r['task'] for r in terminal}!=promised:
        raise ValueError('The result receipts do not cover the complete registered slot schedule')
    rows=[r for r in terminal if 'series' in r]
    for key,forbidden in (('episode_id',()),('trajectory',plan['excluded_visible_trajectories'])):
        bag={r[key] for r in rows}
        if len(bag)!=len(rows) or bag.intersection(forbidden):
            raise ValueError(f'The finished full-BO3 identifiers overlap {key}')
    if {diagnostics(r)['actor_observation_trace_sha256'] for r in rows}.intersection(plan['excluded_actor_observation_traces']):
        raise ValueError('At least one completed source matches a previously archived actor trajectory')
    for r in rows:
        t=r['task']; row=r['series']; d=diagnostics(r)['rule_counts']
        if row['identities'][t['seat']]['model_sha256']!=plan['D']['model_sha256'] or row['identities'][t['seat']]['rule_arm']!=t['arm']:
            raise ValueError('A finished BO3 does not use the registered arms and original D weights')
        if (not ARMS[t['arm']][0] and d.get('ko_changed_prompts')) or (not ARMS[t['arm']][1] and d.get('energy_changed')):
            raise ValueError('An arm intervened outside its assigned rules')
    valid,stats,effects,strata=summarize(rows)
    applied=realization(rows)
    bad=[r for r in terminal if 'series' not in r]
    costs={k:v-phase['initial_budget'].get(k,0) for k,v in state['budget_used'].items() if isinstance(v,(float,int))}
    bind(state,phase,'result','FINAL_RESULT.json',{
        'protocol':phase['formal_binding'],'complete_normal_arms':valid,'run_receipts':phase['runs'],
        'complete_BO3':len(rows),'failed_slots':bad,'technical_retried_slots':sum(r['attempt']>1 for r in rows),
        'arm_summary':stats,'strict_and_half_point_differences':effects,'opponent_seat_cells':strata,
        'independent_official_override_trace_check':applied,
        'primary':'BOTH_minus_D','formal_all_arms_verified':valid,'actual_cost':costs,
        'no_native_seed_pairing':True,'no_training_promotion_sampling_extension':True,
    },'result_sealed','Render the fixed four-arm BO3 report')
    report=STUDY/'FINAL_REPORT.md'
    text=['# 原版 PB2-D 两条公开规则的四组 BO3 小测','',
          '四组共用原版 PB2-D 权重、牌表和记忆，采用相同八对手面板与席位配额。规则只使用出招时可见的信息。使用原生引擎核验关键击倒和能量支付，正式统计按完整 BO3。',
          '', '| 组别 | 完整场 | 胜 | 平 | 负 | 严格胜率 | 平计半分 |','|---|---:|---:|---:|---:|---:|---:|']
    for a,r in stats.items():
        text.append(f"| {ARM_LABEL[a]} | {r['complete_BO3']} | {r['wins']} | {r['draws']} | {r['losses']} | {p(r['strict_win_point']) if r['strict_win_point'] is not None else '—'} | {p(r['half_draw_point']) if r['half_draw_point'] is not None else '—'} |")
    if valid:
        text.extend(['','| 比较 | 严格胜率差（百分点及 95% 区间） | 读出 |','|---|---:|---|'])
        for a in ('BOTH','KO','ENERGY'):
            e=effects[a+'_minus_D']; text.append(f'| {ARM_LABEL[a]} 对裸 D | {gain(e)} | {conclusion(e)} |')
        text.extend(['',f"描述性交互为 {gain(effects['interaction_descriptive'])} 个百分点。各组在对手和席位内以完整 BO3 独立重抽，原生随机种子未暴露。"])
    else:
        text.extend(['',f'有 {len(bad)} 个登记槽未产出正常 BO3。保留失败回执与分母，本轮的完整四臂比较无效。'])
    text.extend(['','| 组别 | 击倒适用数／场数 | 击倒改选效果／场数 | 贴能适用数／场数 | 贴能改选数／场数 | 两条都改过的场数 | 击倒安全回退／场数 |',
                 '|---|---:|---:|---:|---:|---:|---:|'])
    for a,r in stats.items():
        e=r['rule_exposure']['event_count']; b=r['rule_exposure']['BO3_count']
        def fmt(k): return f'{e.get(k,0)}／{b.get(k,0)}'
        text.append(f"| {ARM_LABEL[a]} | {fmt('ko_applicable')} | {fmt('ko_changed_effects')} | {fmt('energy_applicable')} | {fmt('energy_changed')} | {b.get('both_changed_same_BO3',0)} | {fmt('ko_fallback')} |")
    b=stats['BOTH']['rule_exposure']['BO3_count']
    text.extend(['',f"两条改选均发生时，同小局 {b.get('both_changed_same_small_game',0)} 场，同回合 {b.get('both_changed_in_same_turn',0)} 场。按首次改选排序，先击倒后贴能 {b.get('first_KO_then_ENERGY',0)} 场，先贴能后击倒 {b.get('first_ENERGY_then_KO',0)} 场。击倒改选按完整效果去重。各列的场数以该组全部完整场为分母。关闭的规则仍计算适用机会。",
          '',f"所有改选均已回查官方原生回放。共核对 {applied['changed_series']} 场，击倒改选选项 {applied['matched_prompts'].get('KO',0)} 次，贴能改选 {applied['matched_prompts'].get('ENERGY',0)} 次。",
          '',f"实际消耗 {costs['cpu_job_wall_hours']:.2f} CPU 作业墙钟小时。正式范围固定为每组 256 场。",'',
          '[预注册与验收](PREREGISTRATION.json) · [逐场回执、分格结果和未覆盖原因](FINAL_RESULT.json)',''])
    report.write_text('\n'.join(text),encoding='utf-8')
    with (AUTONOMY/'CURRENT_GOAL.md').open('a',encoding='utf-8') as handle:
        path=report.relative_to(AUTONOMY).as_posix()
        diff=gain(effects['BOTH_minus_D']) if valid else '完整比较无效'
        handle.write(f'\n\n### 原版 PB2-D 两条公开规则小测\n\n{len(rows)} 场正常 BO3。组合相对裸 D 的严格胜率差 {diff}。见[归档]({path})。\n')
    phase['report']=ref(report); phase['decision']=phase['result']; book(state,report)
    publish(state,phase,'archived','The fixed four-arm complete BO3 comparison is sealed')
    verify(phase['report'])
    print(phase['report'],{a:(r['wins'],r['draws'],r['losses']) for a,r in stats.items()}, effects,flush=True)
