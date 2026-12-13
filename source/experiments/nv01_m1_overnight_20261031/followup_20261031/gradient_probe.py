"""Gradient and update-magnitude diagnostics on REAL training data. No training.

- UPDATE_AUDIT: minibatch steps actually executed, KL early-stop frequency (updates.json).
- ADAM_STATE: per-parameter-group Adam step counts, moments, effective per-step
  update sizes from the endpoints' saved optimizer states; residual drift from
  its zero initialization.
- GRADIENT_PROBE: exact replay of the final update's minibatch order (RNG from
  the penultimate checkpoint) on a throwaway in-memory copy; residual vs base
  actor vs value gradient norms, gate sparsity, one measured Adam step.
"""
import gzip,json,sys,collections
from pathlib import Path
import numpy as np
import torch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'source'))
from lm.control import read,sha,atomic
from lm.model import build
from ptcg_lab.rl_core import gae,ppo_step,rng_state,restore_rng

PARENT=torch.load(ROOT/'checkpoints/TR11_parent.pt',map_location='cpu',weights_only=False)
BUNDLE=ROOT/'source/agents/frozen/ppo-zero-anchor'


def scientific_train_runs(arm,seed_index):
    out=[]
    for r in sorted((ROOT/'runs').iterdir()):
        cp=r/'config.json'
        if not cp.exists():continue
        c=read(cp)
        if c.get('mode')=='train' and c.get('arm')==arm and c.get('replicate')==seed_index and not c.get('engineering_only'):
            out.append(r)
    return out


def update_audit():
    rows=[]
    for si in range(1,7):
        for arm in ('B0','M1'):
            runs=scientific_train_runs(arm,si)
            updates=[];total_steps=0;skipped=0
            for r in runs:
                if (r/'updates.json').exists():
                    for u in read(r/'updates.json'):
                        updates.append(u)
                        for s in u['steps']:
                            total_steps+=1
                            if s.get('skipped_for_kl'):skipped+=1
            kls=[s.get('approx_kl') for u in updates for s in u['steps'] if s.get('approx_kl') is not None]
            ents=[s.get('entropy') for u in updates for s in u['steps'] if s.get('entropy') is not None]
            rows.append({'arm':arm,'seed_index':si,'updates':len(updates),
                'minibatch_steps_executed':total_steps,'skipped_for_kl':skipped,
                'skip_rate':skipped/max(1,total_steps),
                'approx_kl_mean':float(np.mean(kls)) if kls else None,
                'entropy_first':ents[0] if ents else None,'entropy_last':ents[-1] if ents else None,
                'final_unique':updates[-1].get('unique_PPO_trained_decisions') if updates else None})
    atomic(ROOT/'followup_20261031'/'UPDATE_AUDIT.json',rows)
    print(json.dumps(rows,ensure_ascii=False)[:1200])
    return rows


def adam_state():
    out=[]
    for si in range(1,7):
        ref=read(ROOT/'control'/f'nv-s{si}-M1-endpoint.json')
        path=ROOT/ref['path']
        if sha(path)!=ref['sha256']:raise ValueError('endpoint changed')
        saved=torch.load(path,map_location='cpu',weights_only=False)
        actor0,_,opt0=build(PARENT,BUNDLE,'M1','cpu')
        actor0.load_state_dict(saved['model'])
        opt_state=saved['optimizer'];groups=opt_state['param_groups']
        # Saved param_groups hold integer indices in construction order:
        # group0 = base actor (named_parameters order, non-value), group1 =
        # base value_mlp, group2 = residual.
        np_ordered=[n for n,_ in actor0.named_parameters()]
        base_actor_names=[n for n in np_ordered if n.startswith('base.') and not n.startswith('base.value_mlp.')]
        value_names=[n for n in np_ordered if n.startswith('base.value_mlp.')]
        residual_names=['residual.0.weight','residual.0.bias','residual.2.weight','residual.2.bias']
        expected=[base_actor_names,value_names,residual_names]
        params_index={};group_lr={}
        for gi,g in enumerate(groups):
            for k,idx in enumerate(g['params']):
                params_index[idx]=expected[gi][k];group_lr[idx]=g['lr']
        def stat(name):
            idx=next((i for i,nm in params_index.items() if nm==name),None)
            st=opt_state['state'].get(idx) if idx is not None else None
            if not st:return {'step':0}
            d={'step':int(st.get('step',0))}
            if 'exp_avg' in st:
                m=st['exp_avg'];v=st['exp_avg_sq']
                eff=group_lr[idx]*m.abs()/(v.sqrt()+1e-5)
                d.update(exp_avg_l2=float(m.double().norm()),eff_step_mean=float(eff.mean()),eff_step_max=float(eff.max()))
            return d
        w1_init=saved_init_w1()
        entry={'seed_index':si,
            'residual':{n:stat(n) for n in residual_names},
            'residual_w2_l2_from_zero':float(actor0.residual[-1].weight.double().norm()),
            'residual_b2_abs_max':float(actor0.residual[-1].bias.abs().max()),
            'w1_drift_from_init_l2':float((actor0.residual[0].weight-w1_init).double().norm()),
            'base_actor_step_mean':float(np.mean([stat(n)['step'] for n in base_actor_names])),
            'base_actor_eff_step_mean':float(np.mean([stat(n).get('eff_step_mean',0.) for n in base_actor_names])),
            'value_step_mean':float(np.mean([stat(n)['step'] for n in value_names]))}
        out.append(entry)
        print(json.dumps(entry,ensure_ascii=False)[:700],flush=True)
    atomic(ROOT/'followup_20261031'/'ADAM_STATE.json',out)
    return out


_init_cache={}
def saved_init_w1():
    """Residual first-layer weights at initialization (head_init_seed 2026102901)."""
    if 'w1' in _init_cache:return _init_cache['w1']
    actor,_,_=build(PARENT,BUNDLE,'M1','cpu')
    _init_cache['w1']=actor.residual[0].weight.detach().clone()
    return _init_cache['w1']


def gradient_probe(seed_index=1,arm='M1'):
    runs=scientific_train_runs(arm,seed_index)
    run=runs[-1]
    points=read(run/'checkpoints.json')['points']
    pre_ref=points[0]
    pre_path=ROOT/pre_ref['path']
    if sha(pre_path)!=pre_ref['sha256']:raise ValueError('pre-update checkpoint changed')
    saved=torch.load(pre_path,map_location='cpu',weights_only=False)
    decisions=saved['pending']
    actor,features,opt=build(PARENT,BUNDLE,arm,'cpu')
    actor.load_state_dict(saved['model']);opt.load_state_dict(saved['optimizer'])
    restore_rng(saved['rng'])
    adv,ret=gae(decisions,1.,1.);adv=(adv-adv.mean())/(adv.std()+1e-8)
    indices=np.random.permutation(len(decisions))
    residual_ids={id(p) for p in actor.residual.parameters()}
    value_ids={id(p) for n,p in actor.base.named_parameters() if n.startswith('value_mlp.')}
    mb_rows=[]
    clone=None
    for epoch in range(2):
        offset=0
        while offset<len(indices):
            chosen=indices[offset:offset+256]
            batch=[decisions[i] for i in chosen];a=torch.as_tensor(adv[chosen]);r=torch.as_tensor(ret[chosen])
            old=torch.tensor([d['old_logp'] for d in batch],dtype=torch.float64)
            logp,values,entropy=evaluate(actor,batch)
            ratio=(logp-old).exp()
            policy_loss=-torch.minimum(ratio*a,ratio.clamp(.8,1.2)*a).mean()
            value_loss=(values-r).square().mean()
            loss=policy_loss+0.5*value_loss-0.01*entropy.mean()
            g_res=torch.autograd.grad(loss,[p for p in actor.residual.parameters()],retain_graph=True,allow_unused=True)
            shared=[p for n,p in actor.named_parameters() if p.requires_grad and id(p) not in residual_ids and id(p) not in value_ids]
            g_base=torch.autograd.grad(loss,shared,retain_graph=True,allow_unused=True)
            g_val=torch.autograd.grad(loss,[p for p in actor.base.parameters() if id(p) in value_ids],allow_unused=True)
            norm=lambda gs:float(sum(g.detach().double().square().sum() for g in gs if g is not None).sqrt())
            gate_pairs=0;total_opts=0;target_gated=0
            for d in batch:
                for s in d['steps']:
                    extra=s['rows'][0][actor.base_width:].reshape(64,64)
                    gates=[float(extra[j,0]) for j in range(s['n'])]
                    gate_pairs+=sum(1 for g in gates if g>0);total_opts+=s['n']
                    if 0<=int(s['target'])<s['n'] and gates[int(s['target'])]>0:target_gated+=1
            mb_rows.append({'epoch':epoch,'offset':int(offset),'residual_grad_l2':norm(g_res),
                'base_actor_grad_l2':norm(g_base),'value_grad_l2':norm(g_val),
                'approx_kl':float(((ratio-1)-(logp-old)).mean().detach()),
                'gate_pairs':gate_pairs,'total_options':total_opts,'taken_gated':target_gated,
                'n_decisions':len(batch)})
            offset+=len(chosen)
        if mb_rows and mb_rows[-1]['approx_kl']>0.02:break  # worker breaks epoch on kl
    # one real Adam step on a throwaway copy (measured, never persisted)
    actor2,features2,opt2=build(PARENT,BUNDLE,arm,'cpu')
    actor2.load_state_dict(saved['model']);opt2.load_state_dict(saved['optimizer'])
    before={n:p.detach().clone() for n,p in actor2.named_parameters() if p.requires_grad}
    batch=[decisions[i] for i in indices[:256]]
    ppo_step(actor2,opt2,batch,adv[indices[:256]],ret[indices[:256]],actor2.stop,
        clip=.2,entropy_coef=.01,value_coef=.5,max_grad_norm=.5,target_kl=None,normalize_advantages=False)
    deltas={n:float((p.detach()-before[n]).double().norm()) for n,p in actor2.named_parameters() if p.requires_grad and n.startswith('residual.')}
    base_deltas=[float((p.detach()-before[n]).double().norm()) for n,p in actor2.named_parameters() if p.requires_grad and n.startswith('base.') and not n.startswith('base.value_mlp.')]
    result={'seed_index':seed_index,'arm':arm,'pre_checkpoint':pre_ref['path'],
        'pending_decisions':len(decisions),'minibatches_measured':len(mb_rows),
        'residual_grad_l2_mean':float(np.mean([r['residual_grad_l2'] for r in mb_rows])),
        'base_actor_grad_l2_mean':float(np.mean([r['base_actor_grad_l2'] for r in mb_rows])),
        'value_grad_l2_mean':float(np.mean([r['value_grad_l2'] for r in mb_rows])),
        'minibatches_with_zero_residual_grad':sum(1 for r in mb_rows if r['residual_grad_l2']==0.),
        'gate_pairs_per_minibatch_mean':float(np.mean([r['gate_pairs'] for r in mb_rows])),
        'options_per_minibatch_mean':float(np.mean([r['total_options'] for r in mb_rows])),
        'taken_gated_per_minibatch_mean':float(np.mean([r['taken_gated'] for r in mb_rows])),
        'approx_kl_first_minibatch':mb_rows[0]['approx_kl'],
        'one_step_residual_delta_l2':deltas,'one_step_base_delta_l2_mean':float(np.mean(base_deltas)),
        'minibatch_rows':mb_rows[:10]}
    atomic(ROOT/'followup_20261031'/'GRADIENT_PROBE.json',result)
    print(json.dumps({k:v for k,v in result.items() if k!='minibatch_rows'},ensure_ascii=False))


def evaluate(model,decisions):
    from ptcg_lab.rl_core import merged_scores as ms
    rows=np.concatenate([s['rows'] for d in decisions for s in d['steps']])
    scores,values=model.forward_eval(torch.from_numpy(rows))
    offset=0;logps=[];ents=[];vs=[]
    for d in decisions:
        terms=[];ent=[];vs.append(values[offset,0])
        for s in d['steps']:
            count=len(s['rows'])
            logits=ms(scores[offset:offset+count],s['mapping'],s['n'],model.stop)
            dist=torch.distributions.Categorical(logits=logits.double())
            terms.append(dist.log_prob(torch.as_tensor(s['target'])))
            ent.append(dist.entropy());offset+=count
        logps.append(torch.stack(terms).sum());ents.append(torch.stack(ent).sum())
    return torch.stack(logps),torch.stack(vs),torch.stack(ents)


if __name__=='__main__':
    cmd=sys.argv[1] if len(sys.argv)>1 else 'all'
    if cmd in ('audit','all'):update_audit()
    if cmd in ('adam','all'):adam_state()
    if cmd in ('grad','all'):gradient_probe()
