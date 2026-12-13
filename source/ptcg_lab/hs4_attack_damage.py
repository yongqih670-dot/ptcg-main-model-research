"""Measure the original active's HP transition through a single native attack."""
from .hs4_attack import accumulator,apply_logs,attack_boundary,measure
from .hs4_attack_resolution import log_delta
from .hs4_boss import board
from .hs4_loss_choices import active_card
from .hs4_replay_audit import decision_view
from .opponent_hand_search import Rollout


def damage_transition(result,root_target,logs,previous,current,attack_id,seat):
    """Use board HP while present, and consume lethal evidence only on removal."""
    serial=root_target['serial']
    target=board(current).get(serial)
    if result['active_left_board']:
        return
    if target is not None:
        change=target['hp']-result['hp']
        result['logged_damage']+=max(0,-change)
        result['logged_healing']+=max(0,change)
        result['hp']=target['hp']
        return
    witness=any(log.get('serial')==serial and log['type'] in (6,7,'MoveCard','MoveCardReverse')
                and log.get('fromArea') in (4,5,'Active','Bench') for log in logs)
    if not witness:
        return
    if result['hp']<=0:
        apply_logs(result,[log for log in logs if log['type'] not in (16,'HpChange')])
        return
    attack_log=[i for i,log in enumerate(logs) if attack_id is not None and log['type'] in (15,'Attack')
                and log.get('attackId')==attack_id and log.get('playerIndex')==seat]
    if attack_log:
        rebuilt=accumulator(root_target)
        apply_logs(rebuilt,logs[attack_log[-1]:])
        if rebuilt['active_left_board']:
            result.update(rebuilt)
            return
    apply_logs(result,log_delta(previous,logs))


def native_attack(engine,root,origin,action,seed,limit):
    """Resolve one legal action while ignoring repeated playback logs on later prompts."""
    current=origin['current']; turn=current['turn']; seat=current['yourIndex']
    view=decision_view(root['observation'],origin)
    target=active_card(view['current']['players'][1-seat]); result=accumulator(target)
    option=view['select']['option'][action[0]]
    attack_id=option.get('attackId') if option['type'] in (13,'Attack') else None
    engine.reset_branch_rng(seed); state=root; rule=Rollout(engine); initial=list(action)
    previous=view.get('logs') or []
    for _ in range(limit):
        state=engine.step(state,action); view=decision_view(state['observation'],origin)
        logs=view.get('logs') or []
        damage_transition(result,target,logs,previous,view,attack_id,seat)
        result['rng_event'] |= any(log['type'] in (0,22,'Shuffle','Coin') for log in log_delta(previous,logs))
        previous=logs
        if attack_boundary(view,turn,seat):
            cur=view['current']
            complete=bool(view.get('select') or cur['result']>=0 or cur['turn']>turn)
            unresolved=result['serial'] not in board(view) and not result['active_left_board']
            return {**measure(result,origin,view,seat,complete and not unresolved),'action':initial}
        action=rule.choose(view)
    return measure(result,origin,view,seat,False)
