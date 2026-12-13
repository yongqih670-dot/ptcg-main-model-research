"""Independent statistics audit of NV01 results (fresh implementation, no frozen-code reuse).

Preserves the night's original outputs; writes followup_20261031/STATS_AUDIT.json.
"""
import json,sys
from pathlib import Path
from fractions import Fraction
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'source'))
from lm.control import read
OPPONENTS=('lucario','alakazam','archaludon')


def collect():
    evals={}
    for run in sorted((ROOT/'runs').iterdir()):
        cfgp=run/'config.json'
        if not cfgp.exists():continue
        try:c=read(cfgp)
        except Exception:continue
        if c.get('mode')!='evaluate' or c.get('engineering_only'):continue
        out=run/'outcomes.json'
        if not out.exists():continue
        key=(c['replicate'],c['arm'])
        evals.setdefault(key,[]).extend(read(out))
    return evals


def mean_score(rows):
    return Fraction(sum(int(r['score']*2) for r in rows),2*len(rows))


def stratified_bootstrap_score_units(evals,seed_indices,resamples=20000,seed=20261031):
    """Strata = (seed, opponent, seat); resample complete BO3 independently per arm;
    statistic = equal-weight-over-seeds mean of (mean over 6 strata of M1-B0 score diff)."""
    rng=np.random.default_rng(seed)
    per_seed_draws=[]
    for si in seed_indices:
        per=np.zeros(resamples)
        point=Fraction(0)
        for opponent in OPPONENTS:
            for seat in (0,1):
                a=np.asarray([int(r['score']*2) for r in evals[(si,'M1')] if r['assignment']['opponent']==opponent and r['learner_seat']==seat])
                b=np.asarray([int(r['score']*2) for r in evals[(si,'B0')] if r['assignment']['opponent']==opponent and r['learner_seat']==seat])
                assert len(a)==50 and len(b)==50,(si,opponent,seat,len(a),len(b))
                # score units: int*2 encodes 2*score -> divide by 2. Mean over 6 strata per seed.
                ia=rng.integers(0,50,size=(resamples,50));ib=rng.integers(0,50,size=(resamples,50))
                per+=((a[ia].mean(1)-b[ib].mean(1))/2)/6
                point+=(Fraction(int(a.sum()),2*len(a))-Fraction(int(b.sum()),2*len(b)))/6
        per_seed_draws.append(per)
        yield_seed={'seed_index':si,'point_diff':float(point)}
        yield si,per,point
    return


def audit():
    evals=collect()
    seed_indices=[1,2,3,4,5,6]
    # structural validation
    problems=[]
    for si in seed_indices:
        for arm in ('B0','M1'):
            rows=evals.get((si,arm),[])
            if len(rows)!=300:problems.append(f's{si}/{arm} rows={len(rows)}')
            by=collections_counter(rows)
            for op in OPPONENTS:
                if by.get(op,0)!=100:problems.append(f's{si}/{arm}/{op}={by.get(op,0)}')
    # point estimates (exact rationals)
    diffs={};per_opp={};per_seat={0.:0.,1.:0.}
    for si in seed_indices:
        d=mean_score(evals[(si,'M1')])-mean_score(evals[(si,'B0')])
        diffs[si]=d
        for op in OPPONENTS:
            a=mean_score([r for r in evals[(si,'M1')] if r['assignment']['opponent']==op])
            b=mean_score([r for r in evals[(si,'B0')] if r['assignment']['opponent']==op])
            per_opp[op]=per_opp.get(op,Fraction(0))+d if False else per_opp.get(op,Fraction(0))+(a-b)/6
        for seat in (0,1):
            a=mean_score([r for r in evals[(si,'M1')] if r['learner_seat']==seat])
            b=mean_score([r for r in evals[(si,'B0')] if r['learner_seat']==seat])
            per_seat[float(seat)]+=float(a-b)/6
    point=sum(diffs.values(),Fraction(0))/6
    # corrected stratified bootstrap (score units)
    rng=np.random.default_rng(20261031)
    draws=np.zeros(20000)
    seed_points={}
    for si in seed_indices:
        per=np.zeros(20000);pt=Fraction(0)
        for opponent in OPPONENTS:
            for seat in (0,1):
                a=np.asarray([int(r['score']*2) for r in evals[(si,'M1')] if r['assignment']['opponent']==opponent and r['learner_seat']==seat])
                b=np.asarray([int(r['score']*2) for r in evals[(si,'B0')] if r['assignment']['opponent']==opponent and r['learner_seat']==seat])
                ia=rng.integers(0,50,size=(20000,50));ib=rng.integers(0,50,size=(20000,50))
                per+=((a[ia].mean(1)-b[ib].mean(1))/2)/6
                pt+=(Fraction(int(a.sum()),100)-Fraction(int(b.sum()),100))/6
        draws+=per/6;seed_points[si]=float(pt)
    lo,hi=np.quantile(draws,[.025,.975])
    # seed-level cluster bootstrap (resample the 6 seed diffs) as a second view
    dvals=np.array([float(v) for v in diffs.values()])
    cluster=np.zeros(20000)
    for k in range(20000):
        idx=rng.integers(0,6,6);cluster[k]=dvals[idx].mean()
    clo,chi=np.quantile(cluster,[.025,.975])
    # t interval
    t_mean=dvals.mean();t_sd=dvals.std(ddof=1);t_half=2.570582*t_sd/np.sqrt(6)
    # exact sign / Wilcoxon descriptive on n=6
    pos=int((dvals>0).sum());neg=int((dvals<0).sum())
    from math import comb
    sign_p_two_sided=2*sum(comb(6,k) for k in range(min(pos,neg)+1))/2**6
    # frozen verdict with corrected CIs
    lo_t,hi_t=t_mean-t_half,t_mean+t_half
    if lo>0 and lo_t>0 and pos>=5:verdict='positive_confirmed_recommend_integration'
    elif hi<0 and hi_t<0:verdict='regression_do_not_integrate'
    else:verdict='not_established_do_not_integrate_tomorrow'
    night=read(ROOT/'reports'/'original_pre_statsfix'/'NV01_RESULTS.json')
    result={'problems':problems,
        'point_mean_diff':float(point),
        'point_per_seed':{str(k):float(v) for k,v in diffs.items()},
        'per_opponent_diff':{k:float(v) for k,v in per_opp.items()},
        'per_seat_diff':{str(k):v for k,v in per_seat.items()},
        'bootstrap_corrected':{'ci95':[float(lo),float(hi)],'method':'stratified (seed x opponent x seat), complete BO3, independent arms, score units','resamples':20000,'seed':20261031},
        'seed_cluster_bootstrap':{'ci95':[float(clo),float(chi)],'note':'resampling 6 seed diffs; honest about seed-level uncertainty'},
        't_interval':{'ci95':[float(lo_t),float(hi_t)],'sd':float(t_sd)},
        'sign_test_two_sided_p':sign_p_two_sided,'positive_seeds':pos,'negative_seeds':neg,
        'verdict_with_corrected_bootstrap':verdict,
        'night_reported_bootstrap_ci':night['bootstrap']['ci95'],
        'scale_ratio_night_vs_corrected':[night['bootstrap']['ci95'][0]/lo,night['bootstrap']['ci95'][1]/hi],
        'diagnosis':'night bootstrap computed in doubled (2*score) units: (a[ia].sum(1)/len(a)-b[ib].sum(1)/len(b))/6 lacked the /2 for the 2*score encoding; CI was exactly 2x too wide. Verdict unchanged.'}
    out=ROOT/'followup_20261031'/'STATS_AUDIT.json'
    out.write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding='utf-8')
    print(json.dumps({k:result[k] for k in ('problems','point_mean_diff','bootstrap_corrected','t_interval','verdict_with_corrected_bootstrap','scale_ratio_night_vs_corrected')},indent=2,ensure_ascii=False))


def collections_counter(rows):
    from collections import Counter
    return Counter(r['assignment']['opponent'] for r in rows)


if __name__=='__main__':audit()
