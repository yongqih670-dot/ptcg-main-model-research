"""Archive factual conversion, conditional counterfactuals and the holdout decision."""
from collections import Counter

from scripts.hs4_register import ref,verify
from scripts.pb2_d_rule_followup_control import AUTONOMY,STUDY,book,load,publish,put,rows
from scripts.pb2_d_rule_followup_study import CONDITIONS,analyzed,qualified

LABELS={'energy_all':'贴能全量','energy_low_hp_active':'贴能，敌方前排 HP ≤200',
        'energy_low_hp_bench':'贴能，敌方后排有 HP ≤60', 'ko_all':'击倒分配全量',
        'ko_keep_all_and_extra_prize':'击倒，保留原全部目标且即时多取奖',
        'ko_keep_and_remove_critical':'击倒，保住原关键目标且新增关键目标',
        'ko_original_critical_present':'原 D 有关键击倒目标，机制描述'}


def gain(row):
    lo,hi=row['whole_BO3_stratified_CI95_with_censor']
    return f"{100*row['terminal_gain']:+.2f} [{100*lo:+.2f}, {100*hi:+.2f}]"


def mandatory_subgroup(raw,n):
    keep=[]
    for r in raw:
        if r['case']['study_arm']!='KO': continue
        lookup={x['root_step']:x['registered_event']['proof'] for x in r['case']['roots']}
        roots=[]
        for root in r['roots']:
            p=lookup[root['root_step']]
            if set(p['critical'])&set(p['arms']['base']['KO']):
                roots.append({**root,'conditions':['ko_original_critical_present']})
        if roots: keep.append({**r,'roots':roots})
    return analyzed(keep,n)


def readout(state,phase):
    facts=load(phase,'factual_review'); dev=load(phase,'dev_readout'); plan=load(phase,'development')
    e=facts['rules']['ENERGY']; k=facts['rules']['KO']; chosen=dev['chosen']; held=None; retain=False
    held_roster=None
    if 'holdout' in phase:
        held_roster=load(phase,'holdout'); raw=rows(phase,'confirm')
        planned={r['task']['id'] for r in held_roster['cases']}
        if len(raw)!=len(planned) or {r['case']['task']['id'] for r in raw}!=planned:
            raise ValueError('The independent fixed paired roster has not finished')
        held=analyzed(raw,held_roster['worlds_per_root']).get(chosen[0]); retain=bool(held and qualified(held,plan['gate']))
    additional=mandatory_subgroup(rows(phase,'dev'),plan['worlds_per_root'])
    cost={k:v-phase['initial_budget'].get(k,0) for k,v in state['budget_used'].items() if isinstance(v,(float,int))}
    receipt={'factual':phase['factual_review'],'development':phase['dev_readout'],'source_holdout':phase.get('holdout'),
             'selected':chosen,'confirm_result':held,'retained_public_condition':chosen[0] if retain else None,
             'paired_stratum_of_preexisting_mandatory_critical_KOs_descriptive':additional,
             'independent_gate_passed':retain,'run_receipts':phase['runs'],'actual_cpu_job_wall_hours':cost['cpu_job_wall_hours'],
             'scope':'Only the two original PB2-D rule interventions and these exact complete-source panel hypotheses.',
             'new_training_or_official_strength_started':False}
    put(state,phase,'decision','FINAL_RESULT.json',receipt,'result_sealed','Render the frozen mechanism readout')
    text=['# PB2-D 两条公开规则的原生回放与同局面配对复盘','',
          f"仅贴能组 {e['edited_BO3']} 场、{e['effects']} 次改招全部逐条对齐。补能后同回合 {e['before_and_after_attack_counts']['same_turn_phantom_menu_legal']} 次可选 Phantom Dive，{e['before_and_after_attack_counts']['same_turn_native_phantom_attack']} 次有原生攻击日志，涉及 {e['source_with_same_turn_attack']} 场。发动后在同回合观察到对手 HP 变化的有 {e['before_and_after_attack_counts']['same_turn_phantom_damage_observed']} 次。己方下回合有 {e['before_and_after_attack_counts']['next_own_turn_phantom']} 次出招事件仍发动了 Phantom Dive。",
          '',f"仅保击倒组 {k['edited_BO3']} 场、{k['effects']} 次完整分配逐条对齐。{k['registered_native_effect_confirmed']} 次实际击倒和即时奖赏与原生短程核验一致。原 D 有关键击倒目标的 {k['original_has_critical_target']} 次中保留 {k['original_critical_targets_all_retained']} 次。相对原 D 同起点的即时短程分配，{sum(n for p,n in k['native_actual_local_prizes_minus_original_D_short_proof'].items() if int(p)>0)} 次多拿奖。真实后续奖赏只描述采用规则后发生的路线。",
          '', '| 对手 | 贴能席 0 | 贴能席 1 | 击倒席 0 | 击倒席 1 |','|---|---:|---:|---:|---:|']
    strata={(x['arm'],x['opponent'],x['seat']):x for x in facts['coverage_by_opponent_and_physical_seat']}
    for o in sorted({x[1] for x in strata}):
        cells=[]
        for a,s in (('ENERGY',0),('ENERGY',1),('KO',0),('KO',1)):
            t=strata[a,o,s]; cells.append(f"{t['edited_BO3']}/{t['normal_complete_BO3']}")
        text.append(f"| {o} | {' | '.join(cells)} |")
    text.extend(['','同世界配对从公开信息相容的牌库和手牌分布抽样，使用原 D 和冻结对手续打至小局终局。两臂只在根部换一次贴能或整次分配。后两个回合的奖赏差保留提前终局，未进入的回合单列在原始数据里。',
        '', '| 条件 | 改招源 BO3／局面 | 双臂终局对 | 当回合我方奖赏差 | 对手下回合多拿奖 | 我方下回合多拿奖 | 累计净奖赏差 | 小局终局差（百分点，95%） |',
        '|---|---:|---:|---:|---:|---:|---:|---:|'])
    eligible={**dev['reference_by_condition'],**additional}
    for name in LABELS:
        if name not in eligible: continue
        v=eligible[name]; h=v['paired_window_difference']
        def m(k): return f"{h[k]['mean']:+.3f}" if k in h else '—'
        text.append(f"| {LABELS[name]} | {v['sources']}／{v['roots']} | {v['both_terminal_pairs']}/{v['planned_pairs']} | {m('own_current')} | {m('opponent_next')} | {m('own_next')} | {m('net_exchange_through_own_next')} | {gain(v)} |")
    first=eligible.get('energy_all',{}).get('paired_window_difference',{})
    if 'same_turn_native_phantom_attack' in first:
        text.extend(['',f"贴能全量相对同局面的裸 D，当回合实际发动 Phantom Dive 的概率差为 {100*first['same_turn_native_phantom_attack']['mean']:+.2f} 个百分点，下一己方回合差为 {100*first['next_own_turn_phantom']['mean']:+.2f} 个百分点。发动本身和后续拿奖分别计数。"])
    if chosen is None:
        text.extend(['','四个预注册条件均未通过开发准入。结论保留为没有可晋级的条件，独立配对留出的结果未开启。'])
    else:
        n=sum(r['sources'] for r in held_roster['covered_source_cells'])
        horizon="无可评合格局面" if not held else f"{held['sources']} 场合格来源，终局差 {gain(held)} 个百分点"
        text.extend(['',f"开发冻结条件为「{LABELS[chosen[0]]}」。独立留出来自同期裸 D 的 {n:,} 场完整 BO3，和开发修改组按完整来源互斥。{horizon}。",
                     '',('达标，保留这一条条件。' if retain else '未通过预注册终局收益或覆盖门槛，候选未保留。')])
        if held:
            h=held['paired_window_difference']
            if all(x in h for x in ('own_current','opponent_next','own_next','net_exchange_through_own_next')):
                text.extend(['',f"独立留出每次改选平均改变当回合我方奖赏 {h['own_current']['mean']:+.3f}，对手下回合奖赏 {h['opponent_next']['mean']:+.3f}，我方下回合奖赏 {h['own_next']['mean']:+.3f}，累计净差 {h['net_exchange_through_own_next']['mean']:+.3f}。"])
    text.extend(['',f"实际消耗 {cost['cpu_job_wall_hours']:.2f} CPU 作业墙钟小时。本轮止于条件级终局验证。",
                 '', '[事实回放与对手席位矩阵](FACTUAL_READOUT.json) · [配对预注册](DEVELOPMENT_PAIRING_PREREGISTRATION.json) · [配对统计和原始回执](FINAL_RESULT.json)',''])
    report=STUDY/'FINAL_REPORT.md'; report.write_text('\n'.join(text),encoding='utf8'); book(state,report)
    with (AUTONOMY/'CURRENT_GOAL.md').open('a',encoding='utf8') as f:
        path=report.relative_to(AUTONOMY).as_posix()
        f.write(f'\n\n### PB2-D 两条公开规则终局机制复盘\n\n498 场真实改招原生复盘及同局面配对已封存。独立通过条件 {receipt["retained_public_condition"] or "无"}。见[归档]({path})。\n')
    phase['report']=ref(report); publish(state,phase,'archived','Seal each factual, paired and holdout result without promoting unverified conditions')
    verify(phase['report']); print(phase['report'],receipt['retained_public_condition'],flush=True)


def archive(state,phase):
    readout(state,phase)
