"""Offline-only legal replay parity and paired next-turn interventions."""
from collections import Counter

from .agents import validate_action
from .hs1_search_agent import public_branch
from .hs3_hand_reset import score_leaves
from .opponent_hand_search import Rollout


def decision_view(observation, origin):
    current=origin['current']
    view=public_branch(observation,current['round'],[p['win'] for p in current['players']])
    view['current']['draw']=current['draw']
    return view


def reconcile_visible(expected, actual, mappings):
    """Match ordered public state and legal menu using a persistent card-serial bijection."""
    by_fact,by_sim=(dict(m) for m in mappings)
    def same(a,b,key=''):
        if key=='remainingTime':
            return True
        if key.lower().startswith('serial') and type(a) is int and type(b) is int and min(a,b)>0:
            if by_fact.get(a,b)!=b or by_sim.get(b,a)!=a:
                return False
            by_fact[a]=b; by_sim[b]=a
            return True
        if isinstance(a,dict) and isinstance(b,dict):
            return a.keys()==b.keys() and all(same(a[k],b[k],k) for k in a)
        if isinstance(a,list) and isinstance(b,list):
            return len(a)==len(b) and all(same(x,y) for x,y in zip(a,b))
        return a==b
    status='matched' if same(expected['current'],actual['current']) else 'visible_state'
    if status=='matched' and not same(expected['select'],actual['select']):
        status='legal_menu'
    return status,(by_fact,by_sim) if status=='matched' else mappings


def action_family(view,action,cards):
    selection=view['select']; families=set()
    if not action:
        return 'pass_selection'
    for i in action:
        option=selection['option'][i]; kind=option['type']
        if kind==7:
            hand=view['current']['players'][view['current']['yourIndex']].get('hand') or []
            card=cards.get(hand[option['index']]['id'],{})
            abilities=' '.join(s.get('text','') for s in card.get('skills',[])).lower()
            if 'switch' in abilities and 'opponent' in abilities and 'bench' in abilities:
                label='gust'
            elif 'search your deck' in abilities or 'look at the top' in abilities:
                label='search'
            elif 'draw' in abilities:
                label='draw'
            elif 'attach' in abilities and 'energy' in abilities:
                label='energy_effect'
            else:
                label='other_play'
        else:
            label={3:'card_selection',8:'attach',9:'evolve',10:'ability',12:'retreat',13:'attack',14:'end'}.get(kind,'other_choice')
            if kind==3 and selection.get('deck'):
                label='search_selection'
        families.add(label)
    return '+'.join(sorted(families))


def exact_world(origin, truth):
    seat=origin['current']['yourIndex']; players=truth['players']
    def ids(who,zone):
        return [c['id'] for c in players[who][zone]]
    own_deck=ids(seat,'deck') if origin['select'].get('deck') is None else []
    return (own_deck,ids(seat,'prize'),ids(1-seat,'deck'),ids(1-seat,'prize'),ids(1-seat,'hand'),[])


def permuted_world(world,rng,keep_top=(0,0)):
    out=[list(values) for values in world]
    for index,keep in zip((0,2),keep_top,strict=True):
        front=out[index][:-keep] if keep else out[index]
        tail=out[index][-keep:] if keep else []
        rng.shuffle(front); out[index]=front+tail
    return out


def ended(view,turn):
    return view['current']['result']>=0 or view['current']['turn']>turn


def prize_gain(origin,view):
    seat=origin['current']['yourIndex']
    return len(origin['current']['players'][seat]['prize'])-len(view['current']['players'][seat]['prize'])


def force_teacher(engine,root,origin,transcript,boundary,policy,seed,check):
    """Force only actions whose original ordered legal menu still matches."""
    state=root; engine.reset_branch_rng(seed)
    mapping=({},{}); first=None; stochastic=set(); decisions=0; actor=origin['current']['yourIndex']
    for frame in transcript:
        if decisions%16==0:
            check()
        see=decision_view(state['observation'],origin)
        expected=decision_view(frame['observation'],origin)
        status,mapping=reconcile_visible(expected,see,mapping)
        if status!='matched':
            return {'status':status,'prefix':decisions,'stochastic_before_divergence':sorted(stochastic),'first':first},None
        fact=frame['action']; validate_action(see,fact)
        if first is None and see['current']['yourIndex']==actor:
            old=policy.choose(see)
            if old!=fact:
                first={'index':decisions,'factual':action_family(see,fact,engine.cards),
                       'old':action_family(see,old,engine.cards),'turn_action_count':see['current']['turnActionCount']}
        state=engine.step(state,fact); decisions+=1
        stochastic.update(a['type'] for a in state['observation'].get('logs') or [] if a['type'] in (0,4,22))
    see=decision_view(state['observation'],origin)
    gain=prize_gain(origin,see)
    boundary_ok=(ended(see,origin['current']['turn']) and see['current']['turn']==boundary['turn']
                 and see['current']['result']==boundary['result'] and gain==boundary['prizes'])
    return {'status':'matched' if boundary_ok else 'boundary','prefix':decisions,
            'stochastic_before_divergence':sorted(stochastic),'first':first,'prizes':gain},state if boundary_ok else None


def old_turn(engine,root,origin,policy,seed,limit,check,teacher_prefix=()):
    engine.reset_branch_rng(seed); state=root; rule=Rollout(engine)
    seat,turn=(origin['current'][k] for k in ('yourIndex','turn'))
    for i in range(limit+1):
        view=decision_view(state['observation'],origin)
        if ended(view,turn):
            return prize_gain(origin,view),state,view
        if i==limit or view['select'] is None:
            return None,None,None
        if i%16==0:
            check()
        use=policy if view['current']['yourIndex']==seat else rule
        action=teacher_prefix[i]['action'] if i<len(teacher_prefix) else use.choose(view)
        state=engine.step(state,action)


def terminal_suffix(engine,state,origin,predictor,seed,max_actions,max_turns,check):
    view=decision_view(state['observation'],origin); seat=origin['current']['yourIndex']
    leaf_score=score_leaves(predictor,[[view]],seat)[0][0]; rule=Rollout(engine)
    engine.reset_branch_rng(seed)
    for i in range(max_actions+1):
        result=view['current']['result']
        if result>=0:
            return leaf_score,.5 if result==2 else float(result==seat)
        if i==max_actions or view['current']['turn']>=origin['current']['turn']+max_turns or view['select'] is None:
            return leaf_score,None
        if i%32==0:
            check()
        state=engine.step(state,rule.choose(view)); view=decision_view(state['observation'],origin)


def visible_resources(transcript,seat,hand,deck):
    """Count hand-origin resources and the deterministic draws before the first shuffle."""
    in_hand={c['serial']:c['id'] for c in hand}
    deck_serial={c['serial'] for c in deck}
    hand_used={}; before_shuffle=True; top_used=0
    for frame in transcript:
        for log in frame['after_logs']:
            kind=log['type']; serial=log.get('serial')
            if log.get('playerIndex')!=seat:
                continue
            if kind=='Shuffle':
                before_shuffle=False
            if before_shuffle and kind=='Draw' and serial in deck_serial:
                top_used+=1
            if serial in in_hand and (kind in ('Play','Attach','Evolve') or kind=='MoveCard' and log.get('fromArea')==2):
                hand_used[serial]=in_hand[serial]
    return {'consumed_initial_hand':dict(Counter(hand_used.values())),'unshuffled_draw_count':top_used}
