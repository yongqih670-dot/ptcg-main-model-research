"""Power analysis for the three-arm draft, from NV01 seed-level variation."""
import json
import numpy as np
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'source'))
from lm.control import atomic

# NV01 observed per-seed means (from DIAGNOSTIC_FIXES decision paths / NV01_RESULTS)
B0=np.array([0.9133333,0.9366667,0.9100000,0.9300000,0.9200000,0.9133333])
M1=np.array([0.9533333,0.9033333,0.9266667,0.9000000,0.9000000,0.9333333])
d=M1-B0
z=lambda x:(x-x.mean())/x.std(ddof=1)
power={}
for target,alpha in ((.80,.05),(.90,.05)):
    zsum={.80:1.959964+0.841621,.90:1.959964+1.281552}[target]
    rows={}
    for n in (4,6,8):
        se=d.std(ddof=1)/np.sqrt(n)  # per-seed-diff sd carried over (conservative: same arms/eval size)
        rows[n]={'se_mean_diff':float(se),'mde':float(zsum*se)}
    power[f'power_{target}_alpha_{alpha}']=rows
out={'basis':{'nv01_per_seed_diffs':[float(x) for x in d],'per_seed_diff_sd':float(d.std(ddof=1)),
    'B0_seed_sd':float(B0.std(ddof=1)),'M1_seed_sd':float(M1.std(ddof=1)),
    'per_arm_300BO3_mean_sampling_se':float(np.sqrt(2*0.088/300)),
    'note':'diff sd 0.0306 already contains both seed-level arm variation and 300-BO3 sampling noise; used as the conservative estimate for the new round (same dose/eval size)'},
    'power':power,
    'conclusion':{'six_seeds_mde_80power':power['power_0.8_alpha_0.05'][6]['mde'],
        'adequate_for':'effects >= ~3.5-4 points; a successful LR fix plausibly exceeds this, but the effect size is unknown',
        'insufficient_for':'smaller effects -> the round must be declared exploratory in advance; no sample extension',
        'four_seeds_mde_80power':power['power_0.8_alpha_0.05'][4]['mde'],
        'recommendation':'keep 6 seeds; declare exploratory if the true effect is below the MDE; do not reduce to 4 seeds'}}
atomic(ROOT/'revision_20261031'/'POWER_ANALYSIS.json',out)
print(json.dumps(out['power'],indent=1))
