"""Gradient-contribution decomposition on a real historical minibatch (s1-M1).

No optimizer step. Measures, on the pre-final-update state and the real first
minibatch (exact RNG replay of the historical permutation):
  - policy / value / entropy gradient contributions SEPARATELY on the shared
    non-value parameters (the blind critic has its own blocks; verify whether
    value loss touches the shared trunk at all);
  - per-sample residual-W2 gradients grouped by advantage sign and by
    gated-taken, so cancellation is quantified instead of asserted;
  - per-element relative gradient scale of W2 vs a base policy-head tensor.
"""
import json,sys
from pathlib import Path
import numpy as np
import torch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'source'))
from lm.control import read,sha,atomic
from lm.model import build
from ptcg_lab.rl_core import gae,restore_rng
from ptcg_lab.rl_core import merged_scores

PARENT=torch.load(ROOT/'checkpoints/TR11_parent.pt',map_location='cpu',weights_only=False)
BUNDLE=ROOT/'source/agents/frozen/ppo-zero-anchor'


def evaluate_terms(model,decisions):
    rows=np.concatenate([s['rows'] for d in decisions for s in d['steps']])
    scores,values=model.forward_eval(torch.from_numpy(rows))
    offset=0;logps=[];ents=[];vs=[]
    for d in decisions:
        terms=[];ent=[];vs.append(values[offset,0])
        for s in d['steps']:
            cnt=len(s['rows'])
            logits=merged_scores(scores[offset:offset+cnt],s['mapping'],s['n'],model.stop)
            dist=torch.distributions.Categorical(logits=logits.double())
            terms.append(dist.log_prob(torch.as_tensor(s['target'])))
            ent.append(dist.entropy());offset+=cnt
        logps.append(torch.stack(terms).sum());ents.append(torch.stack(ent).sum())
    return torch.stack(logps),torch.stack(vs),torch.stack(ents)


def main():
    si=1;arm='M1'
    run=sorted([r for r in (ROOT/'runs').iterdir() if (r/'config.json').exists()
        and read(r/'config.json').get('arm')==arm and read(r/'config.json').get('replicate')==si
        and read(r/'config.json').get('mode')=='train' and not read(r/'config.json').get('engineering_only')])[-1]
    pre_ref=read(run/'checkpoints.json')['points'][0]
    pre=torch.load(ROOT/pre_ref['path'],map_location='cpu',weights_only=False)
    actor,features,opt=build(PARENT,BUNDLE,arm,'cpu')
    actor.load_state_dict(pre['model']);opt.load_state_dict(pre['optimizer'])
    restore_rng(pre['rng'])
    pending=pre['pending']
    adv,ret=gae(pending,1.,1.);adv=(adv-adv.mean())/(adv.std()+1e-8)
    indices=np.random.permutation(len(pending))
    batch=[pending[i] for i in indices[:256]];a=adv[indices[:256]]
    old=torch.tensor([d['old_logp'] for d in batch],dtype=torch.float64)
    logp,values,ents=evaluate_terms(actor,batch)
    ratio=(logp-old).exp()
    a_t=torch.as_tensor(a)
    per_policy=-torch.minimum(ratio*a_t,ratio.clamp(.8,1.2)*a_t)      # per-decision policy terms
    per_entropy=ents                                                   # per-decision entropies
    policy_loss=per_policy.mean();value_loss=(values-torch.as_tensor(ret[indices[:256]])).square().mean()
    entropy_mean=per_entropy.mean()
    value_ids={id(p) for n,p in actor.base.named_parameters() if n.startswith('value_mlp.')}
    critic_ids={id(p) for n,p in actor.base.named_parameters() if n.startswith('base.critic')}
    shared=[p for n,p in actor.named_parameters() if p.requires_grad and id(p) not in value_ids and not n.startswith('base.critic')]
    g_policy=torch.autograd.grad(policy_loss,shared,retain_graph=True,allow_unused=True)
    g_value=torch.autograd.grad(0.5*value_loss,shared,retain_graph=True,allow_unused=True,materialize_grads=True)
    g_entropy=torch.autograd.grad(-0.01*entropy_mean,shared,retain_graph=True,allow_unused=True)
    def norm(gs):return float(sum(g.detach().double().square().sum() for g in gs if g is not None).sqrt())
    value_touches_shared=any(g is not None and float(g.abs().sum())>0 for g in g_value)
    # per-sample W2 gradients grouped by advantage sign / gated-taken
    W2=[p for n,p in actor.residual.named_parameters() if n.startswith('2.')]
    per=[]  # (adv, gated_taken, gW2_vector)
    for i,d in enumerate(batch):
        term=per_policy[i]-0.01*per_entropy[i]/256  # entropy is a mean; its per-sample weight
        g=torch.autograd.grad(term,W2,retain_graph=True,allow_unused=True)
        vec=torch.cat([x.detach().flatten() for x in g if x is not None]) if any(x is not None for x in g) else torch.zeros(33)
        gated_taken=any((0<=int(s['target'])<s['n']) and float(s['rows'][0][actor.base_width:].reshape(64,64)[int(s['target']),0])>0 for s in d['steps'])
        per.append((float(a[i]),gated_taken,vec))
    pos=[v for av,_,v in per if av>0];neg=[v for av,_,v in per if av<=0]
    pos_t=torch.stack(pos).sum(0) if pos else torch.zeros(33);neg_t=torch.stack(neg).sum(0) if neg else torch.zeros(33)
    total=sum(x[2] for x in per)
    sum_norms=sum(float(x[2].double().norm()) for x in per)
    gate_pos=[v for av,g,v in per if av>0 and g];gate_neg=[v for av,g,v in per if av<=0 and g]
    # relative per-element gradient scale: W2 vs the base policy score head
    score_head=[p for n,p in actor.base.named_parameters() if n=='score_mlp.2.weight'][0]
    gsh=torch.autograd.grad(policy_loss,[score_head],retain_graph=True)[0]
    result={'run':run.name,'pre_checkpoint':pre_ref['path'],'minibatch':256,
        'shared_param_tensors':len(shared),
        'policy_grad_l2_shared':norm(g_policy),'value_grad_l2_shared':norm(g_value),
        'entropy_grad_l2_shared':norm(g_entropy),'value_loss_touches_shared_trunk':bool(value_touches_shared),
        'per_sample_W2':{'n_samples':len(per),
            'pos_count':len(pos),'neg_count':len(neg),
            'pos_group_l2':float(pos_t.double().norm()),'neg_group_l2':float(neg_t.double().norm()),
            'sum_group_l2':float((pos_t+neg_t).double().norm()),
            'sum_of_norms':sum_norms,
            'cancellation_factor':sum_norms/max(1e-12,float(total.double().norm())),
            'gated_taken_positive_count':len(gate_pos),'gated_taken_nonpositive_count':len(gate_neg),
            'per_sample_gW2_rms':float(torch.stack([x[2] for x in per]).square().mean().sqrt())},
        'relative_gradient_scale':{
            'W2_value_rms':float(actor.residual[-1].weight.detach().double().square().mean().sqrt()),
            'W2_grad_rms':float(torch.stack([x[2] for x in per]).square().mean().sqrt()),
            'score_head_value_rms':float(score_head.detach().double().square().mean().sqrt()),
            'score_head_policy_grad_rms':float(gsh.detach().double().square().mean().sqrt())}}
    atomic(ROOT/'revision_20261031'/'GRADIENT_DECOMPOSITION.json',result)
    print(json.dumps(result,indent=1)[:2200])


if __name__=='__main__':main()
