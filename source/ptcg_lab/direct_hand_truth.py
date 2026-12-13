"""Extract only the current opposing hand from the isolated native battle."""
import json

from .hs1_replay_labels import canonical_selection


def current_hand(public):
    from kaggle_environments.envs.cabt.cg.game import visualize_data

    frame = json.loads(visualize_data())[-1]
    visible, actual = public['current'], frame['current']
    identity = ('turn', 'yourIndex', 'turnActionCount', 'firstPlayer', 'result')
    if frame['ver']!=2 or any(visible[k]!=actual[k] for k in identity) or canonical_selection(frame['select'])!=public['select']:
        raise ValueError('Current engine hand snapshot does not match this action prompt')
    seat = visible['yourIndex']
    def own(state):
        return [(card['id'],card['serial']) for card in state['players'][seat]['hand'] or ()]
    if own(visible)!=own(actual):
        raise ValueError('Current engine snapshot does not match the acting hand')
    cards = actual['players'][1-seat]['hand']
    if cards is None or len(cards)!=visible['players'][1-seat]['handCount']:
        raise ValueError('Current engine snapshot does not match public hand count')
    ids = tuple(sorted(card['id'] for card in cards))
    if any(type(card) is not int or card<=0 for card in ids):
        raise ValueError('Current engine hand contains an unrecognized serial value')
    return ids
