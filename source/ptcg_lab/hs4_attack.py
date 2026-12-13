"""Public attack trigger and CABT attack-resolution measurements."""
from .agents import validate_action
from .hs4_loss_choices import active_card
from .hs4_replay_audit import decision_view, reconcile_visible
from .opponent_hand_search import Rollout


def attack_candidate(obs, attacks, action):
    select=obs.get('select'); cur=obs.get('current')
    if not select or not cur or cur['result']>=0 or cur['turn']<=0 or len(action)!=1:
        return None
    if (select['context'],select['minCount'],select['maxCount'])!=(0,1,1):
        return None
    options=select['option']; chosen=options[action[0]]
    if chosen['type'] not in (13,14):
        return None
    target=active_card(cur['players'][1-cur['yourIndex']])
    if not target or target['hp']<=0:
        return None
    attack_id=chosen.get('attackId')
    old_damage=attacks.get(attack_id,{}).get('damage') or 0
    if old_damage>=target['hp']:
        return None
    available=[(i,o['attackId'],attacks.get(o['attackId'],{}).get('damage') or 0)
               for i,o in enumerate(options) if o['type']==13]
    lower=[item for item in available if item[2]>=target['hp']]
    if not lower:
        return None
    index,new_id,new_damage=max(lower,key=lambda v:(v[2],-v[0]))
    validate_action(obs,[index])
    return {'alternative':index,'target_hp':target['hp'],'target_card':target['id'],
            'original_attack':attack_id,'alternative_attack':new_id,'original_card_damage':old_damage,
            'alternative_card_damage':new_damage}


def accumulator(target):
    return {'serial':target['serial'],'hp':target['hp'],'logged_damage':0,'logged_healing':0,
            'lethal_discard':False,'active_left_board':False,'rng_event':False}


def apply_logs(result,logs):
    for log in logs:
        kind=log['type']
        if kind in ('Shuffle','Coin',0,22):
            result['rng_event']=True
        if log.get('serial')!=result['serial']:
            continue
        if kind in ('HpChange',16):
            value=log['value']; result['hp']+=value
            result['logged_damage']+=max(0,-value); result['logged_healing']+=max(0,value)
        if (kind in ('MoveCard','MoveCardReverse',6,7) and log.get('fromArea') in (4,5,'Active','Bench')
                and log.get('toArea') in (1,2,3,6,'Deck','Hand','Discard','Prize')):
            result['active_left_board']=True
            result['lethal_discard'] |= result['hp']<=0 and log['toArea'] in (3,'Discard')


def attack_boundary(obs,turn,seat):
    cur=obs['current']; select=obs.get('select')
    return (cur['result']>=0 or cur['turn']>turn or not select or
            (cur['yourIndex']==seat and select['context'] in (0,'Main')))


def measure(result,origin,end,seat,complete):
    old,new=(x['current']['players'][seat]['prize'] for x in (origin,end))
    return {key:result[key] for key in ('logged_damage','logged_healing','lethal_discard','active_left_board','rng_event')} | {
        'prizes':len(old)-len(new),'remaining_hp_by_logs':result['hp'],'complete':complete,
        'terminal':end['current']['result']}


def native_attack(engine,root,origin,action,seed,limit):
    """Resolve the imposed main action and its mandatory prompts up to the turn boundary."""
    current=origin['current']; turn=current['turn']; seat=current['yourIndex']
    view=decision_view(root['observation'],origin)
    target=active_card(view['current']['players'][1-seat]); result=accumulator(target)
    engine.reset_branch_rng(seed); state=root; rule=Rollout(engine)
    initial_action=list(action)
    for _ in range(limit):
        state=engine.step(state,action); view=decision_view(state['observation'],origin)
        apply_logs(result,view.get('logs') or [])
        if attack_boundary(view,turn,seat):
            out=measure(result,origin,view,seat,True)
            out['action']=initial_action
            return out
        action=rule.choose(view)
    return measure(result,origin,view,seat,False)


def matched_native_root(root,origin):
    expected=decision_view(origin,origin); actual=decision_view(root['observation'],origin)
    return reconcile_visible(expected,actual,({},{}))[0]
