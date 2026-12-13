"""Fit hand likelihood ratios and win/draw/loss prediction from CABT v2 replays."""
import argparse
import gzip
import json
import random
from collections import Counter
from pathlib import Path

import torch
from torch.nn.functional import cross_entropy
from torch.utils.data import DataLoader, TensorDataset

from .hand_belief import HandBelief
from .learned_hand import SCHEMA, HandOutcomeModel, PublicHistory, hand_features, public_features
from .replay_data import actor_observation


def ids(hand):
    return [card["id"] for card in hand]


def examples(episode, rng, negatives):
    if (episode["name"] != "cabt" or episode["configuration"]["version"] != 2
            or episode["statuses"] != ["DONE", "DONE"]):
        raise ValueError("Expected a completed official CABT v2 replay")
    decks = [step["action"] for step in episode["steps"][1]]
    if any(not isinstance(deck, list) or len(deck) != 60 for deck in decks):
        raise ValueError("Replay is missing the submitted decks")
    history = [PublicHistory(), PublicHistory()]
    beliefs = [HandBelief([decks[1 - seat]]) for seat in (0, 1)]
    decisions = iter(
        row["observation"] for step in episode["steps"] for row in step
        if row["status"] == "ACTIVE" and row["observation"].get("select") is not None
    )
    round_rows = []
    for frame in episode["steps"][0][0]["visualize"]:
        truth = frame["current"]
        result = truth["result"]
        if result >= 0:
            for context, value_context, hands, seat in round_rows:
                yield context, value_context, hands, 1 if result == 2 else 2 * int(result == seat)
            round_rows.clear()
            continue
        decision = next(decisions, None)
        if decision is None:
            raise ValueError("Replay has more private frames than public decisions")
        public = actor_observation(decision)
        current = public["current"]
        seat = current["yourIndex"]
        if (current["turn"] != truth["turn"] or seat != truth["yourIndex"]
                or public["select"] is None
                or any(public["select"][key] != frame["select"][key] for key in ("minCount", "maxCount"))
                or any(current["players"][i]["handCount"] != truth["players"][i]["handCount"]
                       for i in (0, 1))
                or sorted(ids(current["players"][seat]["hand"] or []))
                != sorted(ids(truth["players"][seat]["hand"] or []))):
            raise ValueError("Replay public and private frames are misaligned")
        history[seat].update(public)
        belief = beliefs[seat]
        belief.update(public)
        if current["turn"] <= 0:
            continue
        hand = truth["players"][1 - seat]["hand"]
        if hand is None or any(card is None for card in hand):
            raise ValueError("Private training label missing")
        actual = ids(hand)
        if len(actual) != current["players"][1 - seat]["handCount"]:
            raise ValueError("Private training hand size differs from public count")
        worlds = belief.sample(public, decks[seat], rng, negatives)
        if not worlds or Counter(belief.hand.values()) - Counter(actual):
            continue
        hands = torch.stack([hand_features(actual)] + [hand_features(world[4]) for world in worlds])
        round_rows.append((public_features(public, history[seat].events),
                           public_features(public), hands, seat))
    if round_rows or next(decisions, None) is not None:
        raise ValueError("Replay has unmatched decisions or missing terminal labels")


def read_dataset(paths, rng, negatives, seen):
    rows = []
    for path in paths:
        reader = gzip.open if path.endswith(".gz") else open
        with reader(path, "rt", encoding="utf-8") as stream:
            episode = json.load(stream)
        series = episode["id"]
        if series in seen:
            raise ValueError(f"Repeated series ID across replay inputs: {series}")
        seen.add(series)
        rows.extend(examples(episode, rng, negatives))
    if not rows:
        raise ValueError("No aligned examples found")
    public, states, hands, labels = zip(*rows)
    return TensorDataset(torch.stack(public), torch.stack(states), torch.stack(hands),
                         torch.tensor(labels))


def losses(model, batch):
    public, states, hands, result = batch
    hand_logits = model.hand_scores(public, hands)
    hand_loss = cross_entropy(hand_logits, torch.zeros(len(public), dtype=torch.long))
    value_loss = cross_entropy(model.outcome(model.context(states)), result)
    return hand_loss, value_loss


@torch.no_grad()
def metrics(model, dataset):
    sums = [0.0, 0.0]
    for batch in DataLoader(dataset, batch_size=128):
        for index, loss in enumerate(losses(model, batch)):
            sums[index] += float(loss) * len(batch[0])
    return dict(examples=len(dataset), hand_nll=sums[0] / len(dataset), value_nll=sums[1] / len(dataset))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train", nargs="+", required=True)
    parser.add_argument("--validation", nargs="+", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--epochs", type=int, default=5)
    parser.add_argument("--negatives", type=int, default=15)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    if args.epochs < 1 or args.negatives < 1:
        parser.error("epochs and negatives must be positive")
    torch.set_num_threads(1)
    torch.manual_seed(args.seed)
    seen = set()
    train = read_dataset(args.train, random.Random(args.seed), args.negatives, seen)
    validation = read_dataset(args.validation, random.Random(args.seed + 1), args.negatives, seen)
    model = HandOutcomeModel()
    optimizer = torch.optim.AdamW(model.parameters(), lr=3e-4)
    loader = DataLoader(train, batch_size=128, shuffle=True)
    for _ in range(args.epochs):
        for batch in loader:
            optimizer.zero_grad()
            hand, value = losses(model, batch)
            (hand + value).backward()
            optimizer.step()
    results = dict(train=metrics(model, train), validation=metrics(model, validation),
                   parameters=sum(parameter.numel() for parameter in model.parameters()),
                   candidates=args.negatives + 1)
    with args.output.open("xb") as stream:
        torch.save(dict(schema=SCHEMA, model=model.state_dict(), metrics=results), stream)
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
