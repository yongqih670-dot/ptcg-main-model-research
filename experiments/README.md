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
