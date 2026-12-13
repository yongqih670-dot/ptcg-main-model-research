"""Retrospective descriptions only. Neither heuristics nor episodes are training inputs."""
from dm6_online import *
from collections import defaultdict
def group(rows,fn,summarize):
    by=defaultdict(list)
    for x in rows:by[str(fn(x))].append(x)
    return {k:summarize(v) for k,v in sorted(by.items(),key=lambda i:(-len(i[1]),i[0]))}
def bins(row):
    p=row['current_team_proxy']
    return 'unknown' if p is None else ['<900','900–999.9','1000–1099.9','≥1100'][sum(p['score']>=x for x in [900,1000,1100])]
def split(rows,fn):return group(rows,fn,seats)
def rate(v):
    y=[int(z) for z in v if z is not None]
    return dict(events=sum(y),observed=len(y),missing=len(v)-len(y),mean=sum(y)/len(y) if y else None)
def mean(v):
    y=[z for z in v if z is not None]
    return dict(observed=len(y),missing=len(v)-len(y),mean=statistics.mean(y) if y else None,median=statistics.median(y) if y else None)
def condition(g):
    return 'win' if g['winner']==g['seat'] else 'loss' if g['winner']==1-g['seat'] else 'draw'
def assess(g):
    choices=g['main_choices']
    hand=[c for c in choices if c['kind']==8];ret=[c for c in choices if c['kind']==12]
    common=set(k['own'] for k in hand)&set(k['own'] for k in ret)
    late=[c for c in choices if c['prizes'][1]<=2]
    early=[c for c in choices if c['own']<=3]
    entry=[i for i in late if i['card'] in (140,1071) and i['kind']==7]
    g['ex_late_plays']=entry
    g['facts']=dict(dreepy3=119 in g['board3'],drakloak3=120 in g['board3'],dragapult3=121 in g['board3'],evolved_any='121' in g['first_stage'],
        not_final_by3=120 in g['board3'] and 121 not in g['board3'],dive_by3=g['first_main'] is not None and g['first_main']<=3,
        dive_ever=g['first_main'] is not None,prize_by3=g['first_prize'] is not None and g['first_prize']<=3,early_manual_energy=any(i['kind']==8 for i in early),
        energy2=g['max_dragon_energy']>=2,early_retreat=any(i['kind']==12 for i in early),no_support3=not any(t<=3 for t,_ in g['support']),
        wall=g['wall'],late_ex=g['exposure_eligible'] and bool(g['late_exposed']),late_ex_given_eligible=bool(g['late_exposed']) if g['exposure_eligible'] else None,
        late_play_given_menu=bool(entry) if late else None,attack_into_wall=any(y[3] for y in g['attacks']),
        no_attack=not g['attacks'],split_dive=any(len(d['targets'])>1 for d in g['dive']) if any(d['targets'] for d in g['dive']) else None,
        attached_first=next(i for i in choices if i['own']==min(common) and i['kind'] in (8,12))['kind']==8 if common else None)
    g['values']=dict(turns=g['my_turns'],first_dive=g['first_main'],first_prize=g['first_prize'],prizes_taken=6-g['prizes_left'][0],prizes_lost=6-g['prizes_left'][1],
        manual_attachment=len(hand),retreat=len(ret),attacks=len(g['attacks']),prize_diff=g['prizes_left'][1]-g['prizes_left'][0])
    return g
def summary(gs):
    if not gs:return dict(games=0)
    return dict(games=len(gs),BO3=len({i['id'] for i in gs}),facts={k:rate([x['facts'][k] for x in gs]) for k in gs[0]['facts']},
        values={k:mean([x['values'][k] for x in gs]) for k in gs[0]['values']},
        support_early=dict(Counter(str(i) for g in gs for t,i in g['support'] if t<=3)),support_all=dict(Counter(str(i) for g in gs for t,i in g['support'])),
        support_games={str(i):sum(any(t<=3 and j==i for t,j in g['support']) for g in gs) for i in (1198,1182,1227,1213,1231)},
        dive_targets=dict(Counter(y.split('@')[0] for g in gs for d in g['dive'] for y in d['targets'] for _ in range(d['targets'][y]))),
        dive_with_known_target=sum(bool(d['targets']) for g in gs for d in g['dive']),total_dives=sum(len(g['dive']) for g in gs),
        retreat_order_by_turn=dict(Counter(''.join('A' if x['kind']==8 else 'R' for x in g['main_choices'] if x['own']==turn and x['kind'] in (8,12)) for g in gs for turn in sorted(set(x['own'] for x in g['main_choices'] if x['kind']==12)))),
        end_reason=dict(Counter(str(g['terminal_reason']) for g in gs)))
def gcount(gs):
    results=Counter(condition(g) for g in gs)
    return dict(n=len(gs),w=results['win'],l=results['loss'],d=results['draw'],strict=results['win']/len(gs) if gs else None)
def compare_strata(gs):
    # Exact common-support standardization. Outcome and current realized prize margin are post-treatment variables.
    blocks=defaultdict(lambda:defaultdict(list))
    for g in gs:
        for turn in g['window']:
            my,other=turn['prizes'];end=turn['next_prizes']
            k=(g['archetype'],g['seat'],g['starts'],min(turn['own'],7),other-my)
            play=[u for u in g['main_choices'] if u['own']==turn['own']]
            blocks[k][condition(g)].append(dict(id=g['id'],attack=turn['attack'],dive=turn['dive'],support=bool(turn['support']),boss=1182 in turn['support'],crispin=1198 in turn['support'],
                     manual=any(i['kind']==8 for i in play),retreat=any(i['kind']==12 for i in play),prize=int(end[0]<my),gain=my-end[0]))
    cells=[];tot=0;incl=defaultdict(set)
    keys=['attack','dive','support','boss','crispin','manual','retreat','prize','gain']
    for k,c in blocks.items():
        if not c['win'] or not c['loss']:continue
        wt=min(len(c['win']),len(c['loss']));tot+=wt
        cell=dict(key=k,weight=wt)
        for y in ['win','loss']:
            incl[y].update(i['id'] for i in c[y])
            cell[y]=dict(n=len(c[y]),**{f:statistics.mean(i[f] for i in c[y]) for f in keys})
        cells.append(cell)
    return dict(total=sum(len(g['window']) for g in gs),candidate_cells=len(blocks),cells=cells,matched_cells=len(cells),weight=tot,
        definition='exact opponent archetype, physical seat, small game first player, own turn (7+ pooled), opponent remaining minus own remaining before turn. Each common stratum weighted by smaller count. Outcome conditions on eventual small-game result, no causal interpretation.',
        matched={y:dict(observations=sum(r[y]['n'] for r in cells),sources=len(incl[y]),**{key:sum(r[y][key]*r['weight'] for r in cells)/tot if tot else None for key in keys}) for y in ['win','loss']})
def windows(rows):
    return dict(all=rows,latest20=rows[-20:],before20=rows[:-20],latest50=rows[-50:],before50=rows[:-50],older30=rows[-50:-20])
def makeperiod(rows,gs):
    ids={x['id'] for x in rows};small=[g for g in gs if g['id'] in ids]
    return dict(bo3=seats(rows),games=gcount(small),by_first=group(small,lambda t:'first' if t['starts'] else 'second',gcount),by_round=group(small,lambda t:t['game'],gcount),by_seat_first=group(small,lambda t:(t['seat'],t['starts']),gcount),
          strength=split(rows,bins),archetype=split(rows,lambda r:r['kind']),opponent=split(rows,lambda r:r['opponent']),score_proxy=mean([r['current_team_proxy']['score'] if r['current_team_proxy'] else None for r in rows]))
def choose_examples(gs):
    picks=[];seen=set()
    for label0,pred in [('墙前排主攻',lambda g:g['facts']['attack_into_wall']),('后期辅助上场',lambda g:g['ex_late_plays']),('赤松配能',lambda g:1198 in sum(g['support'],[]) and g['attaches']),
            ('多目标分配',lambda g:g['facts']['split_dive']),('贴能撤退',lambda g:g['facts']['attached_first'] is not None),
            ('进化停滞',lambda g:g['facts']['not_final_by3'] and not g['facts']['evolved_any']),('胜局多目标对照',lambda g:g['facts']['split_dive']),('胜局辅助对照',lambda g:g['ex_late_plays'])]:
        win=label0.startswith('胜局')
        for g in sorted(gs,key=lambda g:(-g['id'],g['game'])):
            if g['id'] in seen or (g['reward']==1)!=win or (condition(g)=='win')!=win or not pred(g):continue
            entries=g['main_choices'];d=[y for y in entries if y['attack']==154]
            if '墙' in label0:d=[y for y in entries if any(a[0]==y['own'] and a[3] for a in g['attacks']) and y['kind']==13]
            if '辅助' in label0:d=g['ex_late_plays']
            if '赤松' in label0:d=[y for y in entries if y['card']==1198]
            if '多目标' in label0:d=[y for y in d if any(m['own']==y['own'] and len(m['targets'])>1 for m in g['dive'])]
            if '撤退' in label0:d=[y for y in entries if y['kind']==12 and any(v['own']==y['own'] and v['kind']==8 for v in entries)]
            if '进化' in label0:d=[y for y in entries if y['card']==120 and y['kind']==9]
            if not d:continue
            a=d[0];own=a['own'];wnd=next(z for z in g['window'] if z['own']==own)
            picks.append(dict(label=label0,episode=g['id'],game=g['game'],seat=g['seat'],archetype=g['archetype'],action=a,step=a['step'],turn_actions=[c for c in entries if c['own']==own],window=wnd,
                   own_prize_change=a['prizes'][0]-wnd['next_prizes'][0],attachments=[e for e in g['attaches'] if e[0]==own],evolution=[v for v in g['evolution'] if v[0]==own],dive=[v for v in g['dive'] if v['own']==own],remaining=g['prizes_left'],game_result=condition(g),BO3_reward=g['reward'],level='A: observed action and outcome. No claim of causal impact.'))
            seen.add(g['id']);break
    return picks
def analyze(s,h):
    check(h['status']=='online_parsed','stage')
    inputs=load(verify(h['online_facts']));facts=[load(verify(link)) for link in inputs['traces']]
    rows=load(verify(h['manifest']))['eligible'];index={q['row']['id']:q for q in facts}
    gs=[];obs=[];decks={}
    for r in rows:
        item=index.get(r['id'])
        r['kind']=item['opponent']['archetype'] if item else '缺失'
        if not item:continue
        r['deck']=item['opponent'].get('hash','unknown');decks[r['deck']]=item['opponent']
        for g in item['games']:
            gs.append(assess(dict(**g,id=r['id'],seat=r['seat'],reward=r['reward'],archetype=r['kind'])))
    repeats=Counter(r['opponent'] for r in rows)
    periods={k:makeperiod(l,gs) for k,l in windows(rows).items()}
    count=dict(metadata=len(rows),readable=len(facts),loss_metadata=sum(r['reward']<0 for r in rows),loss_read=sum(q['row']['reward']<0 for q in facts),win_metadata=sum(r['reward']>0 for r in rows),win_read=sum(q['row']['reward']>0 for q in facts),
         exact_decks=sum(q['opponent']['verified'] for q in facts),official_calls=sum(q['official_calls'] for q in facts),actual_mismatches=sum(len(q['mismatches']) for q in facts),exact_BO3=sum(q['exact'] for q in facts),invalid=sum(q['invalid'] for q in facts),not_both_DONE=sum(q['status']!=['DONE','DONE'] for q in facts),
         name_drift=[q['row']['id'] for q in facts if not q['seat_names_match']],unavailable=[load(verify(v)) for v in inputs['downloads'] if not load(verify(v))['success']])
    result=dict(at=utcnow(),snapshot=h['snapshot'],manifest=h['manifest'],raw_evidence=h['online_facts'],counts=count,periods=periods,
        distinct_opponents=len(repeats),opponent_histogram=dict(Counter(repeats.values())),repeat_groups=split(rows,lambda r:repeats[r['opponent']]),deck_results=split(rows,lambda r:r.get('deck','missing')),deck_bindings=decks,
        by_game=group(gs,condition,summary),by_BO3=group(gs,lambda g:g['reward'],summary),by_first=group(gs,lambda g:(condition(g),g['starts']),summary),
        by_opposing_archetype=group(gs,lambda g:(condition(g),g['archetype']),summary),matched=compare_strata(gs),examples=choose_examples(gs),
        evidence_limits=['Only official public endpoint, actor actions and public board events. Exact opponent opening submitted deck for post-game grouping only.',
        'Episode list has no score before or after play. All strength buckets are frozen current team score proxies. No inference about private matchmaking or unobserved draw order.',
        'Game-level outcomes share BO3s. Early exit counts in first-three-turn proportions. Conditional first time is absent if event never observed. Attachment order uses manual selection and retreat in same turn only. No BO3 counterfactual.'],
        training_input=False,selection_input=False)
    h['loss_analysis']=put(M/'DM4_LOSS_AUDIT.json',result);h['status']='online_statistics'
    print(count,result['distinct_opponents'],result['opponent_histogram'])
if __name__=='__main__':controlled('online-analysis','engineering',1800,.25,analyze)
