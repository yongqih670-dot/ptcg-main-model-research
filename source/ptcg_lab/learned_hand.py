"""Public-observation hand likelihood and terminal-outcome model."""
from collections import deque
import zlib

import torch
from torch import nn

from .hand_belief import visible_cards


WIDTH = 512
SCHEMA = "cabt-v2-hand-outcome-v1"


def _add(vector, key, strength=1.0):
    index = zlib.crc32(str(key).encode("ascii")) % WIDTH
    vector[index] += strength


class PublicHistory:
    def __init__(self):
        self.round = None
        self.events = deque(maxlen=64)

    def update(self, observation):
        current = observation["current"]
        round_id = current.get("round", 1)
        if self.round != round_id:
            self.round = round_id
            self.events.clear()
        seat = current["yourIndex"]
        for event in observation.get("logs") or ():
            if event.get("playerIndex") == 1 - seat:
                kind = int(event["type"])
                card = event.get("cardId", 0) if kind in (6, 10, 15) else 0
                self.events.append((kind, card or 0, event.get("fromArea", 0) or 0,
                                    event.get("toArea", 0) or 0, current["turn"]))


def public_features(observation, history=()):
    current = observation["current"]
    seat = current["yourIndex"]
    turn = current["turn"]
    vector = [0.0] * WIDTH
    _add(vector, ("turn", min(turn, 20)))
    _add(vector, ("first", current.get("firstPlayer") == seat))
    _add(vector, ("context", (observation.get("select") or {}).get("context", -1)))
    for relative_seat, physical_seat in enumerate((seat, 1 - seat)):
        player = current["players"][physical_seat]
        for key, value in (("hand", player["handCount"]), ("deck", player["deckCount"]),
                           ("prizes", len(player["prize"]))):
            _add(vector, (relative_seat, key, min(value, 60)))
            _add(vector, (relative_seat, key), value / 10)
        for zone in ("active", "bench"):
            for card in player[zone]:
                if card is not None:
                    _add(vector, (relative_seat, zone, card["id"]))
                    _add(vector, (relative_seat, zone, "energy"), len(card["energies"]))
                    _add(vector, (relative_seat, zone, "hp"), card["hp"] / 100)
        for card_id in visible_cards(current, physical_seat, False).values():
            _add(vector, ("public", relative_seat, card_id))
    for card in current["players"][seat].get("hand") or ():
        if card is not None:
            _add(vector, ("own-hand", card["id"]))
    for kind, card, source, destination, seen_turn in history:
        strength = 0.8 ** max(0, turn - seen_turn)
        _add(vector, ("history", kind, source, destination), strength)
        if card:
            _add(vector, ("history-card", kind, card), strength)
    return torch.tensor(vector, dtype=torch.float32)


def hand_features(hand):
    vector = [0.0] * WIDTH
    for card_id in hand:
        _add(vector, ("hand-card", card_id))
    return torch.tensor(vector, dtype=torch.float32)


class HandOutcomeModel(nn.Module):
    def __init__(self):
        super().__init__()
        self.context = nn.Sequential(nn.Linear(WIDTH, 96), nn.LayerNorm(96), nn.SiLU())
        self.hand = nn.Sequential(nn.Linear(WIDTH, 96), nn.SiLU())
        self.likelihood = nn.Sequential(nn.Linear(96 * 3, 48), nn.SiLU(), nn.Linear(48, 1))
        self.outcome = nn.Sequential(nn.Linear(96, 48), nn.SiLU(), nn.Linear(48, 3))

    def hand_scores(self, public, hands):
        context = self.context(public).unsqueeze(-2).expand(*hands.shape[:-1], 96)
        cards = self.hand(hands)
        return self.likelihood(torch.cat((context, cards, context * cards), dim=-1)).squeeze(-1)

    @torch.inference_mode()
    def posterior(self, observation, history, worlds):
        context = public_features(observation, history if getattr(self,'history_enabled',True) else ()).unsqueeze(0)
        hands = torch.stack([hand_features(world[4]) for world in worlds]).unsqueeze(0)
        # The proposals are already drawn from the finite-deck prior. These
        # learned log density ratios supply the additional evidence.
        logits = self.hand_scores(context, hands)[0]
        return logits.softmax(0).tolist()

    @torch.inference_mode()
    def leaf(self, observations, seat):
        if not observations:
            return []
        features = torch.stack([public_features(obs) for obs in observations])
        probabilities = self.outcome(self.context(features)).softmax(-1).tolist()
        return [p if obs["current"]["yourIndex"] == seat else p[::-1]
                for obs, p in zip(observations, probabilities)]


def load_hand_model(path):
    checkpoint = torch.load(path, map_location="cpu", weights_only=True)
    if checkpoint["schema"] != SCHEMA:
        raise ValueError("Unsupported hand-outcome checkpoint schema")
    model = HandOutcomeModel()
    model.load_state_dict(checkpoint["model"], strict=True)
    model.history_enabled=checkpoint.get('feature_mode','history')=='history'
    return model.eval()
