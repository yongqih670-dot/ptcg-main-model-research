"""Turn-level certificates, nonexclusive deduplicated BO3 counts, and coverage."""
from dm6_base import *
from collections import Counter,defaultdict
def wilson(k,n):
    if not n:return None
    z=1.95996398454;r=k/n;d=1+z*z/n
    a=(r+z*z/(2*n))/d;b=z*((r*(1-r)+z*z/(4*n))/n)**.5/d
    return [max(0,a-b),min(1,a+b)]
def line(label,n,N):
    bounds=wilson(n,N)
    return f'| {label} | {n} | {100*n/N:.2f}% | [{100*bounds[0]:.2f}%, {100*bounds[1]:.2f}%] |' if N else f'| {label} | {n} | — | — |'
def run():
    with exclusive(LOCK):
        s=idle();h=phase(s);validate_no_unreconciled_remote(ROOT,s)
        check(h['status']=='proofs_ready','not done')
        inp=load(verify(h['certificates']));plan=load(verify(h['proof_plan']))
        sources=[load(verify(r)) for r in inp['sources']];n=len(load(verify(h['manifest']))['eligible'])
        sets=defaultdict(set);c=Counter();reasons=Counter();kinds=Counter();windows=Counter();proofs=[];unresolved=[];games=defaultdict(set)
        def mark(key):
            sets[key].add(eid);windows[key]+=1;games[key].add((eid,w['game']))
        for x in sources:
            eid=x['episode'];c['actor_turns']+=x['actor_turns'];c['candidate_turns']+=len(x['windows']);c['tokens']+=x['tokens']
            for w in x['windows']:
                mark(w['status']);c['eligible_roots']+=w['eligible'];c['attempted']+=len(w['roots'])
                tier='one_two' if w['min_prizes']<=2 else 'three_plus';c[tier+'_turns']+=1
                for root in w['roots']:
                    c['calls']+=root.get('calls',0);c['root_'+root['status']]+=1;kinds.update(root.get('kinds',{}))
                    if root['matched']:sets['matched'].add(eid);c['matched_roots']+=1
                    if root['status']=='unknown':
                        reasons.update(root.get('reasons',{}))
                        if 'reason' in root:reasons[root['reason']]+=1
                        unresolved.append(dict(episode=eid,root={k:v for k,v in root.items() if k not in ('tree','independent')},turn_already_proved=w['status']=='proved'))
                if w['status']=='proved':
                    mark(w['factual']);c[tier+'_proved']+=1
                    p=w['roots'][-1]
                    check(p['status']=='proved' and p['independent']['terminal_leaves']>=2,'bad proof')
                    if w['factual']!='won_same':
                        mark('miss')
                        if w['BO3_lost']:mark('miss_in_lost_BO3')
                        if w['BO3_lost'] and w['factual']=='lost_game':mark('miss_lost_both')
                    proofs.append(dict(episode=eid,game=w['game'],turn=w['turn'],factual=w['factual'],BO3_lost=w['BO3_lost'],step=p['step'],diff=p['first_difference'],proof=ref(M/'proofs'/f'{eid}.json')))
        check(len({v['episode'] for v in sources})==len(sources),'duplicate BO3')
        sets['only_unresolved']=sets['unknown']-sets['proved']
        sets['closed_no_line']=sets['no_line_in_scope']-sets['unknown']-sets['proved']
        labels={'matched':'至少一个根通过原生一致性','proved':'至少一个当回合必胜证书','won_same':'有证书且事实当回合已赢','miss':'有证书且该回合未赢','won_later':'有证书但之后才赢小局','lost_game':'有证书且实际输小局','draw':'有证书且平局','miss_in_lost_BO3':'漏胜所在 BO3 失利','miss_lost_both':'漏胜对应小局及 BO3 均失利','no_line_in_scope':'有完全检查且范围内无胜路的回合','unknown':'含未决回合','closed_no_line':'全部候选回合均查完且范围内未发现','only_unresolved':'没有证书且有未决回合'}
        by={k:dict(label=label,episode_ids=sorted(sets[k]),BO3=len(sets[k]),Wilson95_all=wilson(len(sets[k]),n),Wilson95_matched=wilson(len(sets[k]&sets['matched']),len(sets['matched'])),games=len(games[k]) if k not in ('matched','only_unresolved','closed_no_line') else None,turns=windows[k] if k not in ('matched','only_unresolved','closed_no_line') else None) for k,label in labels.items()}
        charges=[load(verify(r)) for r in h['receipts']]
        cost=sum(i['CPU_seconds'] for i in charges if i.get('label')=='tactics')
        work=sum(x['cpu_seconds'] for x in sources)
        h['undecided']=put(M/'UNRESOLVED_TACTICAL_ROOTS.json',unresolved)
        h['tactic_stats']=put(M/'DETERMINISTIC_TACTICAL_AUDIT.json',dict(at=utcnow(),protocol=h['proof_plan'],proof_index=h['certificates'],certificates=proofs,
                 unresolved=h['undecided'],metadata=n,replays=len(sources),matched=len(sets['matched']),counts=dict(c),categories=by,issues=dict(reasons),enumerated_main_types=dict(kinds),CPU_wall_s=cost,worker_s=work,BO3_gain=None,interventions=0))
        md=['# DM4 公开实战的当回合确定性机会审计','',f"共 {n} 场公开 BO3，可读 {len(sources)} 场，至少一个根通过还原的有 {len(sets['matched'])} 场。发现 {len(sets['miss'])} 场有可证明的当回合胜路但本回合未赢，其中小局和 BO3 实际均败的来源有 {len(sets['miss_lost_both'])} 场。证书证明当回合可以结束该小局，整场是否可以挽回未知。",'',
            '| 事件，按完整来源去重 | BO3 | 占全部 | Wilson 95% CI |','|---|---:|---:|---|',*[line(label,len(sets[k]),n) for k,label in labels.items()],'',
            '同一场可能有多个不同事实回合，行间可重叠。区间针对观察到的事件比例，不能当作漏判校正或改招的胜率收益。未决回合不计入已排除机会。详细 JSON 另报以还原来源为分母的区间。','',
            f"共 {c['actor_turns']} 个己方回合，{c['candidate_turns']} 个有候选菜单。剩 1–2 奖中 {c['one_two_proved']}/{c['one_two_turns']} 个回合有证书，剩 3 奖及以上 {c['three_plus_proved']}/{c['three_plus_turns']} 个。还原通过 {c['matched_roots']}/{c['attempted']} 个实际核查根，候选菜单共 {c['eligible_roots']} 个。同回合找到一个证书后停止其余根。确定性证明 {windows['proved']} 回合，范围内无胜路 {windows['no_line_in_scope']} 回合，未决 {windows['unknown']} 回合。",'',
            '每根深度 28。剩一二奖最多 960 次调用和 0.45 秒，其他最多 384 次和 0.22 秒。子树截断、隐藏依赖、令牌缺失、菜单不符、随机分支未闭合均记未决。每份证书另限 3 秒用两种掩码占位和官方原生库复核。所有决策只能依赖当时公开状态与合法己方观察。不同根分别从其真实可见时刻检查。未使用未来牌序、对方真实手牌、未知奖赏或数值估值。','',
            '覆盖进化、贴能、撤退、支援者、特性、攻击及伤害指示物合法顺序。D1 无夜巡灵、彷徨夜灵或黑夜魔灵，不能构造该演化链。出现随机或对手选择时仅接受全部可核验分支均赢。TurnEnd 即使数字轮次尚未递增也终止证明。','',
            'HS2 封存结果为 S0、S1、S2 各 410 场中的 304、62、57 胜。本次没有调用其改招策略，没有跨回合模拟，没有部署改招，训练和评测干预均为零。','',
            f"累计原生调用 {c['calls']:,} 次，受控 CPU 墙钟 {cost:.2f} 秒，按来源累计工作进程 CPU {work:.2f} 秒。未决原因允许重叠。",'',
            *[f"- {k} 共 {v:,} 次" for k,v in reasons.most_common()],'','## 有证书且事实当回合未胜的窗口','']
        for p in proofs:
            if p['factual']=='won_same':continue
            md.append(f"- [{p['episode']}](proofs/{p['episode']}.json) 第 {p['game']} 局，第 {p['turn']} 回合，根步骤 {p['step']}。{labels[p['factual']]}。首次偏离记录为 {json.dumps(p['diff'],ensure_ascii=False)}")
        if not sets['miss']:md.append('核查范围内没有取得此类证书。')
        doc=M/'DETERMINISTIC_TACTICAL_AUDIT.md'
        with doc.open('x',encoding='utf8') as f:f.write('\n'.join(md)+'\n')
        h['tactic_report']=ref(doc);h['status']='audits_sealed'
        publish(s,'Both retrospective audits sealed. Pre-register independent BC parent experiments before any parameter update.')
        print(c,{k:len(v) for k,v in sets.items()},cost)
if __name__=='__main__':run()
