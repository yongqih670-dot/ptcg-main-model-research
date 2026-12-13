"""Real-inference-path residual probe: stored decision rows are the exact
inputs the sampler produced during training; no tracker reconstruction.

For each endpoint policy (residual ON = its own arm, OFF = same weights with the
residual path skipped) measure, on realistic collected states:
  - taken-action logp delta, max |dp| over merged legal options, argmax change rate
  - KL(p_on || p_off), base score dispersion, gate coverage
Also cross-policy divergence: KL(M1_endpoint || B0_endpoint) paired by seed vs
KL(B0_si || B0_sj) across seeds, on the same stored rows.
"""
import gzip,json,sys,collections
from pathlib import Path
import numpy as np
import torch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'source'))
from lm.control import read,sha,atomic
from lm.model import build
from ptcg_lab.rl_core import merged_scores

PARENT=torch.load(ROOT/'checkpoints/TR11_parent.pt',map_location='cpu',weights_only=False)
BUNDLE=ROOT/'source/agents/frozen/ppo-zero-anchor'
DEVICE='cuda' if torch.cuda.is_available() else 'cpu'


def load_actor_from(ref):
    path=ROOT/ref['path']
    if sha(path)!=ref['sha256']:raise ValueError('endpoint bytes changed')
    saved=torch.load(path,map_location='cpu',weights_only=False)
    actor,features,optimizer=build(PARENT,BUNDLE,saved['arm'],'cpu')
    actor.load_state_dict(saved['model'])
    return actor.to(DEVICE).eval(),saved['arm'],saved['version']


@torch.no_grad()
def forward_scores(actor,steps):
    """steps: list of step dicts; returns per-step merged base logits list (on) using actor.arm as-is."""
    rows=np.concatenate([s['rows'] for s in steps])
    out=[]
    B=512
    for i in range(0,len(rows),B):
        scores,_=actor.forward_eval(torch.from_numpy(rows[i:i+B]).to(DEVICE))
        out.append(scores.cpu())
    return torch.cat(out)


def decision_metrics(actor,decision,stop):
    steps=decision['steps']
    on_all=forward_scores(actor,steps)
    actor.arm='B0'
    off_all=forward_scores(actor,steps)
    actor.arm='M1'
    m=collections.Counter()
    logp_on=0.;logp_off=0.;kl_sum=0.;maxdp=0.;argmax_flip=False
    base_disp=[]
    gate_opts=0;gate_total=0;target_gated=False
    offset=0
    for s in steps:
        count=len(s['rows']);n=s['n'];mapping=s['mapping']
        on=on_all[offset:offset+count];off=off_all[offset:offset+count];offset+=count
        lon=merged_scores(on,mapping,n,stop);loff=merged_scores(off,mapping,n,stop)
        dist_on=torch.distributions.Categorical(logits=lon.double())
        dist_off=torch.distributions.Categorical(logits=loff.double())
        t=torch.as_tensor(s['target'])
        logp_on+=float(dist_on.log_prob(t));logp_off+=float(dist_off.log_prob(t))
        p_on=dist_on.probs.double();p_off=dist_off.probs.double()
        kl_sum+=float((p_on*(torch.log(p_on+1e-300)-torch.log(p_off+1e-300))).sum())
        maxdp=max(maxdp,float((p_on-p_off).abs().max()))
        if int(lon.argmax())!=int(loff.argmax()):argmax_flip=True
        legal=lon[:-1]
        real=legal[legal>-1e8]  # exclude masked-option sentinel logits
        base_disp.append(float(real.std()) if len(real)>1 else 0.)
        extra=s['rows'][0][actor.base_width:].reshape(-1,2*32)
        gates=[float(extra[j,0]) for j in range(n)]
        gate_opts+=sum(1 for g in gates if g>0);gate_total+=n
        if 0<=int(s['target'])<n and gates[int(s['target'])]>0:target_gated=True
    m['logp_delta_abs']=abs(logp_on-logp_off);m['kl']=kl_sum;m['max_dp']=maxdp
    m['argmax_flip']=1. if argmax_flip else 0.
    m['base_score_dispersion_mean']=float(np.mean(base_disp))
    m['gate_fraction']=gate_opts/max(1,gate_total);m['decision_has_gate']=1. if gate_opts else 0.
    m['target_gated']=1. if target_gated else 0.
    return m


def series_files(run,limit=6):
    files=sorted(run.glob('series-*.pt.gz'))[-limit:]
    out=[]
    for f in files:
        with gzip.open(f,'rb') as stream:data=torch.load(stream,map_location='cpu',weights_only=False)
        if data['summary']['statuses']!=['DONE','DONE']:continue
        out.append(data['decisions'])
    return out


@torch.no_grad()
def probe_endpoint(arm,seed_index):
    ref=read(ROOT/'control'/f'nv-s{seed_index}-{arm}-endpoint.json')
    actor,loaded_arm,version=load_actor_from(ref)
    run_dirs=[r for r in sorted((ROOT/'runs').iterdir()) if (r/'config.json').exists()
             and read(r/'config.json').get('arm')==arm and read(r/'config.json').get('replicate')==seed_index
             and read(r/'config.json').get('mode')=='train' and not read(r/'config.json').get('engineering_only')]
    run=run_dirs[-1]
    decisions=[]
    for batch in series_files(run):
        decisions.extend(batch)
    decisions=decisions[-1500:]
    agg=collections.Counter();n=0
    for d in decisions:
        m=decision_metrics(actor,d,actor.stop)
        for k,v in m.items():agg[k]+=v
        n+=1
    result={'arm':arm,'seed_index':seed_index,'endpoint_version':version,'decisions':n,
        'logp_delta_abs_mean':agg['logp_delta_abs']/n,'kl_on_off_mean':agg['kl']/n,
        'max_dp_mean':agg['max_dp']/n,'argmax_change_rate':agg['argmax_flip']/n,
        'base_score_dispersion_mean':agg['base_score_dispersion_mean']/n,
        'gate_fraction_of_options':agg['gate_fraction']/n,'decisions_with_gated_option_share':agg['decision_has_gate']/n,
        'taken_action_gated_share':agg['target_gated']/n,
        'rows_source':str(run.name)}
    print(json.dumps(result,ensure_ascii=False),flush=True)
    return result


@torch.no_grad()
def cross_divergence(seed_i,arm_a,seed_j,arm_b):
    """KL(policy_a || policy_b) per decision on a's stored rows; taken-action logp delta."""
    actor_a,_,_=load_actor_from(read(ROOT/'control'/f'nv-s{seed_i}-{arm_a}-endpoint.json'))
    actor_b,_,_=load_actor_from(read(ROOT/'control'/f'nv-s{seed_j}-{arm_b}-endpoint.json'))
    run_dirs=[r for r in sorted((ROOT/'runs').iterdir()) if (r/'config.json').exists()
             and read(r/'config.json').get('arm')==arm_a and read(r/'config.json').get('replicate')==seed_i
             and read(r/'config.json').get('mode')=='train' and not read(r/'config.json').get('engineering_only')]
    decisions=[]
    for batch in series_files(run_dirs[-1]):decisions.extend(batch)
    decisions=decisions[-1500:]
    kl_sum=0.;flip=0.;n=0;disp=[]
    for d in decisions:
        steps=d['steps'];rows=np.concatenate([s['rows'] for s in steps])
        sa=forward_scores(actor_a,steps);sb=forward_scores(actor_b,steps)
        offset=0;flip_d=False
        for s in steps:
            count=len(s['rows']);n_opt=s['n']
            la=merged_scores(sa[offset:offset+count],s['mapping'],n_opt,actor_a.stop)
            lb=merged_scores(sb[offset:offset+count],s['mapping'],n_opt,actor_b.stop)
            offset+=count
            pa=torch.distributions.Categorical(logits=la.double()).probs.double()
            pb=torch.distributions.Categorical(logits=lb.double()).probs.double()
            kl_sum+=float((pa*(torch.log(pa+1e-300)-torch.log(pb+1e-300))).sum())
            if int(la.argmax())!=int(lb.argmax()):flip_d=True
            legal=la[:-1]
            real=legal[legal>-1e8]
            if len(real)>1:disp.append(float(real.std()))
        if flip_d:flip+=1
        n+=1
    return {'a':f's{seed_i}/{arm_a}','b':f's{seed_j}/{arm_b}','decisions':n,
        'kl_mean':kl_sum/n,'argmax_change_rate':flip/n,'base_score_dispersion_mean':float(np.mean(disp))}


def main():
    which=sys.argv[1] if len(sys.argv)>1 else 'residual'
    if which=='residual':
        results=[]
        for si in range(1,7):
            results.append(probe_endpoint('M1',si))
        results.append(probe_endpoint('B0',1))  # control: must be exactly zero
        atomic(ROOT/'followup_20261031'/'REALPATH_PROBE.json',results)
    else:
        out={'paired_same_seed':[],'cross_seed_B0':[]}
        for si in range(1,7):
            out['paired_same_seed'].append(cross_divergence(si,'M1',si,'B0'))
        for si,sj in ((1,2),(1,3),(2,4),(3,5),(4,6),(5,6)):
            out['cross_seed_B0'].append(cross_divergence(si,'B0',sj,'B0'))
        atomic(ROOT/'followup_20261031'/'POLICY_DIVERGENCE.json',out)
        print(json.dumps(out,ensure_ascii=False)[:2000])


if __name__=='__main__':main()
