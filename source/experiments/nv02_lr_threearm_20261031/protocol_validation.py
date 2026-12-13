"""NV02 protocol sample-integrity validation (item 2), with counterexample
self-tests. Runs OUTSIDE the generic statistics function: the formal analysis
may only ingest outcomes that pass this validator.

Checks per arm/seed over the registered eval runs:
  - exactly the six preregistered seeds, no missing/extra;
  - per seed: six opponent x seat strata, each exactly 50 unique complete BO3;
  - game identity (arm, seed, opponent, sample_index) unique -- no duplicates;
  - scores restricted to {0, 0.5, 1};
  - endpoint identity: every eval run's resume_checkpoint equals the registered
    frozen endpoint (path + sha256) for its (arm, seed).
"""
import json
from pathlib import Path
NV02=Path(__file__).resolve().parent

SEEDS=[2026110101,2026110102,2026110103,2026110104,2026110105,2026110106]
ARMS=('B0','M1-original','M1-LR')
OPPONENTS=('lucario','alakazam','archaludon')


def validate(arm_rows,arm,registered_endpoints,seeds=tuple(SEEDS),per_stratum=50):
    """arm_rows: list of {'score','seed','opponent','seat','sample_index',
    'endpoint':(path,sha256)}. registered_endpoints: {seed:(path,sha256)}.
    Returns {'accepted':bool,'violations':[...]}."""
    v=[]
    seen_seeds={r['seed'] for r in arm_rows}
    for s in seeds:
        if s not in seen_seeds:v.append(f'missing_seed:{s}')
    for s in sorted(seen_seeds):
        if s not in seeds:v.append(f'unregistered_seed:{s}')
    ids={}
    for r in arm_rows:
        if r['seed'] not in seeds:continue
        if r['score'] not in (0.0,0.5,1.0):v.append(f'invalid_score:{r["score"]}@{r["seed"]}/{r["opponent"]}/{r["sample_index"]}')
        key=(r['opponent'],r['seat'],r['sample_index'])
        if key in ids.setdefault(r['seed'],set()) and key in ids[r['seed']]:
            pass
        if key in ids[r['seed']]:v.append(f'duplicate_game:{r["seed"]}/{key}')
        ids[r['seed']].add(key)
        ep=r.get('endpoint')
        exp=registered_endpoints.get(r['seed'])
        if ep is None or tuple(ep)!=tuple(exp):v.append(f'endpoint_identity_mismatch:{r["seed"]}')
    for s in seeds:
        counts={}
        for r in arm_rows:
            if r['seed']!=s:continue
            counts[(r['opponent'],r['seat'])]=counts.get((r['opponent'],r['seat']),0)+1
        for op in OPPONENTS:
            for seat in (0,1):
                c=counts.get((op,seat),0)
                if c!=per_stratum:v.append(f'stratum_size:{s}/{op}/seat{seat}={c}!={per_stratum}')
    return {'accepted':not v,'violations':v}


def self_test():
    """Five counterexamples must each be rejected; a clean sample accepted."""
    good=[]
    endpoints={}
    for si,s in enumerate(SEEDS):
        endpoints[s]=(f'runs/fake-{si}/checkpoint.pt',f'sha{s}')
        for oi,op in enumerate(OPPONENTS):
            for seat in (0,1):
                for k in range(50):
                    good.append({'score':1.0 if k%3 else 0.5,'seed':s,'opponent':op,'seat':seat,
                        'sample_index':seat*50+k,'endpoint':(f'runs/fake-{si}/checkpoint.pt',f'sha{s}')})
    results={}
    results['clean_accepted']=validate(good,'B0',endpoints)['accepted']
    missing=[r for r in good if r['seed']!=SEEDS[0]]
    results['missing_seed_rejected']=not validate(missing,'B0',endpoints)['accepted']
    short=[r for r in good if not (r['seed']==SEEDS[1] and r['opponent']=='lucario' and r['seat']==0 and r['sample_index']==49)]
    results['short_stratum_rejected']=not validate(short,'B0',endpoints)['accepted']
    dup=list(good);dup.append(dict(good[0]))
    results['duplicate_rejected']=not validate(dup,'B0',endpoints)['accepted']
    bad=[dict(r,score=0.3) if i==0 else r for i,r in enumerate(good)]
    results['invalid_score_rejected']=not validate(bad,'B0',endpoints)['accepted']
    bad_ep=list(good);bad_ep[10]=dict(bad_ep[10],endpoint=('runs/other/checkpoint.pt','shax'))
    results['endpoint_mismatch_rejected']=not validate(bad_ep,'B0',endpoints)['accepted']
    results['ALL_OK']=all(results.values())
    return results


if __name__=='__main__':
    r=self_test()
    (NV02/'PROTOCOL_VALIDATION_SELFTEST.json').write_text(json.dumps(r,indent=1,ensure_ascii=False),encoding='utf-8')
    print(json.dumps(r,indent=1))
