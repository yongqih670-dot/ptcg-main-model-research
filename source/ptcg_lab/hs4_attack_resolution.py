"""Count new CABT attack effects across chained selection prompts."""
from .hs4_attack import accumulator,apply_logs,attack_boundary,measure
from .hs4_loss_choices import active_card
from .hs4_replay_audit import decision_view
from .opponent_hand_search import Rollout


def log_delta(previous,current):
    """A chained prompt may replay a complete earlier prefix of the same logs."""
    n=len(previous)
    return current[n:] if n and len(current)>=n and current[:n]==previous else current


def native_attack(engine,root,origin,action,seed,limit):
    current=origin['current']; turn=current['turn']; seat=current['yourIndex']
    view=decision_view(root['observation'],origin)
    target=active_card(view['current']['players'][1-seat]); result=accumulator(target)
    engine.reset_branch_rng(seed); state=root; rule=Rollout(engine); initial=list(action)
    previous=view.get('logs') or []
    for _ in range(limit):
        state=engine.step(state,action); view=decision_view(state['observation'],origin)
        logs=view.get('logs') or []
        apply_logs(result,log_delta(previous,logs))
        previous=logs
        if attack_boundary(view,turn,seat):
            cur=view['current']
            complete=bool(view.get('select') or cur['result']>=0 or cur['turn']>turn)
            return {**measure(result,origin,view,seat,complete),'action':initial}
        action=rule.choose(view)
    return measure(result,origin,view,seat,False)
