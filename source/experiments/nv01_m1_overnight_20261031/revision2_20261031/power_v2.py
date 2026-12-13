"""Power analysis v2 (revision2 20261031): analytic noncentral-t baseline plus
full decision-rule simulation of the three-arm draft.

Pre-fixed before running: scenarios, MC seeds and caps are the constants below.
Historical seed variance comes from reading the EXACT fractions in
reports/NV01_RESULTS.json (no hardcoded truncated decimals). The observed
per-seed-diff sd already contains 300-BO3 sampling noise; the simulation
therefore generates seed-level TRUE means plus fresh BO3 outcomes (win/draw/
loss structure preserved) instead of adding a second Gaussian eval term.

Outputs H1 pass probability, H2 marginal (given H1) and joint pass probability,
false-positive rate at zero effect, and Monte Carlo standard errors.
"""
import json,sys
from pathlib import Path
from fractions import Fraction
import numpy as np
import torch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'source'))
from lm.control import read,atomic

# ---------------- pre-fixed simulation constants ----------------
MC_SEED_BASE=20261101
N_SIM=4000
BOOTSTRAP_RESAMPLES=2000
SEEDS_GRID=(6,8,12)
EFFECTS=((0.0,0.0),(0.02,0.0),(0.035,0.0),(0.05,0.0),(0.07,0.0),(0.05,0.05))
SIGMA_SEED_GRID=(0.012,0.020,0.028)
RHO_GRID=(0.0,0.3)
T_CRIT_DF5=2.570582
# -----------------------------------------------------------------

def read_exact_diffs():
    r=read(ROOT/'reports'/'NV01_RESULTS.json')
    fr=r['mean_diff_fraction']
    per=r['per_seed']
    # exact fractions per seed if present, else reconstruct from float diffs
    fracs=[Fraction(v['diff_fraction'][0],v['diff_fraction'][1]) for v in per.values()]
    mean=Fraction(fr[0],fr[1])
    n=len(fracs)
    var=sum((f-mean)**2 for f in fracs)/ (n-1)
    return float(mean),float(var)**0.5,n

def nct_cdf(x,df,ncp,tol=1e-10):
    """Noncentral-t CDF via Lenth (1976) series; Vectorized over ncp not needed."""
    import math
    # (ncp==0 also handled by the quadrature below: Phi(sqrt(V/df)*x))
    a=x/math.sqrt(df+x*x)
    b=df/(df+x*x)
    sphi=0.5*math.erfc(-ncp*a/math.sqrt(2))
    cdf=0.0
    even=False
    term=0.0;sum_ser=0.0
    k=0
    # Lenth's summation: P(T<=x)=Phi(-ncp*a) + sum_{j>=1} c_j
    # implement the standard series of the noncentral t CDF
    from math import lgamma,exp,sqrt,pi
    def pois(j,lam):return exp(-lam+j*math.log(lam)-lgamma(j+1))
    lam=ncp*ncp*b/2
    # P(T<=x) = sum_{j=0}^\infty P(X=j) * P(T'_{df+j} <= x*sqrt((df+j)/b... )) — use the
    # equivalent Poisson mixture: T = Z/sqrt(V/df), Z~N(ncp*sqrt(b/1)?, ) —
    # standard mixture: with J~Poisson(lam), T_c ~ t_{df+2J} with shifted scale.
    # Use direct numerical integration instead (robust): integrate the nct density.
    # f(t)= df^(df/2) * exp(-ncp^2/2) / (sqrt(pi)*Gamma(df/2)*2^((df-1)/2)) * integral...
    # Simpler and exact enough: Gauss-Legendre on the density below.
    # nct pdf via the standard formula (e.g. Wikipedia) numeric integral over (-inf, x].
    # density: f(t) = (df** (df/2) * exp(-ncp**2/2))/(sqrt(pi)*gamma(df/2)*2**((df-1)/2)) *
    #                  int_0^inf y**((df-1)/2) * exp(-y*df/2 + max(0, ...)) ...
    # Implement via the mixture representation which is exact:
    #   T = (Z + ncp)/sqrt(V/df), Z~N(0,1), V~chi2_df  →  CDF = E_V[ Phi(sqrt(V/df)*x - ncp) ]
    # Monte-Carlo over V with fixed seed would break analyticity; instead use
    # Gauss-Legendre quadrature over the chi2 density of V.
    from numpy.polynomial.legendre import leggauss
    nodes,weights=leggauss(200)
    # chi2_df quantile range: cover [1e-9, 1-1e-9] quantiles via Wilson-Hilferty span
    lo=max(1e-12,df*(1-1/ (9*df) - 3*math.sqrt(2/(9*df)))**3)
    hi=df*(1-1/(9*df)+8*math.sqrt(2/(9*df)))**3
    ys=lo+(hi-lo)*(nodes+1)/2
    w=weights*(hi-lo)/2
    lg=math.lgamma(df/2)
    def chi2_pdf(y):
        if y<=0:return 0.0
        return (y**(df/2-1)*math.exp(-y/2-df/2*math.log(2)-lg))
    total=0.0
    for y,wi in zip(ys,w):
        p=chi2_pdf(y)*wi
        if p==0:continue
        s=math.sqrt(y/df)
        total+=p*0.5*math.erfc(-(s*x-ncp)/math.sqrt(2))
    return total

def analytic_baseline():
    mean,sd,n=read_exact_diffs()
    se=sd/(n**0.5)
    out={}
    for delta in (0.035,0.04,0.05):
        ncp=delta/se
        cdf=nct_cdf(T_CRIT_DF5,5,ncp)
        power=1-cdf+nct_cdf(-T_CRIT_DF5,5,ncp)
        out[f'delta_{delta}']={'ncp':ncp,'power_two_sided_t':power}
    # delta for 80% power (bisection)
    lo,hi=0.02,0.12
    for _ in range(60):
        mid=(lo+hi)/2
        p=1-nct_cdf(T_CRIT_DF5,5,mid/se)+nct_cdf(-T_CRIT_DF5,5,mid/se)
        if p<0.80:lo=mid
        else:hi=mid
    out['delta_for_80power']=(lo+hi)/2
    out['basis']={'mean_diff':mean,'sd':sd,'n':n,'se':se,'note':'sd from exact fractions in NV01_RESULTS.json; df=5; t_crit two-sided 0.975'}
    return out
import math
def math_sqrt(x):return math.sqrt(x)


_TQ_CACHE={}
def t_quantile(df,p):
    key=(df,round(p,10))
    if key in _TQ_CACHE:return _TQ_CACHE[key]
    lo,hi=-1.0,1.0
    while nct_cdf(lo,df,0.0)>p:lo*=2
    while nct_cdf(hi,df,0.0)<p:hi*=2
    for _ in range(60):
        mid=(lo+hi)/2
        if nct_cdf(mid,df,0.0)<p:lo=mid
        else:hi=mid
    _TQ_CACHE[key]=(lo+hi)/2
    return _TQ_CACHE[key]

def observed_draw_fraction():
    tot=0;draws=0
    for run in sorted((ROOT/'runs').iterdir()):
        cp=run/'config.json'
        if not cp.exists():continue
        try:c=read(cp)
        except Exception:continue
        if c.get('mode')!='evaluate' or c.get('engineering_only') or not (run/'outcomes.json').exists():continue
        for row in read(run/'outcomes.json'):
            tot+=1;draws+= 1 if row['score']==0.5 else 0
    return draws/max(1,tot)


def simulate_rule(n_seeds,delta_lr,delta_m1o,sigma_seed,rho,mc_seed,n_sim=N_SIM):
    """Three arms; per-seed true means with shared seed shift (rho) + arm noise;
    fresh BO3 categorical outcomes (win/draw/loss) per model; frozen decision rule."""
    rng=np.random.default_rng(mc_seed)
    q=observed_draw_fraction()
    def arms_for(seed_shift):
        common=rng.normal(0,sigma_seed,size=n_seeds)*rho
        out={}
        for arm,mu,delta in (('B0',0.90,0.0),('M1o',0.90,delta_m1o),('LR',0.90,delta_lr)):
            theta=mu+delta+common+rng.normal(0,sigma_seed*(1-rho if rho>0 else 1.0) if rho>0 else sigma_seed,size=n_seeds)
            # NOTE: with rho>0 the arm-specific sd is scaled to keep TOTAL seed sd=sigma_seed
            out[arm]=theta
        return out
    def bo3_sample(theta):
        # score in {0,.5,1}; draw probability q fixed at the observed rate;
        # win prob p = theta-0.5q so that E[score]=theta exactly.
        # Called per simulated experiment: sample only (n_seeds, 300).
        p=np.clip(theta-0.5*q,0,1-q)
        u=rng.random((n_seeds,300))
        s=np.where(u<p[:,None],1.0,np.where(u<p[:,None]+q,0.5,0.0))
        return s
    h1c=h2c=bothc=0
    for sim in range(n_sim):
        # variance-preserving blend: Var(common)=rho*sigma^2, Var(arm)=(1-rho)*sigma^2
        common=rng.normal(0,sigma_seed*rho**0.5,n_seeds)
        arms={}
        for arm,delta in (('B0',0.0),('M1o',delta_m1o),('LR',delta_lr)):
            arms[arm]=0.92+delta+common+rng.normal(0,sigma_seed*(1-rho)**0.5,size=n_seeds)
        samp={arm:bo3_sample(arms[arm]) for arm in arms}
        def mean_scores(arm):return samp[arm].mean(-1)
        d_lr_b0=mean_scores('LR')-mean_scores('B0')
        d_lr_o=mean_scores('LR')-mean_scores('M1o')
        def gate(diff):
            df=len(diff)-1
            tc=t_quantile(df,0.975)
            m=float(diff.mean());t_lo=m-tc*diff.std(ddof=1)/np.sqrt(len(diff))
            boot=rng.integers(0,len(diff),size=(BOOTSTRAP_RESAMPLES,len(diff)))
            bm=diff[boot].mean(1)
            blo=float(np.quantile(bm,.025))
            pos=int((diff>0).sum())
            return (t_lo>0) and (blo>0) and pos>=int(np.ceil(5*len(diff)/6))
        g1=gate(d_lr_b0)
        g2=gate(d_lr_o) if g1 else False
        h1c+=g1;h2c+=g2;bothc+=(g1 and g2)
    se=float(np.sqrt(h1c*(1-h1c/n_sim)/n_sim))
    return {'H1_pass':h1c/n_sim,'H2_given_H1':(h2c/h1c) if h1c else None,'joint_pass':bothc/n_sim,
        'mc_se_H1':float((h1c/n_sim*(1-h1c/n_sim)/n_sim)**.5),
        'h1_count':int(h1c),'n_sim':int(n_sim)}


def main():
    analytic=analytic_baseline()
    scenarios=[]
    for n in SEEDS_GRID:
        for (dlr,dmo) in EFFECTS:
            for sig in SIGMA_SEED_GRID:
                for rho in RHO_GRID:
                    scenarios.append((n,dlr,dmo,sig,rho))
    # cap total work: full grid is 3*6*3*2=108 scenarios x 4000 sims — trim to the
    # pre-registered core set: all effects at sigma=0.020, rho in {0,0.3}, n in grid,
    # plus sigma/rho sensitivity at delta=(0.05,0) and null.
    core=[]
    for n in SEEDS_GRID:
        for (dlr,dmo) in EFFECTS:
            core.append((n,dlr,dmo,0.020,0.0))
        core.append((n,0.05,0.0,0.012,0.0));core.append((n,0.05,0.0,0.028,0.0))
        core.append((n,0.05,0.0,0.020,0.3));core.append((n,0.0,0.0,0.020,0.3))
    rows=[]
    for i,(n,dlr,dmo,sig,rho) in enumerate(core):
        r=simulate_rule(n,dlr,dmo,sig,rho,MC_SEED_BASE+i)
        r.update({'n_seeds':n,'delta_lr':dlr,'delta_m1o':dmo,'sigma_seed':sig,'rho':rho})
        rows.append(r)
    result={'analytic_baseline':analytic,
        'review_crosscheck':{'expected_3.5pp':'~0.615','expected_4pp':'~0.726','expected_80power_delta':'~4.39pp',
            'computed_3.5pp':analytic.get('delta_0.035',{}).get('power_two_sided_t'),
            'computed_4pp':analytic.get('delta_0.04',{}).get('power_two_sided_t'),
            'computed_80power_delta':analytic.get('delta_for_80power')},
        'simulation':{'constants':{'N_SIM':N_SIM,'BOOTSTRAP_RESAMPLES':BOOTSTRAP_RESAMPLES,'MC_SEED_BASE':MC_SEED_BASE,
            'draw_fraction_source':'observed NV01 evaluate outcomes','score_structure':'win1/draw0.5/loss0 preserved',
            'variance_note':'old seed-diff variance NOT added again; seed-level true means plus fresh BO3 outcomes'}},
        'rows':rows,
        'false_positive':{'note':'null scenario rows (delta_lr=0,delta_m1o=0) give H1/H2 false-positive rates'}}
    atomic(ROOT/'revision2_20261031'/'POWER_V2.json',result)
    print(json.dumps({'analytic':{k:analytic[k] for k in ('delta_0.035','delta_0.04','delta_for_80power')},'scenarios':len(rows)},indent=1))


if __name__=='__main__':main()
