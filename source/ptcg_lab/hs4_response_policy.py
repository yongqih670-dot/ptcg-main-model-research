"""Actor-visible legal-action policy for the opponent inside a search branch."""
import math
import zlib

import numpy as np
import torch
from torch import nn

from .agents import validate_action
from .learned_hand import public_features, WIDTH

OPTION_WIDTH = 96
STATE_WIDTH = WIDTH + 8
SCHEMA = 'HS4_opponent_response_v1'


def token(vector, key):
    vector[zlib.crc32(str(key).encode('utf-8')) % (OPTION_WIDTH - 12)] += 1


def visible_option_card(option, public, acting):
    kind = option['type']
    index = option.get('index')
    if index is None or type(index) is not int or index < 0:
        return None
    seat = option.get('playerIndex', acting)
    player = public['current']['players'][seat if seat in (0, 1) else acting]
    if kind in (7, 'Play', 8, 'Attach', 9, 'Evolve', 11, 'Discard'):
        cards = public['current']['players'][acting].get('hand') or ()
    else:
        area = option.get('area', option.get('inPlayArea'))
        zone = {2: 'hand', 'Hand': 'hand', 3: 'discard', 'Discard': 'discard', 4: 'active', 'Active': 'active',
                5: 'bench', 'Bench': 'bench', 6: 'prize', 'Prize': 'prize'}.get(area)
        if zone == 'hand' and seat != acting:
            return None
        cards = ((public['select'].get('deck') or ()) if area in (1, 'Deck') and seat == acting
                 else (player.get(zone) or ()) if zone else ())
    return cards[index] if index < len(cards) else None


def features(public, cards, attacks):
    current, select = public['current'], public['select']
    seat = current['yourIndex']
    if any(current['players'][1-seat].get('hand') or ()):
        raise ValueError('Response features received a hidden nonacting hand')
    history = [(event['type'], event.get('cardId') or 0, event.get('fromArea') or 0,
                event.get('toArea') or 0, current['turn']) for event in (public.get('logs') or ())[-24:]]
    state = np.empty(STATE_WIDTH, dtype=np.float32)
    state[:WIDTH] = public_features(public, history).numpy()
    state[WIDTH:] = [min(current['turn'], 60)/60, min(current.get('turnActionCount', 0), 60)/60,
                     float(current.get('supporterPlayed', False)), float(current.get('energyAttached', False)),
                     float(current.get('retreated', False)), float(current.get('stadiumPlayed', False)),
                     select['minCount']/10, select['maxCount']/10]
    options = np.zeros((len(select['option']) + 1, OPTION_WIDTH), dtype=np.float32)
    for i, option in enumerate(select['option']):
        out = options[i]
        area = option.get('area', option.get('inPlayArea'))
        kind = option['type']
        attack_id = option.get('attackId')
        card = visible_option_card(option, public, seat)
        card_id = card.get('id', 0) if card else option.get('cardId', 0) or 0
        master = cards.get(card_id, {})
        target = next(iter(current['players'][1-seat].get('active') or ()), None)
        base_damage = attacks.get(attack_id, {}).get('damage') or 0
        for key in (('type', kind), ('area', kind, area), ('card', card_id), ('type_card', kind, card_id),
                    ('attack', attack_id), ('context_type', select['context'], kind)):
            token(out, key)
        out[-12:] = [i/60, min(option.get('index') or 0, 60)/60, float(option.get('playerIndex') == seat),
                     float(option.get('playerIndex') == 1-seat), float(master.get('basic', False)),
                     float(master.get('ex', False)), float(master.get('aceSpec', False)), base_damage/400,
                     float(bool(target and base_damage >= target['hp'] and attack_id)),
                     float(card.get('hp', 0))/400 if card else 0., len(card.get('energies') or ())/10 if card else 0., 0.]
    options[-1, -1] = 1.
    return state, options


class ResponseModel(nn.Module):
    def __init__(self):
        super().__init__()
        self.state = nn.Linear(STATE_WIDTH, 64)
        self.option = nn.Linear(OPTION_WIDTH, 64)
        self.score = nn.Linear(64, 1)


def encoded_batch(examples):
    count = len(examples)
    width = max(len(example[1]) for example in examples)
    phases = max(len(example[2]) for example in examples)
    states = np.stack([row[0] for row in examples]).astype(np.float32)
    opts = np.zeros((count, width, OPTION_WIDTH), dtype=np.float32)
    valid = np.zeros((count, phases, width), dtype=np.bool_)
    targets = np.full((count, phases), -100, dtype=np.int64)
    for i, (_, options, sequence, minimum) in enumerate(examples):
        n = len(options) - 1
        opts[i, :n+1] = options
        unused = np.ones(n, dtype=np.bool_)
        for step, choice in enumerate(sequence):
            valid[i, step, :n] = unused
            valid[i, step, n] = step >= minimum
            targets[i, step] = choice
            if choice < n:
                unused[choice] = False
        # Padded times still need a finite denominator for stable gradients.
        valid[i, len(sequence):, n] = True
    return tuple(torch.from_numpy(a) for a in (states, opts, valid, targets))


def loss_and_accuracy(model, examples):
    states, options, masks, target = encoded_batch(examples)
    state, opt = model.state(states), model.option(options)
    history = torch.zeros_like(state)
    logits = []
    batch = torch.arange(len(states))
    for step in range(target.shape[1]):
        score = model.score((state[:, None] + opt + history[:, None] / math.sqrt(step + 1)).tanh()).squeeze(-1)
        logits.append(score.masked_fill(~masks[:, step], -torch.inf))
        history = history + opt[batch, target[:, step].clamp_min(0)]
    scores = torch.stack(logits, dim=1)
    loss = nn.functional.cross_entropy(scores.flatten(0, 1), target.flatten(), ignore_index=-100)
    return loss, int((scores.argmax(dim=-1) == target).sum()), int((target >= 0).sum())


class ResponsePolicy:
    def __init__(self, model, cards, attacks):
        self.cards, self.attacks = cards, attacks
        self.ws, self.bs, self.wo, self.bo, self.wh, self.bh = (
            value.detach().cpu().numpy().copy() for value in model.state_dict().values())

    def choose(self, public):
        selection = public['select']
        minimum, maximum = selection['minCount'], selection['maxCount']
        n = len(selection['option'])
        if n <= 1 and minimum == maximum:
            return list(range(minimum))
        if not maximum:
            return []
        state, options = features(public, self.cards, self.attacks)
        common = self.ws @ state + self.bs
        opt = options @ self.wo.T + self.bo
        hist = np.zeros_like(common)
        chosen = []
        for i in range(min(maximum, n)):
            scores = (np.tanh(common + opt + hist / math.sqrt(i + 1)) @ self.wh.T).ravel()
            scores[chosen] = -np.inf
            if i < minimum:
                scores[n] = -np.inf
            choice = int(scores.argmax())
            if choice == n:
                break
            chosen.append(choice)
            hist += opt[choice]
        validate_action(public, chosen)
        return chosen


def append_stop(selection, action):
    stop = len(selection['option'])
    return list(action) + ([stop] if len(action) < min(stop, selection['maxCount']) else [])
