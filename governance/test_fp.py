"""CPU regressions for independent FP code. No external runtime required."""
import copy
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from ptcg_lab.fp_eval import bootstrap_diff_ci, stratified_scores
from ptcg_lab.fp_league import dual_seat_bo3_weights, history_snapshot_weights
from ptcg_lab.fp_ppo_math import critic_calibration_metrics, dual_lambda_gae


class FPTests(unittest.TestCase):
    def test_1_dual_lambda_gae_exact_math(self):
        """Verify dual_lambda_gae against closed-form analytical equations."""
        from ptcg_lab.fp_ppo_math import dual_lambda_gae

        # Two episodes: len 4 (R=+1) and len 3 (R=-1)
        vs1 = [0.2, 0.3, 0.5, 0.7]
        vs2 = [-0.1, -0.4, -0.6]
        decs = []
        for k, v in enumerate(vs1):
            decs.append({
                'series_id': 0, 'round': 1, 'learner_seat': 0, 'policy_version': '0',
                'sequence_start': k == 0, 'sequence_index': k, 'terminal': k == len(vs1) - 1,
                'steps': [{'rows': None}], 'old_value': v, 'reward': 1.0 if k == len(vs1) - 1 else 0.0,
            })
        for k, v in enumerate(vs2):
            decs.append({
                'series_id': 0, 'round': 1, 'learner_seat': 1, 'policy_version': '0',
                'sequence_start': k == 0, 'sequence_index': k, 'terminal': k == len(vs2) - 1,
                'steps': [{'rows': None}], 'old_value': v, 'reward': -1.0 if k == len(vs2) - 1 else 0.0,
            })

        # Case A: lam_critic=1.0 -> critic returns MUST equal exact terminal reward R_T for every step
        adv_a, ret_c1 = dual_lambda_gae(decs, gamma=1.0, lam_actor=0.95, lam_critic=1.0)
        assert np.allclose(ret_c1[:4], 1.0, atol=1e-6), f"MC return mismatch: {ret_c1[:4]}"
        assert np.allclose(ret_c1[4:], -1.0, atol=1e-6), f"MC return mismatch: {ret_c1[4:]}"

        # Case B: Exact constant-bias invariance of GAE(gamma=1, lam<1) on non-terminal TD residuals:
        # Adding constant bias b to V(s) changes A_t^(lam) by EXACTLY -(lam^(T-1-t)) * b!
        bias = 0.25
        decs_biased = copy.deepcopy(decs)
        for d in decs_biased:
            d['old_value'] += bias
        adv_b, _ = dual_lambda_gae(decs_biased, gamma=1.0, lam_actor=0.95, lam_critic=0.98)
        for k in range(4):
            expected_shift = -(0.95 ** (3 - k)) * bias
            actual_shift = float(adv_b[k] - adv_a[k])
            assert abs(actual_shift - expected_shift) < 1e-6, (k, actual_shift, expected_shift)

        # Case C: Episode boundary isolation (episode 2 must not leak into episode 1)
        adv_sep, _ = dual_lambda_gae(decs[:4], gamma=1.0, lam_actor=0.95, lam_critic=0.98)
        assert np.allclose(adv_a[:4], adv_sep, atol=1e-6)


    def test_2_pfsp_math_and_properties(self):
        """Verify PFSP priority peak, anti-forgetting floor, and hard-matchup prioritization."""
        from ptcg_lab.fp_league import PFSPScheduler

        opps = ['hard_7pct', 'challenge_25pct', 'even_50pct', 'easy_95pct']
        sched = PFSPScheduler(opps, beta=2.0, c0=0.15, floor_mass=0.15, ema_decay=1.0, prior_alpha=0.01)
        # Peak of (1-p)^2 * (p + 0.15) is analytically at p* = (1 - 2*0.15)/3 = 0.2333...
        p_star = (1.0 - 2.0 * 0.15) / 3.0
        assert sched.priority(p_star) > sched.priority(p_star - 0.05)
        assert sched.priority(p_star) > sched.priority(p_star + 0.05)

        for _ in range(100):
            sched.observe('hard_7pct', 1.0 if _ < 7 else -1.0)
            sched.observe('challenge_25pct', 1.0 if _ < 25 else -1.0)
            sched.observe('even_50pct', 1.0 if _ < 50 else -1.0)
            sched.observe('easy_95pct', 1.0 if _ < 95 else -1.0)

        w = sched.weights()
        assert abs(sum(w.values()) - 1.0) < 1e-9
        # Floor guarantee: every opponent >= floor_mass / K
        for oid, val in w.items():
            assert val >= 0.15 / len(opps) - 1e-9, (oid, val)
        # Priority ordering: challenge_25pct > hard_7pct > even_50pct >> easy_95pct
        assert w['challenge_25pct'] > w['hard_7pct'] > w['even_50pct'] > w['easy_95pct'] * 4.0, w
        # Round-trip serialization
        s2 = PFSPScheduler.from_state_dict(sched.state_dict())
        assert s2.weights() == w




    def test_lineage(self):
        from collections import Counter
        from public_sync import archive, ROOT
        from server_inventory import CHECKOUTS, EXCEPTIONS, PORTS
        frozen = set(archive().values())
        for tag, row in CHECKOUTS.items():
            self.assertEqual(sum(row["counts"].values()), row["total"])
            seen = Counter()
            names = set()
            for name, sha, category, status, sources in EXCEPTIONS:
                if tag not in sources.split(","):
                    continue
                self.assertNotIn(name, names)
                names.add(name)
                self.assertEqual(sha in frozen, category in ("legacy", "elsewhere"))
                seen[category] += 1
            self.assertEqual(dict(seen), {k: n for k, n in row["counts"].items() if k != "same"})
        self.assertEqual(CHECKOUTS["main"]["inventory_sha256"], CHECKOUTS["PB2"]["inventory_sha256"])
        for name, sha, destination in PORTS:
            self.assertRegex(sha, "^[0-9a-f]{64}$")
            self.assertTrue((ROOT / destination).is_file())

    def test_sequences(self):
        first = dict(series_id=1, round=1, learner_seat=0, policy_version=1, sequence_start=True,
                     sequence_index=0, steps=[{}], terminal=True, old_value=.5, reward=1)
        self.assertEqual(critic_calibration_metrics([first])["all"]["mse"], .25)
        for bad in ([dict(first, terminal=False)], [first, first],
                    [first, dict(first, series_id=2, policy_version=2)]):
            with self.assertRaises(ValueError):
                dual_lambda_gae(bad)

    def test_seat_weights(self):
        latest, hist, fixed = dual_seat_bo3_weights(.15, .1)
        self.assertAlmostEqual(2 * latest / (2 * latest + hist + fixed), .15)
        self.assertAlmostEqual(sum(history_snapshot_weights(20)), 1.)
        with self.assertRaises(ValueError):
            dual_seat_bo3_weights(.8, .5)

    def test_bootstrap(self):
        self.assertEqual(bootstrap_diff_ci([0, .5], [.5, 1], 300)["ci95"], [.5, .5])
        with self.assertRaises(ValueError):
            bootstrap_diff_ci([0], [0, 1])
        np.testing.assert_allclose(stratified_scores([(20, 0, 0), (0, 1, 0)], 100), .75)
        with self.assertRaises(ValueError):
            stratified_scores([(0, 0, 0)])


if __name__ == "__main__":
    unittest.main(verbosity=2)
