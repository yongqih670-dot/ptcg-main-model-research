"""NV02 unified statistics (v3, scipy-based): ONE implementation shared by the
power simulation and the formal results analysis.

t-distribution handling uses the validated scipy.stats library (installed and
reference-checked in the project venv); the earlier truncated quadrature
implementation is removed. Decision rule (NV02 protocol), scores
win=1 / draw=0.5 / loss=0:
  per-seed diffs (equal weight), stratified bootstrap CI (seed x opponent x
  seat strata, complete BO3, both arms resampled independently within stratum,
  SCORE units), t-interval on the seed diffs (df=n-1), positive-seed count,
  pass gate: both CI lower bounds > 0 AND positive seeds >= ceil(5n/6).

Bootstrap resampling of 50 draws from an empirical {0,.5,1} set is
distributionally identical to Multinomial(50, counts/50); the multinomial form
is used (vectorized, same distribution as index resampling).

Regression acceptance (NV02_STATS_REGRESSION.json):
  - NV01 outcomes reproduce the independently audited mean diff (-1/900) and
    CI [-11/600, +7/450] (upper within MC jitter);
  - synthetic all-win data is not doubled;
  - scipy t critical values for df=5,7,11 match published references;
  - noncentral-t power cross-check reproduces 0.6149 / 0.7264 / 4.390pp.
"""
import json,sys
from pathlib import Path
from fractions import Fraction
import numpy as np
from scipy import stats
NV02=Path(__file__).resolve().parent                       # experiments/nv02_lr_threearm_20261031
PROJECT=NV02.parents[1]                                    # D:/project
NV01=PROJECT/'experiments'/'nv01_m1_overnight_20261031'    # regression data source
OPPONENTS=('lucario','alakazam','archaludon')

def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))

def multinomial_resample(scores,resamples,rng):
    m=len(scores)
    w=int(round(scores.sum()*2))
    d=int(round(np.sum(scores==0.5)))
    w=(w-d)//2
    l=m-w-d
    p=np.array([w,d,l],dtype=np.float64)/m
    X=rng.multinomial(m,p,size=resamples)
    return (X[:,0]+0.5*X[:,1])/m


def compare_arm(rows_a,rows_b,resamples=20000,bootstrap_seed=20261101,rng=None):
    strata={}
    for r in rows_a:
        key=(r['replicate'],r['opponent'],r['learner_seat'])
        strata.setdefault(key,[[],[]])[0].append(r['score'])
    for r in rows_b:
        key=(r['replicate'],r['opponent'],r['learner_seat'])
        strata.setdefault(key,[[],[]])[1].append(r['score'])
    seeds=sorted({k[0] for k in strata})
    own_rng=rng or np.random.default_rng(bootstrap_seed)
    per_seed={};draws=np.zeros(resamples);point=Fraction(0)
    for si in seeds:
        per=np.zeros(resamples);pt=Fraction(0)
        for opponent in OPPONENTS:
            for seat in (0,1):
                a=np.asarray(strata[(si,opponent,seat)][0]);b=np.asarray(strata[(si,opponent,seat)][1])
                if not len(a) or not len(b):return {'complete':False,'reason':'missing_stratum','stratum':(si,opponent,seat)}
                sa=multinomial_resample(a,resamples,own_rng)
                sb=multinomial_resample(b,resamples,own_rng)
                per+=((sa-sb))/len(OPPONENTS)/2
                pt+=Fraction(int(round(a.sum()*2)),2*len(a))-Fraction(int(round(b.sum()*2)),2*len(b))
        per_seed[si]={'diff':float(pt/6)}
        draws+=per/len(seeds)
        point+=(pt/6)/len(seeds)
    lo,hi=np.quantile(draws,[.025,.975])
    dv=np.asarray([per_seed[s]['diff'] for s in seeds])
    df=len(dv)-1
    tc=float(stats.t.ppf(1-0.05/2,df)) if len(dv)>1 else float('nan')
    t_mean=float(dv.mean());t_sd=float(dv.std(ddof=1))
    t_half=tc*t_sd/(len(dv)**.5)
    positive=int((dv>0).sum())
    return {'complete':True,'mean_diff':float(point),'per_seed_diff':{str(s):per_seed[s]['diff'] for s in seeds},
        'bootstrap_ci':[float(lo),float(hi)],'t_ci':[t_mean-t_half,t_mean+t_half],
        't_sd':t_sd,'t_crit':tc,'df':df,'positive_seeds':positive,'n_seeds':len(seeds),'resamples':resamples}


def evaluate_gate(comparison,min_positive=None):
    if not comparison.get('complete'):return False,comparison.get('reason','incomplete')
    n=comparison['n_seeds']
    thr=min_positive if min_positive is not None else -(-5*n//6)
    ok=(comparison['bootstrap_ci'][0]>0 and comparison['t_ci'][0]>0 and comparison['positive_seeds']>=thr)
    return ok,('pass' if ok else 'fail')


# ---------------- regression acceptance ----------------

def t_critical_values_reference():
    """df=5,7,11 critical values against published references."""
    refs={5:2.5705818366147395,7:2.3646242515927853,11:2.200985160082949}
    out={}
    for df,ref in refs.items():
        v=float(stats.t.ppf(0.975,df))
        out[f'df{df}']={'computed':v,'reference':ref,'match':abs(v-ref)<1e-9}
    return out

def power_crosscheck():
    """Noncentral-t power via scipy.stats.nct; cross-checks the independently
    reviewed numbers (3.5pp->0.615, 4pp->0.726, 80% power at 4.39pp)."""
    mean,sd,n=read_exact_diffs()
    se=sd/(n**0.5)
    out={}
    tc=float(stats.t.ppf(0.975,5))
    for delta in (0.035,0.04):
        ncp=delta/se
        power=float(stats.nct.sf(tc,5,ncp)+stats.nct.cdf(-tc,5,ncp))
        out[f'delta_{delta}']={'ncp':ncp,'power':power}
    lo,hi=0.02,0.12
    for _ in range(60):
        mid=(lo+hi)/2
        p=float(stats.nct.sf(tc,5,mid/se)+stats.nct.cdf(-tc,5,mid/se))
        if p<0.80:lo=mid
        else:hi=mid
    out['delta_for_80power']=(lo+hi)/2
    out['review_refs']={'delta_0.035':'~0.615','delta_0.04':'~0.726','delta_for_80power':'~4.39'}
    return out

def read_exact_diffs():
    r=read(NV01/'reports'/'NV01_RESULTS.json')
    fr=r['mean_diff_fraction']
    per=r['per_seed']
    fracs=[Fraction(v['diff_fraction'][0],v['diff_fraction'][1]) for v in per.values()]
    mean=Fraction(fr[0],fr[1])
    n=len(fracs)
    var=sum((f-mean)**2 for f in fracs)/(n-1)
    return float(mean),float(var)**0.5,n

def collect_nv01():
    evals={}
    for run in sorted((NV01/'runs').iterdir()):
        cp=run/'config.json'
        if not cp.exists():continue
        try:c=read(cp)
        except Exception:continue
        if c.get('mode')!='evaluate' or c.get('engineering_only') or not (run/'outcomes.json').exists():continue
        for r in read(run/'outcomes.json'):
            key=(c['replicate'],c['arm'])
            evals.setdefault(key,[]).append({'score':r['score'],'replicate':c['replicate'],
                'opponent':r['assignment']['opponent'],'learner_seat':r['learner_seat']})
    return evals

def regression():
    evals=collect_nv01()
    m1=sum((evals[(i,'M1')] for i in range(1,7)),[])
    b0=sum((evals[(i,'B0')] for i in range(1,7)),[])
    comp=compare_arm(m1,b0)
    lattice=1/3600
    checks={'complete':comp['complete'],
        'mean_matches_audit':abs(comp['mean_diff']+1/900)<1e-9,
        'ci_matches_audit':abs(comp['bootstrap_ci'][0]+11/600)<=8*lattice and abs(comp['bootstrap_ci'][1]-7/450)<=8*lattice,
        'ci_jitter_note':'different RNG stream than the audited run; MC quantile jitter of a few lattice steps is expected',
        'ci':comp['bootstrap_ci'],'t_ci':comp['t_ci'],'positive':comp['positive_seeds'],
        'gate_pass':evaluate_gate(comp)[0]}
    synth=[]
    for si in range(1,7):
        for op in OPPONENTS:
            for seat in (0,1):
                synth.append({'score':1.0,'replicate':si,'opponent':op,'learner_seat':seat})
    comp2=compare_arm(synth,[dict(x,score=0.0) for x in synth],resamples=2000)
    checks['synthetic_not_doubled']=abs(comp2['mean_diff']-1.0)<1e-9 and abs(comp2['bootstrap_ci'][0]-1.0)<1e-9
    checks['t_critical_values']=t_critical_values_reference()
    checks['t_critical_all_match']=all(v['match'] for v in checks['t_critical_values'].values())
    pc=power_crosscheck()
    checks['power_crosscheck']=pc
    checks['power_crosscheck_ok']=(abs(pc['delta_0.035']['power']-0.615)<0.002 and abs(pc['delta_0.04']['power']-0.726)<0.002
        and abs(pc['delta_for_80power']*100-4.39)<0.01)  # 80% delta stored in score units; review quoted percentage points
    checks['ALL_OK']=(checks['complete'] and checks['mean_matches_audit'] and checks['ci_matches_audit']
        and checks['synthetic_not_doubled'] and checks['t_critical_all_match'] and checks['power_crosscheck_ok'])
    return checks


if __name__=='__main__':
    r=regression()
    (NV02/'NV02_STATS_REGRESSION.json').write_text(json.dumps(r,indent=1,ensure_ascii=False),encoding='utf-8')
    print(json.dumps(r,indent=1))
