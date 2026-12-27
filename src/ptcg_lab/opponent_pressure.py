"""Optional, public-observation stress actors. Never enabled by load_league."""
from .agents import validate_action
from .replay_data import actor_observation


def threatening(card):
    return (card and card['id'] == 121 and card['hp'] <= 230
            and {2, 5}.issubset({c['id'] for c in card.get('energyCards', [])}))


def advise(obs, action, style):
    if style not in ('setup', 'counter', 'front', 'natural'):
        raise ValueError('Unrecognized pressure style')
    if not obs.get('select') or style == 'natural':
        return action, None
    view = actor_observation(obs)
    c, s = view['current'], view['select']
    seat = c['yourIndex']
    me, other = c['players'][seat], c['players'][1 - seat]
    opts = s['option']
    if s['maxCount'] != 1 or len(opts) <= 1:
        return action, None
    hand = me.get('hand', [])
    board = [card['id'] for card in me['active'] + me['bench'] if card]
    held = [card['id'] for card in hand if card]
    threatened = any(threatening(card) for card in other['bench'])
    suggestions = []

    def propose(i, score, reason):
        suggestions.append((score, int(i in action), -i, reason))

    for i, option in enumerate(opts):
        kind = option['type']
        j = option.get('index')
        if style == 'front' and s['context'] == 0 and kind == 13:
            propose(i, 80 + int(option.get('attackId') in (154, 1226)), 'attack_now')
        if not isinstance(j, int) or j < 0:
            continue
        if option.get('playerIndex', seat) != seat:
            if (style == 'counter' and kind == 3 and option.get('area') == 5
                    and j < len(other['bench']) and threatening(other['bench'][j])):
                propose(i, 90, 'exposed_bench')
            continue
        if s['context'] == 0 and kind in (7, 9) and j < len(hand) and hand[j]:
            cid = hand[j]['id']
            if style == 'counter' and cid == 1182 and threatened:
                propose(i, 99, 'boss')
            if style == 'counter' and cid == 1229 and me['active'] and me['active'][0]['hp'] <= 260:
                propose(i, 98, 'heal')
            if style == 'setup' and c['turn'] <= 6 and cid in (1387, 1406, 85, 86) and cid not in board:
                propose(i, {1406: 95, 1387: 94, 85: 89, 86: 88}[cid], 'deploy')
        if (style == 'setup' and c['turn'] <= 6 and kind == 3 and option.get('area') == 1
                and s.get('deck') and j < len(s['deck']) and s['deck'][j]):
            cid = s['deck'][j]['id']
            missing = cid not in held and cid not in board
            if missing and cid in (1387, 85):
                propose(i, 95 if cid == 1387 else 93, 'find_basic')
            if missing and ((cid == 1406 and 1387 in board) or (cid == 86 and 85 in board)):
                propose(i, 94 if cid == 1406 else 92, 'find_evolution')
    if not suggestions:
        return action, None
    _, _, negative, reason = max(suggestions)
    result = [-negative]
    validate_action(view, result)
    return result, reason


def attach(actor, style):
    """Apply a stress policy to one new evaluation actor while keeping one GRU advance."""
    if hasattr(actor, 'stress_style'):
        raise ValueError('Actor already wrapped')
    original = actor.choose
    actor.stress_style = style
    actor.identity['stress_style'] = style

    def choose(obs):
        proposed, _ = advise(obs, original(obs), style)
        return proposed

    actor.choose = choose
    return actor
