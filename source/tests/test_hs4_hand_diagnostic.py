import unittest
from collections import Counter
from itertools import product
from math import factorial
import random

from ptcg_lab.hs4_hand_diagnostic import condition_on_current_hand, world_bank
from ptcg_lab.hs4_repaired_prior import Completion, RepairedProposal, regularize_posterior
from scripts.hs4_report import pair_differences


class HandDiagnosisTests(unittest.TestCase):
    def test_completion_probability_and_current_hand_condition_match_enumeration(self):
        groups = {('name', 'same-name variants'): [1, 2], ('ace', ''): [3, 4]}
        masses = {1: .1, 2: .2, 3: .3, 4: .4}
        required = Counter({1: 2})
        observed = Counter({1: 2, 2: 1})
        size = 3
        completion = Completion(groups, masses, required, observed - required, size)
        total = hand_mass = 0.
        for slots in product(masses, repeat=size):
            counts = Counter(slots) + required
            if counts[1] + counts[2] > 4 or counts[3] + counts[4] > 1 or not counts[2]:
                continue
            weight = masses[slots[0]] * masses[slots[1]] * masses[slots[2]]
            total += weight
            if slots[0] == 4:
                hand_mass += weight
        self.assertAlmostEqual(completion.mass * factorial(size), total)
        constraints = {'required': required, 'observed': observed, 'known_hand': [], 'sizes': (2, 0, 1)}
        model = RepairedProposal(constraints, None, groups, masses, completion, 1.)
        tail, _, conditioned_mass, _, actual = model.condition([4])
        self.assertAlmostEqual(conditioned_mass / size, hand_mass / total)
        self.assertEqual(actual, [4])
        for seed in range(10):
            self.assertIn(2, tail.sample(random.Random(seed)))

    def test_weight_regularization_keeps_ranking_and_unmodified_valid_weights(self):
        final, stats = regularize_posterior([.96, .04, 0, 0, 0, 0, 0, 0])
        self.assertAlmostEqual(sum(final), 1.)
        self.assertAlmostEqual(stats['final_ess'], 4.)
        self.assertGreater(final[0], final[1])
        self.assertGreater(final[1], final[2])
        uniform, stats = regularize_posterior([1] * 8)
        self.assertEqual(uniform, [.125] * 8)
        self.assertEqual(stats['posterior_fraction'], 1.)

    def test_current_truth_conditions_public_deck_mixture(self):
        proposal = {'compatible': [([11, 11, 11, 22], 0), ([11, 22, 22, 22], 0)], 'weights': [1., 1.],
                    'known_hand': [33], 'sizes': (2, 1, 1), 'own_pool': [4, 5], 'own_draws': 2,
                    'own_prizes': [], 'other_prizes': [None]}
        conditioned = condition_on_current_hand(proposal, [11, 33])
        self.assertEqual(conditioned[1], [3., 1.])
        self.assertIsNone(condition_on_current_hand(proposal, [11, 22]))
        scoring, score_seeds = world_bank(proposal, 'fixture', 'score-current-hand', 8, conditioned)
        public, public_seeds = world_bank(proposal, 'fixture', 'score-public', 8)
        _, select_seeds = world_bank(proposal, 'fixture', 'select-public', 8)
        self.assertEqual(score_seeds, public_seeds)
        self.assertFalse(set(select_seeds) & set(score_seeds))
        self.assertEqual([w[0] for w in scoring], [w[0] for w in public])
        self.assertTrue(all(Counter(w[4]) == Counter([11, 33]) and len(w[2]) == 2 for w in scoring))

    def test_paired_terminal_bounds_include_partial_information(self):
        root = {'choices': {'A': 0, 'rule': 1, 'HS2': 1}, 'banks': {'public': {
            '0': [{'terminal_score': 0.}, {'terminal_score': .5}, {'terminal_score': None}],
            '1': [{'terminal_score': 1.}, {'terminal_score': None}, {'terminal_score': 1.}]}}}
        self.assertEqual(pair_differences(root, 'public', 'rule', 'A', 3), (.5, 2.5, 1., 1., True))
        self.assertEqual(pair_differences(root, 'current_hand', 'rule', 'HS2', 3), (0., 0., 0., 0., False))
        self.assertEqual(pair_differences(root, 'current_hand', 'rule', 'A', 3), (-3., 3., 0., 0., True))


if __name__ == '__main__':
    unittest.main()
