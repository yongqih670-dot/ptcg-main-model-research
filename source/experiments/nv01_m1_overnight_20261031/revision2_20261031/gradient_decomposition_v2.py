"""Gradient-comparison fix (revision2 20261031): unified reduction + identity checks.

Retracts the earlier "608 vs 0.086" comparison (different batch reductions,
parameter sets and loss weights). Everything here is computed on the SAME batch,
SAME parameter point and the ORIGINAL PPO loss with a UNIFORM per-sample
reduction, and is accepted through two identity checks whose tolerances are
fixed before running:

  I1  mean_i grad(t_i) == grad(L),  t_i = (l_i + 0.5*v_i - 0.01*H_i)/n
  I2  grad(mean l) + 0.5*grad(mean v) - 0.01*grad(mean H) == grad(L)

Named quantities are never mixed: per_sample_grad_rms_mean,
batch_loss_grad_rms, post_clip_grad_rms (replay instrumentation),
actual_update_rms (replay). Ratios are only taken between same-named
quantities on identical parameter sets; gradient/parameter-RMS ratios near
zero parameters are flagged unstable (undefined at zero init) and are never
used as evidence of learning-signal strength.
"""
import json,sys
from pathlib import Path
import numpy as np
import torch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'source'))
from lm.control import read,atomic
from lm.model import build
from ptcg_lab.rl_core import gae,restore_rng
from ptcg_lab.rl_core import merged_scores

PARENT=torch.load(ROOT/'checkpoints/TR11_parent.pt',map_location='cpu',weights_only=False)
BUNDLE=ROOT/'source/agents/frozen/ppo-zero-anchor'
TOL_ABS=1e-5   # pre-registered before execution
TOL_REL=1e-4
def tol_check(a,b):
    ref=max(float(a.abs().max()),float(b.abs().max()))
    return float((a-b).abs().max())<=TOL_ABS+TOL_REL*max(ref,1e-30)


def load_pre_state(si,arm='M1'):
    run=sorted([r for r in (ROOT/'runs').iterdir() if (r/'config.json').exists()
        and read(r/'config.json').get('arm')==arm and read(r/'config.json').get('replicate')==si
        and read(r/'config.json').get('mode')=='train' and not read(r/'config.json').get('engineering_only')])[-1]
    pre_ref=read(run/'checkpoints.json')['points'][0]
    pre=torch.load(ROOT/pre_ref['path'],map_location='cpu',weights_only=False)
    return run,pre_ref,pre


def step_gate_flags(decisions,actor):
    """Gate attribution via the full candidate mapping (handles multi-row steps).
    Returns per-decision (taken_is_gated, has_gated_candidate)."""
    base_w=actor.base_width;flags=[];anyg=[]
    for d in decisions:
        taken=False;has=False
        for s in d['steps']:
            cnt=len(s['rows'])
            t=int(s['target'])
            for j in range(s['n']):
                i_j=0 if cnt==1 else next(i for i in range(cnt) if 0<=int(s['mapping'][i][j])<s['n'])
                if cnt==1:
                    ex=s['rows'][0][base_w:].reshape(64,64);g=float(ex[j,0])
                else:
                    ex=np.concatenate([r[base_w:].reshape(64,64) for r in s['rows']]);g=float(ex[i_j,j,0])
                if g>0:
                    has=True
                    if j==t:taken=True
        flags.append(taken);anyg.append(has)
    return flags,anyg


def analyze_seed(si,arm='M1'):
    torch.set_num_threads(12)
    run,pre_ref,pre=load_pre_state(si,arm)
    actor,features,opt=build(PARENT,BUNDLE,arm,'cpu')
    actor.load_state_dict(pre['model']);opt.load_state_dict(pre['optimizer'])
    restore_rng(pre['rng'])
    pending=pre['pending']
    adv,ret=gae(pending,1.,1.);adv=(adv-adv.mean())/(adv.std()+1e-8)
    indices=np.random.permutation(len(pending))
    chosen=indices[:256]
    batch=[pending[i] for i in chosen]
    a=torch.as_tensor(adv[chosen]);r=torch.as_tensor(ret[chosen])
    rows=np.concatenate([s['rows'] for d in batch for s in d['steps']])
    scores,values=actor.forward_eval(torch.from_numpy(rows))
    offset=0;L=[];V=[];H=[]
    for d in batch:
        terms=[];ent=[];v0=values[offset,0]
        for s in d['steps']:
            cnt=len(s['rows'])
            logits=merged_scores(scores[offset:offset+cnt],s['mapping'],s['n'],actor.stop)
            dist=torch.distributions.Categorical(logits=logits.double())
            terms.append(dist.log_prob(torch.as_tensor(s['target'])))
            ent.append(dist.entropy());offset+=cnt
        L.append(torch.stack(terms).sum());V.append(v0);H.append(torch.stack(ent).sum())
    L=torch.stack(L);V=torch.stack(V);H=torch.stack(H)
    old_d=torch.tensor([d['old_logp'] for d in batch],dtype=torch.float64)
    ratio=(L-old_d).exp()
    l_i=-torch.minimum(ratio*a,ratio.clamp(.8,1.2)*a)
    v_i=(V-r).square()
    h_i=H
    n=len(batch)
    policy_loss=l_i.mean();value_loss=v_i.mean();entropy_mean=h_i.mean()
    total_loss=policy_loss+0.5*value_loss-0.01*entropy_mean
    t_i=(l_i+0.5*v_i-0.01*h_i)/n
    shared=[p for n_,p in actor.named_parameters() if p.requires_grad and not n_.startswith('base.critic')]
    names=[n_ for n_,p in actor.named_parameters() if p.requires_grad and not n_.startswith('base.critic')]
    shapes={n_:tuple(p.shape) for n_,p in actor.named_parameters() if p.requires_grad and not n_.startswith('base.critic')}
    def flat(gs):
        return torch.cat([x.detach().flatten().double() for x in gs])
    def per_tensor(vec):
        out={};o=0
        for n_ in names:
            k=int(np.prod(shapes[n_])) if shapes[n_] else 1
            out[n_]=float(vec[o:o+k].square().mean().sqrt());o+=k
        return out
    # I1: mean of per-sample TOTAL grads vs grad(L)  (incremental; vectors not stored)
    k_total=g_total_numel=sum(p.numel() for p in shared)
    sum_vec=torch.zeros(k_total,dtype=torch.float64);sq_vec=torch.zeros(k_total,dtype=torch.float64)
    norm_list=[]
    for i in range(n):
        g=torch.autograd.grad(t_i[i],shared,retain_graph=True,allow_unused=True,materialize_grads=True)
        v=flat(g);sum_vec+=v;sq_vec+=v*v;norm_list.append(float(v.double().norm()));del g,v
    # t_i already carries the uniform 1/n reduction, so the identity is
    # SUM_i grad(t_i) == grad(L) (equivalently: mean of UNREDUCED per-sample
    # grads == grad of the batch mean). No second division by n.
    g_total=flat(torch.autograd.grad(total_loss,shared,retain_graph=True,allow_unused=True,materialize_grads=True))
    i1_ok=tol_check(sum_vec,g_total)
    i1_max=float((sum_vec-g_total).abs().max())
    # I2: separately computed components, combined with original coefficients
    g_pol=flat(torch.autograd.grad(policy_loss,shared,retain_graph=True,allow_unused=True,materialize_grads=True))
    g_val=flat(torch.autograd.grad(0.5*value_loss,shared,retain_graph=True,allow_unused=True,materialize_grads=True))
    g_ent=flat(torch.autograd.grad(-0.01*entropy_mean,shared,retain_graph=True,allow_unused=True,materialize_grads=True))
    comb=g_pol+g_val+g_ent
    i2_ok=tol_check(comb,g_total)
    i2_max=float((comb-g_total).abs().max())
    # named per-tensor quantities (weight/bias separately by name)
    import numpy as _np
    norm_arr=_np.asarray(norm_list)
    named={'per_sample_grad_rms_pooled':per_tensor((sq_vec/n).sqrt()),
        'per_sample_l2_norm':{'mean':float(norm_arr.mean()),'p50':float(_np.quantile(norm_arr,.5)),'p90':float(_np.quantile(norm_arr,.9)),'max':float(norm_arr.max())},
        'batch_loss_grad_rms':per_tensor(g_total),
        'component_grad_rms':{'policy':per_tensor(g_pol),'value':per_tensor(g_val),'entropy':per_tensor(g_ent)}}
    value_rms={n_:float(p.detach().double().square().mean().sqrt()) for n_,p in actor.named_parameters() if p.requires_grad and not n_.startswith('base.critic')}
    # cancellation: policy-only and total; groups pos/neg/zero advantage
    groups=['pos' if float(x)>0 else ('neg' if float(x)<0 else 'zero') for x in a]
    def cancellation(vecs):
        out={}
        for gname in ('pos','neg','zero'):
            idx=[i for i,g in enumerate(groups) if g==gname]
            if not idx:out[gname]={'count':0};continue
            S=torch.stack([vecs[i] for i in idx]).sum(0)
            out[gname]={'count':len(idx),'sum_group_l2':float(S.double().norm()),
                'sum_of_norms':float(sum(vecs[i].double().norm() for i in idx))}
        allS=torch.stack(vecs).sum(0)
        out['overall']={'sum_l2':float(allS.double().norm()),
            'sum_of_norms':float(sum(v.double().norm() for v in vecs)),
            'cancellation_factor':float(sum(v.double().norm() for v in vecs)/max(1e-30,float(allS.double().norm())))}
        return out
    def cancellation_incremental(term_i):
        sums={'pos':torch.zeros(k_total,dtype=torch.float64),'neg':torch.zeros(k_total,dtype=torch.float64),'zero':torch.zeros(k_total,dtype=torch.float64)}
        norm_sum={'pos':0.,'neg':0.,'zero':0.}
        for i in range(n):
            g=flat(torch.autograd.grad(term_i[i],shared,retain_graph=True,allow_unused=True,materialize_grads=True))
            gname=groups[i];sums[gname]+=g;norm_sum[gname]+=float(g.norm())
        allS=sums['pos']+sums['neg']+sums['zero']
        out={}
        for gname in ('pos','neg','zero'):
            out[gname]={'count':groups.count(gname),'sum_group_l2':float(sums[gname].double().norm()),'sum_of_norms':norm_sum[gname]}
        out['overall']={'sum_l2':float(allS.double().norm()),'sum_of_norms':sum(norm_sum.values()),
            'cancellation_factor':float(sum(norm_sum.values())/max(1e-30,float(allS.double().norm())))}
        return out
    cancel_policy=cancellation_incremental(l_i)
    flags,anyg=step_gate_flags(batch,actor)
    result={'run':run.name,'seed_index':si,'arm':arm,'pre_checkpoint':pre_ref['path'],
        'identity_checks':{'I1_sum_reduced_per_sample_equals_grad_L':i1_ok,'I1_max_abs_diff':i1_max,
            'I2_components_sum_equals_grad_L':i2_ok,'I2_max_abs_diff':i2_max,
            'tolerances':{'abs':TOL_ABS,'rel':TOL_REL},'shared_param_tensors':len(shared)},
        'named_quantities':named,'param_value_rms':value_rms,
        'instability_note':{'residual.2.weight':'parameter value rms %.2e is a transient near-zero state; grad/param ratio is unstable and undefined at zero init; not evidence of learning-signal strength'%value_rms['residual.2.weight']},
        'cancellation':{'policy_only':cancel_policy,'total':cancellation_incremental(t_i),
            'gate_attribution':{'taken_gated':sum(flags),'taken_ungated':sum(1 for f in flags if not f),
                'taken_gated_pos':sum(1 for i,g in enumerate(groups) if g=='pos' and flags[i]),
                'taken_gated_neg':sum(1 for i,g in enumerate(groups) if g=='neg' and flags[i])}},
        'advantage_groups':{g:groups.count(g) for g in ('pos','neg','zero')}}
    return result


def main():
    which=sys.argv[1] if len(sys.argv)>1 else 'gate'
    outs=[]
    if which=='gate':outs.append(analyze_seed(1))
    else:
        for si in (1,2,3,4,5,6):outs.append(analyze_seed(si))
    atomic(ROOT/'revision2_20261031'/f'GRADIENT_V2_{which}.json',outs)
    for o in outs:
        print(json.dumps({'seed':o['seed_index'],'I1':o['identity_checks']['I1_sum_reduced_per_sample_equals_grad_L'],
            'I1_max':o['identity_checks']['I1_max_abs_diff'],'I2':o['identity_checks']['I2_components_sum_equals_grad_L'],
            'I2_max':o['identity_checks']['I2_max_abs_diff'],
            'cancel_policy':o['cancellation']['policy_only']['overall']['cancellation_factor'],
            'cancel_total':o['cancellation']['total']['overall']['cancellation_factor'],
            'taken_gated':o['cancellation']['gate_attribution']['taken_gated']},ensure_ascii=False),flush=True)


if __name__=='__main__':main()
