"""NV02 power simulation v3 — calls the SAME unified statistics function
(nv02_stats.compare_arm / evaluate_gate) as the formal analysis will, with the
protocol's 20,000 bootstrap resamples. Pre-fixed scenarios, MC seeds, N_SIM.
Reports H1 pass, H2 pass given H1, joint pass, false-positive rates at zero
effect, and Monte Carlo standard errors.
"""
import json,sys,time
from pathlib import Path
import numpy as np
NV02=Path(__file__).resolve().parent
sys.path.insert(0,str(NV02))
from nv02_stats import compare_arm,evaluate_gate,OPPONENTS

N_SIM=1500
MC_SEED_BASE=20261101
Q_DRAW=0.0104  # observed NV01 draw fraction (filled exactly at runtime)
SIGMA_MAIN=0.020

def observed_draw_fraction():
    tot=0;draws=0
    import nv01_paths
    for run in sorted(nv01_paths.NV01_RUNS.iterdir()):
        cp=run/'config.json'
        if not cp.exists():continue
        try:c=json.loads(cp.read_text(encoding='utf-8-sig'))
        except Exception:continue
        if c.get('mode')!='evaluate' or c.get('engineering_only') or not (run/'outcomes.json').exists():continue
        for row in json.loads((run/'outcomes.json').read_text(encoding='utf-8-sig')):
            tot+=1;draws+=1 if row['score']==0.5 else 0
    return draws/max(1,tot)


def sim_experiment(rng,n_seeds,delta_lr,delta_m1o,sigma_seed,rho,q):
    common=rng.normal(0,sigma_seed*rho**0.5,n_seeds)
    rows={'B0':[],'M1o':[],'LR':[]}
    for arm,delta in (('B0',0.0),('M1o',delta_m1o),('LR',delta_lr)):
        theta=np.clip(0.92+delta+common+rng.normal(0,sigma_seed*(1-rho)**0.5,n_seeds),0,1-q)
        for si in range(1,n_seeds+1):
            p=float(theta[si-1]-0.5*q)
            u=rng.random(300)
            scores=np.where(u<p,1.0,np.where(u<p+q,0.5,0.0))
            for j,sc in enumerate(scores):
                rows[arm].append({'score':float(sc),'replicate':si+ (0 if arm!='M1o' else 0),
                    'opponent':OPPONENTS[(j*10+si*3)%3],'learner_seat':j%2})
    return rows


def build_rows(arm_rows,n_seeds,arm_name):
    return [{'score':r['score'],'replicate':r['replicate'],'opponent':r['opponent'],'learner_seat':r['learner_seat']} for r in arm_rows]


def gate_from_rows(rows_a,rows_b):
    c=compare_arm(rows_a,rows_b)
    ok,_=evaluate_gate(c)
    return ok,c


def main():
    import nv01_paths
    global Q_DRAW
    Q_DRAW=observed_draw_fraction()
    scenarios=[]
    for dlr,dmo in ((0.0,0.0),(0.02,0.0),(0.035,0.0),(0.05,0.0),(0.07,0.0),(0.05,0.05)):
        scenarios.append((6,dlr,dmo,SIGMA_MAIN,0.0))
    scenarios+= [(6,0.05,0.0,0.012,0.0),(6,0.05,0.0,0.028,0.0),(6,0.05,0.0,SIGMA_MAIN,0.3),
        (6,0.0,0.0,SIGMA_MAIN,0.3),
        (12,0.0,0.0,SIGMA_MAIN,0.0),(12,0.05,0.0,SIGMA_MAIN,0.0),(12,0.05,0.05,SIGMA_MAIN,0.0),
        (8,0.05,0.0,SIGMA_MAIN,0.0)]
    rows=[]
    began=time.time()
    for i,(n,dlr,dmo,sig,rho) in enumerate(scenarios):
        rng=np.random.default_rng(MC_SEED_BASE+i)
        h1=h2=both=0
        for sim in range(N_SIM):
            arms=sim_experiment(rng,n,dlr,dmo,sig,rho,Q_DRAW)
            lr=[dict(r,replicate=r['replicate']) for r in arms['LR']]
            b0=arms['B0'];mo=arms['M1o']
            ok1,_=gate_from_rows(lr,b0)
            ok2,c2=gate_from_rows(lr,mo) if ok1 else (False,None)
            h1+=ok1;h2+=ok2;both+=(ok1 and ok2)
        p1=h1/N_SIM;p2=(h2/h1) if h1 else None; pj=both/N_SIM
        rows.append({'n_seeds':n,'delta_lr':dlr,'delta_m1o':dmo,'sigma_seed':sig,'rho':rho,
            'H1_pass':p1,'H2_given_H1':p2,'joint_pass':pj,
            'mc_se_H1':(p1*(1-p1)/N_SIM)**.5,'h1_count':h1,'n_sim':N_SIM})
        print(json.dumps(rows[-1],ensure_ascii=False),flush=True)
    out={'constants':{'N_SIM':N_SIM,'MC_SEED_BASE':MC_SEED_BASE,'bootstrap_resamples':20000,
        'draw_fraction_observed':Q_DRAW,'function':'nv02_stats.compare_arm (same as formal analysis)'},
        'rows':rows,'wall_seconds':round(time.time()-began,1)}
    (NV02/'POWER_V3.json').write_text(json.dumps(out,indent=1,ensure_ascii=False),encoding='utf-8')
    print('done',round(time.time()-began,1),'s')

if __name__=='__main__':main()
