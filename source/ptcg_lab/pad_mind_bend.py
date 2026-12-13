"""One public main-phase alternative for a frozen Poké Pad choice."""

POKE_PAD = 1152
MIND_BEND = 141


def competition(observation):
    menu = observation.get('select')
    current = observation.get('current')
    if not menu or menu.get('context') != 0 or not current:
        return None
    options = menu['option']
    hand = current['players'][current['yourIndex']]['hand']
    pads = [i for i, item in enumerate(options)
            if item['type'] == 7 and hand[item['index']]['id'] == POKE_PAD]
    attack = next((i for i, item in enumerate(options)
                   if item['type'] == 13 and item['attackId'] == MIND_BEND), None)
    return (pads, attack) if pads and attack is not None else None


def alternative(observation, base):
    """Offer the native Mind Bend action when DH1-off would spend Poké Pad."""
    choices = competition(observation)
    if choices is not None and len(base) == 1 and base[0] in choices[0]:
        return [choices[1]]
    return None
