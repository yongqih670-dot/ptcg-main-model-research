"""Unified-corpus mechanism comparison (revision 20261031).

Corpus is frozen FIRST (manifest + sha256), then all model comparisons run on
exactly the same fixed states. Comparisons: (a) same M1 endpoint residual
on/off; (b) same-seed M1 vs B0; (c) cross-seed B0 vs B0 (all 15 unordered
pairs, predeclared). Metrics reported for ALL steps and for GATED steps
separately: bidirectional KL, total variation, max probability change, argmax
difference, quantiles. Candidate-pair residual logit differences supplement
the aggregate measures so a common offset cannot mask relative effects.

No training, no optimizer updates.
"""
import gzip,json,sys,time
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
DEVICE='cuda'
OUT=ROOT/'revision_20261031'
SERIES_PER_RUN=4;MAX_PER_SERIES=250


def scientific_runs(arm,si):
    out=[]
    for r in sorted((ROOT/'runs').iterdir()):
        cp=r/'config.json'
        if not cp.exists():continue
        c=read(cp)
        if c.get('mode')=='train' and c.get('arm')==arm and c.get('replicate')==si and not c.get('engineering_only'):
            out.append(r)
    return out


def build_corpus():
    """Frozen sampling rule: last 4 complete series per run, stride-subsampled."""
    manifest={'rule':f'last {SERIES_PER_RUN} complete (DONE/DONE) series per scientific training run, stride subsample to <= {MAX_PER_SERIES} decisions per series, all steps of each selected decision','entries':[]}
    corpus=[]
    for si in range(1,7):
        for arm in ('B0','M1'):
            run=scientific_runs(arm,si)[-1]
            series=sorted(run.glob('series-*.pt.gz'))[-SERIES_PER_RUN:]
            for f in series:
                with gzip.open(f,'rb') as s:data=torch.load(s,map_location='cpu',weights_only=False)
                if data['summary']['statuses']!=['DONE','DONE']:continue
                dec=data['decisions'];n=len(dec)
                stride=max(1,int(np.ceil(n/MAX_PER_SERIES)))
                picked=list(range(0,n,stride))[:MAX_PER_SERIES]
                manifest['entries'].append({'run':run.name,'arm':arm,'seed_index':si,'series_file':f.name,
                    'series_id':int(dec[0]['series_id']),'series_len':n,'stride':stride,'picked':picked})
                for i in picked:corpus.append(dec[i])
    blob=json.dumps(manifest,sort_keys=True).encode()
    manifest['corpus_decision_count']=len(corpus)
    manifest['manifest_sha256']=__import__('hashlib').sha256(blob).hexdigest()
    atomic(OUT/'CORPUS_MANIFEST.json',manifest)
    return corpus,manifest


def load_endpoint(arm,si):
    ref=read(ROOT/'control'/f'nv-s{si}-{arm}-endpoint.json')
    saved=torch.load(ROOT/ref['path'],map_location='cpu',weights_only=False)
    actor,features,opt=build(PARENT,BUNDLE,saved['arm'],'cpu')
    actor.load_state_dict(saved['model'])
    return actor.to(DEVICE).eval()


@torch.no_grad()
def forward_all(actor,steps):
    rows=np.concatenate([s['rows'] for s in steps])
    outs=[]
    for i in range(0,len(rows),512):
        sc,_=actor.forward_eval(torch.from_numpy(rows[i:i+B_]).to(DEVICE))
        outs.append(sc.cpu())
    return torch.cat(outs)
B_=512


@torch.no_grad()
def collect(actor,corpus):
    """One pass: on/off logits per step + gate flags + per-option residual."""
    base_w=actor.base_width
    out=[]
    for d in corpus:
        steps=d['steps']
        rows=np.concatenate([s['rows'] for s in steps])
        ons=[];offs=[]
        for i in range(0,len(rows),B_):
            blk=torch.from_numpy(rows[i:i+B_]).to(DEVICE)
            sc,_=actor.forward_eval(blk);ons.append(sc.cpu())
            actor.arm='B0';sc2,_=actor.forward_eval(blk);actor.arm='M1';offs.append(sc2.cpu())
        on_s=torch.cat(ons);off_s=torch.cat(offs)
        off=0
        for k,s in enumerate(steps):
            cnt=len(s['rows'])
            lon=merged_scores(on_s[off:off+cnt],s['mapping'],s['n'],actor.stop).double()
            loff=merged_scores(off_s[off:off+cnt],s['mapping'],s['n'],actor.stop).double()
            extra=s['rows'][0][base_w:].reshape(64,64)
            gates=[float(extra[j,0]) for j in range(s['n'])]
            dm=on_s[off:off+cnt]-off_s[off:off+cnt]
            resids=[]
            for j in range(s['n']):
                i_j=0 if cnt==1 else next(i for i in range(cnt) if 0<=int(s['mapping'][i][j])<s['n'])
                resids.append(float(dm[i_j,j].item()))
            off+=cnt
            out.append({'lon':lon,'loff':loff,'n':s['n'],'target':s['target'],
                'gated':any(g>0 for g in gates),'gates':gates,'residuals':resids})
    return out


def dist_metrics(recs):
    kl_po_qp=[];kl_qo_pq=[];tv=[];maxdp=[];flip=0
    for r in recs:
        p=torch.softmax(r['lon'],0);q=torch.softmax(r['loff'],0)
        kl_po_qp.append(float((p*(torch.log(p+1e-300)-torch.log(q+1e-300))).sum()))
        kl_qo_pq.append(float((q*(torch.log(q+1e-300)-torch.log(p+1e-300))).sum()))
        tv.append(float((p-q).abs().sum()/2));maxdp.append(float((p-q).abs().max()))
        if int(r['lon'].argmax())!=int(r['loff'].argmax()):flip+=1
    q=lambda a,p: float(np.quantile(a,p)) if a else None
    n=len(recs)
    return {'steps':n,'kl_on_off_mean':float(np.mean(kl_po_qp)),'kl_off_on_mean':float(np.mean(kl_qo_pq)),
        'tv_mean':float(np.mean(tv)),'max_dp_mean':float(np.mean(maxdp)),
        'argmax_change_rate':flip/max(1,n),
        'kl_p50':q(kl_po_qp,.5),'kl_p90':q(kl_po_qp,.9),'kl_p99':q(kl_po_qp,.99),'kl_max':q(kl_po_qp,1.),
        'tv_p90':q(tv,.9),'tv_max':q(tv,1.),'max_dp_p99':q(maxdp,.99),'max_dp_max':q(maxdp,1.)}


def candidate_residual_metrics(recs):
    """Residual logit differences BETWEEN candidates (common offset removed)."""
    top_gap_ratio=[];pairwise_max=[];gated_pair=[]
    for r in recs:
        res=r['residuals'];n=r['n']
        base=r['loff'][:n].numpy()  # residual-free base logits
        if n<2:continue
        order=np.argsort(base)[::-1]
        top1,top2=order[0],order[1]
        top_gap_ratio.append(abs(res[top1]-res[top2])/max(1e-9,abs(base[top1]-base[top2])))
        gated=[j for j in range(n) if r['gates'][j]>0]
        if len(gated)>=2:
            gr=[res[j] for j in gated]
            pairwise_max.append(max(gr)-min(gr))
            gated_pair.append(abs(res[gated[0]]-res[gated[1]]))
    q=lambda a,p: float(np.quantile(a,p)) if a else None
    return {'candidate_top2_residual_gap_ratio_median':q(top_gap_ratio,.5),
        'candidate_top2_residual_gap_ratio_p90':q(top_gap_ratio,.9),
        'gated_pairwise_residual_range_median':q(pairwise_max,.5),
        'gated_pairwise_residual_range_p90':q(pairwise_max,.9),
        'gated_states_with_2plus_candidates':len(pairwise_max)}


def main():
    began=time.monotonic()
    corpus,manifest=build_corpus()
    print('corpus frozen:',manifest['corpus_decision_count'],'decisions, manifest',manifest['manifest_sha256'][:16],flush=True)
    policies={}
    for si in range(1,7):
        policies[('M1',si)]=load_endpoint('M1',si)
        policies[('B0',si)]=load_endpoint('B0',si)
    recs_by_policy={}
    for key,actor in policies.items():
        recs_by_policy[key]=collect(actor,corpus)
        print('forwarded',key,flush=True)
    results={'corpus':{'decisions':manifest['corpus_decision_count'],'manifest_sha256':manifest['manifest_sha256'],
        'rule':manifest['rule'],'balance':{'runs':12,'series_per_run':4}},
        'residual_on_off_per_M1':{},'same_seed_M1_B0':{},'cross_seed_B0_B0':{},
        'candidate_residual':{}}
    for si in range(1,7):
        recs=recs_by_policy[('M1',si)]
        gated=[r for r in recs if r['gated']];allr=recs
        results['residual_on_off_per_M1'][str(si)]={'all':dist_metrics(allr),'gated':dist_metrics(gated),
            'candidate':candidate_residual_metrics(recs)}
        a=recs_by_policy[('M1',si)];b=recs_by_policy[('B0',si)]
        ab=[{'lon':x['lon'],'loff':y['loff'],'n':x['n']} for x,y in zip(a,b)]
        results['same_seed_M1_B0'][str(si)]={'all':dist_metrics(ab),'gated':dist_metrics([x for x,y in zip(ab,b) if y['gated']])}
    pairs=[(i,j) for i in range(1,7) for j in range(i+1,7)]
    for i,j in pairs:
        a=recs_by_policy[('B0',i)];b=recs_by_policy[('B0',j)]
        ab=[{'lon':x['lon'],'loff':y['loff'],'n':x['n']} for x,y in zip(a,b)]
        results['cross_seed_B0_B0'][f'{i}-{j}']={'all':dist_metrics(ab),'gated':dist_metrics([x for x,y in zip(ab,b) if y['gated']])}
    # cross-seed aggregate
    cl=[v['all']['kl_on_off_mean'] for v in results['cross_seed_B0_B0'].values()]
    fl=[v['all']['argmax_change_rate'] for v in results['cross_seed_B0_B0'].values()]
    sl=[v['all']['kl_on_off_mean'] for v in results['same_seed_M1_B0'].values()]
    sf=[v['all']['argmax_change_rate'] for v in results['same_seed_M1_B0'].values()]
    results['summary']={'same_seed_M1_B0_kl_mean_over_6':float(np.mean(sl)),'same_seed_M1_B0_flip_mean_over_6':float(np.mean(sf)),
        'cross_seed_B0_B0_kl_mean_over_15':float(np.mean(cl)),'cross_seed_B0_B0_flip_mean_over_15':float(np.mean(fl)),
        'note':'ranges overlap; sample sets share states but KL is directional and pairs are not independent; no equivalence bound is claimed'}
    results['seconds']=round(time.monotonic()-began,1)
    atomic(OUT/'CORPUS_MECHANISM.json',results)
    print(json.dumps(results['summary'],indent=1))


if __name__=='__main__':main()
