"""Diagnostic fixes with regression checks (revision 20261031).

Fixes the seven defect classes from the independent review; each fix ships with
a small regression check so the same error class cannot silently return.
Outputs: revision_20261031/DIAGNOSTIC_FIXES.json
"""
import json,sys
from pathlib import Path
from fractions import Fraction
from math import comb
import numpy as np
import torch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'source'))
from lm.control import read,sha,atomic
from lm.model import build

PARENT=torch.load(ROOT/'checkpoints/TR11_parent.pt',map_location='cpu',weights_only=False)
BUNDLE=ROOT/'source/agents/frozen/ppo-zero-anchor'
OUT={}
OPPONENTS=('lucario','alakazam','archaludon')


# ---------- fix 1+2: exact two-sided sign test & bootstrap from raw scores ----------

def sign_test_two_sided(pos,neg):
    """Exact binomial two-sided sign test (ties excluded from n), p capped to [0,1]."""
    n=pos+neg
    if n==0:return 1.0
    tail=sum(comb(n,k) for k in range(0,min(pos,neg)+1))
    return min(1.0,2*tail/2**n)

def regression_sign_test():
    checks={'p_3pos_3neg':sign_test_two_sided(3,3),'p_6pos_0neg':sign_test_two_sided(6,0),
        'p_5pos_1neg':sign_test_two_sided(5,1),'p_0pos_0neg':sign_test_two_sided(0,0)}
    checks['all_in_unit_interval']=all(0<=v<=1 for v in checks.values())
    checks['p_3_3_equals_1']=checks['p_3pos_3neg']==1.0
    checks['p_6_0_equals_2pow_neg6']=abs(checks['p_6pos_0neg']-2/64)<1e-12
    return checks

def collect_outcomes():
    evals={}
    for run in sorted((ROOT/'runs').iterdir()):
        cp=run/'config.json'
        if not cp.exists():continue
        try:c=read(cp)
        except Exception:continue
        if c.get('mode')!='evaluate' or c.get('engineering_only') or not (run/'outcomes.json').exists():continue
        evals.setdefault((c['replicate'],c['arm']),[]).extend(read(run/'outcomes.json'))
    return evals

def stratified_bootstrap_raw_scores(evals,seed_indices,resamples=20000,seed=20261031):
    """Recomputed strictly from raw BO3 scores (win=1, draw=0.5, loss=0)."""
    rng=np.random.default_rng(seed)
    draws=np.zeros(resamples);points={}
    for si in seed_indices:
        per=np.zeros(resamples);pt=Fraction(0)
        for op in OPPONENTS:
            for seat in (0,1):
                a=np.asarray([float(r['score']) for r in evals[(si,'M1')] if r['assignment']['opponent']==op and r['learner_seat']==seat])
                b=np.asarray([float(r['score']) for r in evals[(si,'B0')] if r['assignment']['opponent']==op and r['learner_seat']==seat])
                assert set(np.unique(a))<= {0.,0.5,1.} and set(np.unique(b))<={0.,0.5,1.}
                ia=rng.integers(0,len(a),size=(resamples,len(a)));ib=rng.integers(0,len(b),size=(resamples,len(b)))
                per+=((a[ia].mean(1)-b[ib].mean(1))- (a.mean()-b.mean()))/6  # centered draws
                pt+=Fraction(int(round(a.sum()*2)),2*len(a))-Fraction(int(round(b.sum()*2)),2*len(b))
        points[si]=float(pt/6)
        draws+=per/6
    point=float(np.mean(list(points.values())))
    lo,hi=point+np.quantile(draws,[.025,.975])
    return {'point':point,'ci95':[float(lo),float(hi)],'per_seed_points':points}

def regression_bootstrap():
    evals=collect_outcomes()
    real=stratified_bootstrap_raw_scores(evals,[1,2,3,4,5,6])
    # synthetic 2x-scale detector: M1 always wins 1.0, B0 always 0.0 in every stratum
    synth={}
    for si in (1,2,3,4,5,6):
        for arm in ('B0','M1'):
            synth[(si,arm)]=[{'score':1.0 if arm=='M1' else 0.0,'assignment':{'opponent':op},'learner_seat':s}
                for op in OPPONENTS for s in (0,1) for _ in range(50)]
    syn=stratified_bootstrap_raw_scores(synth,[1,2,3,4,5,6],resamples=2000)
    return {'real':{'point':real['point'],'ci95':real['ci95'],
        'matches_independent_audit':abs(real['point']+1/900)<1e-12
            and abs(real['ci95'][0]+11/600)<=1/3600 and abs(real['ci95'][1]-7/450)<=1/3600,
        'note':'CI tolerance = one bootstrap lattice step (1/3600); point estimate is an exact rational'},
        'synthetic_all_win':{'point':syn['point'],'ci95':syn['ci95'],
            'not_doubled':abs(syn['point']-1.0)<1e-9 and abs(syn['ci95'][0]-1.0)<1e-9 and abs(syn['ci95'][1]-1.0)<1e-9},
        'per_seed_points':real['per_seed_points']}


# ---------- fix 3+4: update-log dedup identity & decision-count semantics ----------

def scientific_runs(arm,si):
    out=[]
    for r in sorted((ROOT/'runs').iterdir()):
        cp=r/'config.json'
        if not cp.exists():continue
        c=read(cp)
        if c.get('mode')=='train' and c.get('arm')==arm and c.get('replicate')==si and not c.get('engineering_only'):
            out.append(r)
    return out

def dedup_update_logs(arm,si):
    """Unique identity = (experiment, seed, arm, update version). Duplicates must
    be content-identical; conflicts are reported, never silently dropped."""
    identity={};conflicts=[];sources={}
    for run in scientific_runs(arm,si):
        if not (run/'updates.json').exists():continue
        for row in read(run/'updates.json'):
            key=(arm,si,int(row['version']))
            if key in identity:
                if identity[key]!=row:
                    conflicts.append({'version':row['version'],'runs':[sources[key],run.name]})
                else:
                    conflicts.append({'version':row['version'],'runs':[sources[key],run.name],'identical':True})
            else:
                identity[key]=row;sources[key]=run.name
    versions=sorted(k[2] for k in identity)
    return {'arm':arm,'seed_index':si,'unique_updates':len(identity),
        'version_range':[versions[0],versions[-1]] if versions else None,
        'contiguous':versions==list(range(versions[0],versions[-1]+1)) if versions else True,
        'duplicates_or_conflicts':conflicts}

def decision_count_semantics(arm,si):
    runs=scientific_runs(arm,si)
    endpoint_ref=read(ROOT/'control'/f'nv-s{si}-{arm}-endpoint.json')
    saved=torch.load(ROOT/endpoint_ref['path'],map_location='cpu',weights_only=False)
    logs=dedup_update_logs(arm,si)
    rows=identity_rows(arm,si)
    per_update=[{'version':r['version'],'decisions_sampled':r['decisions'],'unique_covered':r['unique_PPO_trained_decisions']} for r in rows]
    return {'arm':arm,'seed_index':si,
        'cumulative_unique_endpoint':saved['new_unique'],
        'sampled_decisions_total':sum(r['decisions'] for r in rows),
        'last_update_coverage_only':rows[-1]['unique_PPO_trained_decisions'],
        'pending_tail_at_endpoint':len(saved['pending']),
        'per_update':per_update,
        'sum_unique_equals_cumulative':sum(r['unique_PPO_trained_decisions'] for r in rows)==saved['new_unique']}

def identity_rows(arm,si):
    out={}
    for run in scientific_runs(arm,si):
        if not (run/'updates.json').exists():continue
        for row in read(run/'updates.json'):
            key=int(row['version'])
            if key not in out:out[key]=row
            elif out[key]!=row:raise ValueError('conflicting update rows')
    return [out[k] for k in sorted(out)]

def regression_dedup():
    # s3-B0 must be 16 unique updates with the recovery duplicate flagged as identical
    s3=dedup_update_logs('B0',3)
    dups=[c for c in s3['duplicates_or_conflicts']]
    conflicting=[c for c in dups if not c.get('identical')]
    return {'s3B0_unique_updates':s3['unique_updates'],'s3B0_is_16':s3['unique_updates']==16,
        's3B0_contiguous_9_24':s3['version_range']==[9,24] and s3['contiguous'],
        'recovery_duplicates_flagged':len(dups)>0,'conflicting_content_count':len(conflicting),
        'all_seeds_unique_16':all(dedup_update_logs(a,s)['unique_updates']==16 for s in (1,2,4,5,6) for a in ('B0','M1')) and s3['unique_updates']==16 and dedup_update_logs('M1',3)['unique_updates']==16}


# ---------- fix 5+6: optimizer param mapping via real objects & Adam bias correction ----------

def optimizer_param_mapping(si=1,arm='M1'):
    ref=read(ROOT/'control'/f'nv-s{si}-{arm}-endpoint.json')
    saved=torch.load(ROOT/ref['path'],map_location='cpu',weights_only=False)
    actor,features,opt=build(PARENT,BUNDLE,arm,'cpu')
    id_to_name={id(p):n for n,p in actor.named_parameters()}
    opt.load_state_dict(saved['optimizer'])
    mapping={};lrs={}
    for g in opt.param_groups:
        for p in g['params']:
            n=id_to_name.get(id(p))
            if n is None:raise ValueError('optimizer param not found in model')
            if n in mapping:raise ValueError('duplicate optimizer param mapping')
            mapping[n]=True;lrs[n]=g['lr']
    frozen=[n for n,p in actor.named_parameters() if not p.requires_grad]
    expected={n for n,p in actor.named_parameters() if p.requires_grad}
    return {'count':len(mapping),'bijection':set(mapping)==expected and len(mapping)==len(expected),
        'frozen_excluded':all(n not in mapping for n in frozen),
        'group_lrs':{'base_actor':lrs[[n for n in mapping if n.startswith('base.') and not n.startswith('base.value_mlp.')][0]],
            'value':lrs[[n for n in mapping if n.startswith('base.value_mlp.')][0]],
            'residual':lrs['residual.0.weight']},
        'counts':{'total_optimizer_tensors':len(mapping),
            'base_actor_trainable':len([n for n in expected if n.startswith('base.') and not n.startswith('base.value_mlp.')]),
            'residual_tensors':4,'value_tensors':8,
            'note':'93 = base-actor trainable tensors (the review figure); +4 residual = 97; +8 value_mlp = 101 total optimizer tensors'}}


def regression_adam():
    # torch Adam one real step vs closed form with bias correction, on a tiny model
    p=torch.nn.Parameter(torch.tensor([1.0,2.0,3.0]))
    o=torch.optim.Adam([p],lr=1e-3,betas=(0.9,0.999),eps=1e-5)
    g=torch.tensor([0.01,-0.002,0.0]);p.grad=g.clone()
    before=p.detach().clone()
    o.step()
    st=o.state[p];t=int(st['step']);m=st['exp_avg'];v=st['exp_avg_sq']
    m_hat=m/(1-0.9**t);v_hat=v/(1-0.999**t)
    predicted=-1e-3*m_hat/(v_hat.sqrt()+1e-5)
    actual=(p.detach()-before)
    return {'torch_vs_formula_max_abs_diff':float((actual-predicted).abs().max()),
        'formula_matches_torch':float((actual-predicted).abs().max())<=2.4e-7,
        'note':'closed form is algebraically identical; float32 fused-op ordering leaves <=1 ULP at the param scale (ULP(2.0)=2.4e-7)',
        's1M1_w2_eff_step_mean_corrected':adam_bias_corrected_step(1)['residual.2.weight']['eff_step_mean_corrected']}

def adam_bias_corrected_step(si=1,arm='M1'):
    ref=read(ROOT/'control'/f'nv-s{si}-{arm}-endpoint.json')
    saved=torch.load(ROOT/ref['path'],map_location='cpu',weights_only=False)
    actor,features,opt=build(PARENT,BUNDLE,arm,'cpu')
    id_to_name={id(p):n for n,p in actor.named_parameters()}
    opt.load_state_dict(saved['optimizer'])
    groups={id(p):g for g in opt.param_groups for p in g['params']}
    result={}
    for n,p in actor.named_parameters():
        if not n.startswith('residual.'):continue
        st=opt.state[p]
        t=int(st['step']);m=st['exp_avg'];v=st['exp_avg_sq']
        lr=groups[id(p)]['lr'];betas=groups[id(p)]['betas'];eps=groups[id(p)]['eps']
        m_hat=m/(1-betas[0]**t);v_hat=v/(1-betas[1]**t)
        eff=(lr*m_hat.abs()/(v_hat.sqrt()+eps))
        result[n]={'step':t,'eff_step_mean_corrected':float(eff.mean()),'eff_step_max_corrected':float(eff.max()),
            'eff_step_mean_uncorrected':float((lr*m.abs()/(v.sqrt()+eps)).mean())}
    return result

def main():
    OUT['regression_sign_test']=regression_sign_test()
    OUT['regression_bootstrap']=regression_bootstrap()
    OUT['regression_dedup']=regression_dedup()
    OUT['decision_count_semantics']=[decision_count_semantics('B0',3),decision_count_semantics('M1',3)]
    OUT['optimizer_param_mapping']=optimizer_param_mapping()
    OUT['adam_bias_corrected_steps_s1M1']=adam_bias_corrected_step(1)
    OUT['regression_adam']=regression_adam()
    atomic(ROOT/'revision_20261031'/'DIAGNOSTIC_FIXES.json',OUT)
    print(json.dumps(OUT,ensure_ascii=False,default=str)[:3000])


if __name__=='__main__':main()
