"""Legal Boss's Orders prompts and factual tactical outcome accounting."""
from collections import Counter

BOSS = 1182


def boss_plays(obs):
    selection, current = obs.get('select'), obs.get('current')
    if not selection or not current or current['turn'] <= 0 or current['result'] >= 0:
        return ()
    if (selection['context'],selection['minCount'],selection['maxCount']) not in ((0,1,1),('Main',1,1)):
        return ()
    hand = current['players'][current['yourIndex']].get('hand') or []
    return tuple(i for i,o in enumerate(selection['option']) if o['type'] in (7,'Play')
                 and 0<=o['index']<len(hand) and hand[o['index']] is not None and hand[o['index']]['id']==BOSS)


def switch_targets(obs, seat):
    selection, current = obs.get('select'),obs['current']
    if not selection or current['yourIndex'] != seat or selection['context'] not in (3,'Switch'):
        return {}
    if (selection['minCount'],selection['maxCount']) != (1,1):
        return {}
    bench = current['players'][1-seat]['bench']
    return {i:bench[o['index']] for i,o in enumerate(selection['option'])
            if o['type'] in (3,'Card') and o.get('playerIndex')==1-seat and o.get('area') in (5,'Bench')
            and 0<=o['index']<len(bench) and bench[o['index']] is not None}


def board(observation):
    return {card['serial']:card for player in observation['current']['players'] for zone in ('active','bench')
            for card in player[zone] if card is not None}


def battle_events(before, after, logs):
    """Require lethal HP evidence for board-to-discard KOs; count direct prize draws."""
    positions = board(before)
    hp = {serial:card['hp'] for serial,card in positions.items()}
    knockouts, prizes, board_discards = Counter(),Counter(),Counter()
    for log in logs:
        kind, who = log['type'],log.get('playerIndex')
        serial = log.get('serial')
        if kind in ('HpChange',16) and serial in hp:
            hp[serial] += log['value']
        if kind not in ('MoveCard','MoveCardReverse',6,7) or who not in (0,1):
            continue
        start, end = log['fromArea'],log['toArea']
        if start in (4,5,'Active','Bench') and end in (3,'Discard'):
            board_discards[1-who] += 1
            if serial in hp and hp[serial] <= 0:
                knockouts[1-who] += 1
        if start in (6,'Prize') and end in (2,'Hand'):
            prizes[who] += 1
    # Some effects move prizes through another zone; keep the net visible count as a separate measure.
    old,new = before['current']['players'],after['current']['players']
    return {'knockouts':[knockouts[s] for s in (0,1)],'prize_draws':[prizes[s] for s in (0,1)],
            'board_discards':[board_discards[s] for s in (0,1)],
            'net_prizes':[len(old[s]['prize'])-len(new[s]['prize']) for s in (0,1)]}
