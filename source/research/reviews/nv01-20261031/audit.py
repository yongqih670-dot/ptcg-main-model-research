"""Read-only NV01 audit; write supplemental evidence only in this directory."""
from pathlib import Path
from fractions import Fraction
import collections,hashlib,json,time
import numpy as np
import psutil
psutil.Process().cpu_affinity(psutil.Process().cpu_affinity()[-2:])
OUT=Path(__file__).resolve().parent
ROOT=OUT.parents[2]/'experiments/nv01_m1_overnight_20261031'
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()
started=time.time();protocol=read(ROOT/'PROTOCOL.json');freeze=read(ROOT/'reports/FREEZE_RECEIPT.json')
assert sha(ROOT/'PROTOCOL.json')==freeze['protocol_sha256']
data=collections.defaultdict(list);issues=[];traces=0;coverage=collections.Counter();nonstandard=[]
for run in sorted((ROOT/'runs').iterdir()):
    if not (run/'config.json').exists():continue
    cfg=read(run/'config.json')
    if cfg.get('mode')!='evaluate' or cfg.get('engineering_only'):continue
    if not (run/'terminal.json').exists():issues.append(f'nonterminal:{run.name}')
    else:
        t=read(run/'terminal.json')
        if t.get('reason')!='complete' or t.get('returncode')!=0:nonstandard.append({'run':run.name,'terminal':t})
    if not (run/'outcomes.json').exists():continue
    endpoint=read(ROOT/'control'/f"nv-s{cfg['replicate']}-{cfg['arm']}-endpoint.json")
    assert cfg['resume_checkpoint']['sha256']==endpoint['sha256']
    rows=read(run/'outcomes.json');data[cfg['replicate'],cfg['arm']].extend(rows)
    for row in rows:
        assert row['statuses']==['DONE','DONE']
        assert row['score'] in (0,.5,1)
        assert not any(x.get('random_fallback_calls',0) for x in row.get('opponent_diagnostics',[]))
        assert sha(ROOT/row['public_trace_path'])==row['public_trace_sha256']
        coverage.update(row['feature_coverage']);traces+=1
scores={};diffs=[];rng=np.random.default_rng(20261031);draws=np.zeros(20000,dtype=np.int64)
for seed in range(1,7):
    means={}
    for arm in ('B0','M1'):
        rows=data[seed,arm];assert len(rows)==300
        identities=[(r['assignment']['opponent'],r['assignment']['sample_index']) for r in rows]
        assert len(set(identities))==300
        means[arm]=Fraction(sum(int(r['score']*2) for r in rows),600)
    diff=means['M1']-means['B0'];diffs.append(float(diff));scores[seed]={**{a:float(v) for a,v in means.items()},'diff':float(diff)}
    for opponent in ('lucario','alakazam','archaludon'):
        for seat in (0,1):
            vectors=[]
            for arm in ('M1','B0'):
                rows=[r for r in data[seed,arm] if r['assignment']['opponent']==opponent and r['learner_seat']==seat]
                assert len(rows)==50
                assert {r['assignment']['sample_index'] for r in rows}==set(range(seat,100,2))
                vectors.append(np.array([int(r['score']*2) for r in rows],dtype=np.int64))
            a,b=vectors
            draws+=a[rng.integers(0,50,size=(20000,50))].sum(1)-b[rng.integers(0,50,size=(20000,50))].sum(1)
ci=np.quantile(draws.astype(float)/(2*50*36),[.025,.975]).tolist()
original=read(ROOT/'reports/NV01_RESULTS.json')
assert np.allclose(ci,np.array(original['bootstrap']['ci95'])/2,atol=1e-14,rtol=0)
ds=np.array(diffs);half=2.570582*ds.std(ddof=1)/np.sqrt(6)
endpoints={}
for p in sorted((ROOT/'control').glob('nv-*-endpoint.json')):
    ref=read(p);assert sha(ROOT/ref['path'])==ref['sha256'];endpoints[p.name]=ref
source=read(ROOT/'control/source_manifest.json');source_issues=[n for n,h in source.items() if sha(ROOT/'source'/n)!=h]
result={'reviewed_at_unix':time.time(),'protocol_sha256':sha(ROOT/'PROTOCOL.json'),'protocol_receipt_matches':True,
    'raw_complete_BO3':traces,'raw_sample_identity_seat_status_trace_hash_checks_passed':True,'raw_reliability_errors':issues,
    'nonstandard_evaluation_terminals':nonstandard,'per_seed':scores,'mean_diff':float(ds.mean()),
    'corrected_bootstrap_ci95':ci,'original_bootstrap_ci95':original['bootstrap']['ci95'],
    'bootstrap_bug':'Scores multiplied by2 into integer half-point units, but final bootstrap differences never divided by2.',
    't_interval_ci95':[float(ds.mean()-half),float(ds.mean()+half)],'seed_sample_sd':float(ds.std(ddof=1)),
    'coverage':dict(coverage),'endpoint_sha_checks':len(endpoints),'current_source_manifest_mismatches':source_issues,
    'mean_scores':{a:sum(r['score'] for (s,b),rows in data.items() if b==a for r in rows)/1800 for a in ('M1','B0')},
    'probe_caveats':['Argmax unchanged is not a probability distribution unchanged; recorded probability deltas are nonzero.',
        'Probe toggles residual on/off on same trained M1 backbone; not comparison to independently trained B0.',
        'Probe uses historical LM02 observations, resets tracker per observation, and only first chunk/first pick; not full native action replay.',
        'attach_residual_abs_max takes maximum of signed residuals, not absolute residuals; negative maxima in output are mislabeled.',
        'Low learning rate, low dose, weak useful gradient, and nearly action-common residual shifts remain unseparated hypotheses.'],
    'verdict':'not_established_do_not_integrate; unchanged by corrected bootstrap','original_sources_and_results_modified':False,
    'audit_seconds':time.time()-started,'audit_script_sha256':sha(Path(__file__))}
(OUT/'AUDIT.json').write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding='utf-8')
print(json.dumps({k:result[k] for k in ('raw_complete_BO3','mean_diff','corrected_bootstrap_ci95','t_interval_ci95','endpoint_sha_checks','current_source_manifest_mismatches','coverage','audit_seconds')},ensure_ascii=False))
