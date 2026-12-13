import random
import unittest
from collections import Counter

from ptcg_lab.hand_belief import HandBelief
from ptcg_lab.learned_hand import HandOutcomeModel, PublicHistory, public_features
import torch
from ptcg_lab.opponent_hand_search import OpponentHandSearchAgent, action_value, weighted_outcomes


def player(seat):
    return dict(active=[], bench=[], discard=[], prize=[None] * 6,
                handCount=5, deckCount=49,
                hand=[dict(id=1, serial=i, playerIndex=0) for i in range(5)] if seat == 0 else None)


class HandSearchTests(unittest.TestCase):
    def test_hand_reveal_and_hidden_move(self):
        obs = dict(current=dict(round=1, yourIndex=0, stadium=[], players=[player(0), player(1)]),
                   select={}, logs=[dict(type=6, playerIndex=1, serial=100, cardId=2,
                                         fromArea=1, toArea=2)])
        deck = [1] * 60
        prior = [2] * 2 + [3] * 58
        belief = HandBelief([prior, [4] * 60])
        belief.update(obs)
        worlds = belief.sample(obs, deck, random.Random(4), 20)
        self.assertEqual(len(worlds), 20)
        for _, _, other_deck, prizes, hand, _ in worlds:
            self.assertIn(2, hand)
            self.assertEqual(len(hand), 5)
            self.assertEqual(Counter(other_deck + prizes + hand), Counter(prior))
        obs["logs"] = [dict(type=7, playerIndex=1, fromArea=2, toArea=1)]
        belief.update(obs)
        worlds = belief.sample(obs, deck, random.Random(4), 20)
        self.assertTrue(any(2 not in world[4] for world in worlds))

    def test_public_features_ignore_private_opponent_hand(self):
        obs = dict(current=dict(round=1, turn=2, yourIndex=0, players=[player(0), player(1)]),
                   select=dict(context=0), logs=[])
        history = PublicHistory()
        history.update(obs)
        original = public_features(obs, history.events)
        obs["current"]["players"][1]["hand"] = [dict(id=1213, serial=77)]
        self.assertTrue(torch.equal(original, public_features(obs, history.events)))
        obs["logs"] = [dict(type=10, playerIndex=1, cardId=1213)]
        history.update(obs)
        self.assertFalse(torch.equal(original, public_features(obs, history.events)))

    def test_all_main_actions_compete(self):
        agent = OpponentHandSearchAgent.__new__(OpponentHandSearchAgent)
        agent.candidates = 1
        obs = dict(select=dict(context=0, minCount=1, maxCount=1,
                               option=[dict(type=7), dict(type=8), dict(type=14)]))

        class FixedRanking:
            def score(self, observation, option):
                return option["type"]

        self.assertEqual(agent.candidate_actions(obs, [2], FixedRanking()), [[2], [1], [0]])

    def test_posterior_can_change_action_ranking(self):
        win, loss, draw = [0, 0, 1], [1, 0, 0], [0, 1, 0]
        self.assertGreater(action_value(weighted_outcomes([win, loss], [0.8, 0.2]), 0.5),
                           action_value(draw, 0.5))
        self.assertLess(action_value(weighted_outcomes([win, loss], [0.2, 0.8]), 0.5),
                        action_value(draw, 0.5))

    def test_risk_uses_conditional_values_at_equal_average(self):
        distribution = [0.5, 0.0, 0.5]
        weights = [0.5, 0.5]
        stable, swing = [0.5, 0.5], [0.0, 1.0]
        self.assertGreater(action_value(distribution, 0.7, stable, weights),
                           action_value(distribution, 0.7, swing, weights))
        self.assertLess(action_value(distribution, 0.3, stable, weights),
                        action_value(distribution, 0.3, swing, weights))

    def test_trainable_hand_scores(self):
        model = HandOutcomeModel()
        context = torch.randn(2, 512)
        hands = torch.randn(2, 3, 512)
        optimizer = torch.optim.SGD(model.parameters(), lr=0.1)
        old = model.hand_scores(context, hands)
        loss = torch.nn.functional.cross_entropy(old, torch.zeros(2, dtype=torch.long))
        loss.backward()
        optimizer.step()
        new = model.hand_scores(context, hands)
        self.assertLess(torch.nn.functional.cross_entropy(new, torch.zeros(2, dtype=torch.long)),
                        loss)


if __name__ == "__main__":
    unittest.main()
