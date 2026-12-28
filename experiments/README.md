# Closed experiments

[Scope, missing values and verification](../CONTRIBUTING.md) · [Registry](registry.json)

Stage | Scope | Decision | Selected result
---|---|---|---
[TR16](../research/autonomy/TR16-result.json) | 3,200 primary_BO3 | not_promoted | 997 vs 970 wins, 1600 each. Inconclusive.
[DM1](../reports/DM1/STAGE_REPORT.md) | 1,800 formal_BO3 | deck_selected | D1 vs D0 118/200. Frozen weights.
[DM2](../reports/DM2/STAGE_REPORT.md) | 4,880 formal_BO3 | candidate | D1 ENERGY vs D0 ENERGY 229/400.
[DM3](../reports/DM3/STAGE_REPORT.md) | 3,760 formal_BO3 | candidate | D1 vs DM2 200/400.
[DM4](../reports/DM4/STAGE_REPORT.md) | 4,160 formal_BO3 | retained | 217/400 vs DM3. CI includes 50%.
[DM5](../reports/DM5/STAGE_REPORT.md) | 10,800 formal_BO3 | not_promoted | B minus A on C: -1.33 pp.
[DM6](../reports/DM6/STAGE_REPORT.md) | 14,200 formal_BO3 | not_promoted | L1 and F1 vs DM4 40.30% and 34.50%.
[DM7](../reports/DM7/STAGE_REPORT.md) | 15,480 formal_BO3 | not_promoted | A/B/C vs DM4 39.17%, 41.83%, 44.17%.
[DM8](../experiments/DM8.json) | 129,200 evaluation_BO3 | not_promoted | D1A and F1D vs DM4 205/400 and 158/400.
[DM9](../experiments/DM9.json) | 800 calibration_BO3 | stopped | Failed behavior, tempo and score gates. No PPO.
[OP1](../experiments/OP1.json) | 1,200 calibration_BO3 | opponent_only | V6 won 87/100 vs each of focus and old. No superiority established.
[KD1](../experiments/KD1.json) | 384 sampled_series | keep_baseline | Paired score delta +0.17 pp, CI [-1.13, +1.48]. No BO3 improvement established.
[V6-verify](../experiments/V6-verify.json) | 6,720 BO3 | candidate | SWA vs DM4 +2.70 pp [0.09, 5.33]. SWA vs v61 inconclusive.
[V6-generalization](../experiments/V6-generalization.json) | 9,600 BO3 | candidate | SWA vs DM4 +2.125 pp [-0.09, 4.31]. Transfer inconclusive.
[KD2](../experiments/KD2.json) | 896 sampled_series | keep_baseline | Filtered sequence -1.41 pp. Separate handback test -0.89 pp. No fresh match estimate.
[KD3](../experiments/KD3.json) | 5,040 BO3 | keep_baseline | Long vs original +1.25 pp [-1.79, 4.29]. Keep DM4.
[OP1AB](../experiments/OP1AB.json) | 16,800 BO3 | keep_baseline | Held-out B-A 0 pp [-0.21, 0.21]. Ceiling limits inference.
[SP1](../experiments/SP1.json) | 4,800 BO3 | not_promoted | Target +1.33 pp [-2.25, 4.92]. Only 2 of 4 positive.
[DK1](../experiments/DK1.json) | 4,800 BO3 | keep_baseline | 43e36f vs 888f target +2.58 pp, safety -5.42 pp. Keep 888f.
[DK2](../experiments/DK2.json) | 4,800 BO3 | keep_baseline | 8457b60 vs 888f target +3.54 pp, safety -4.25 pp. Keep 888f.
[DK3](../experiments/DK3.json) | 4,800 BO3 | keep_baseline | Delay vs original on 8457b60: target -1.67 pp, Luc2 below floor. No change.
[FT1](../experiments/FT1.json) | 4,800 BO3 | not_promoted | Target -2.25 pp, safety -4.21 pp. Retain V6 and 888f.
[GT1](../experiments/GT1.json) | 480 BO3 | not_promoted | Ground5 49/240 vs GT1 4/240. Reject GT1.
[GT2](../experiments/GT2.json) | 4,800 BO3 | not_promoted | Ground vs Dragapult +7.83 pp. Both pressure gates missed.
[GT3](../experiments/GT3.json) | 4,800 BO3 | opponent_only | Ground vs Dragapult +10.67 pp. Reply 49.61% below 50%. Later exception for training only.
