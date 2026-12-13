import importlib.util,json,hashlib,sys,time,shutil
from pathlib import Path
P=Path(__file__).resolve().parent;R=P.parents[1]
sys.path.insert(0,str(R))
import analyze as new
spec=importlib.util.spec_from_file_location('original_analysis',P/'analyze.py');old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def rows(wins,n=16):
    return [dict(score=int(i<w),assignment=dict(opponent=o),learner_seat=s) for (o,s),w in zip([(o,s) for o in ('lucario','alakazam','archaludon') for s in (0,1)],wins) for i in range(n)]
checks=[]
for w in ([9,10,7,6,8,8],[9]*6,[7]*6,[8]*6,[16]*6,[0]*6):
    a,b=rows(w),rows([8]*6);x=old.comparison(a,b);y=new.comparison(a,b)
    assert abs(x['gain']-y['gain'])<1e-14
    assert max(abs(a-b) for a,b in zip(x['ci95'],y['ci95']))<1e-14
    assert y['gain']==(sum(w)-48)/96
    checks.append(dict(wins=w,old_gain=x['gain'],new_gain=y['gain'],old_ci=x['ci95'],new_ci=y['ci95']))
assert checks[0]['old_gain']>0 and checks[0]['new_gain']==0
assert new.comparison(rows([0]*6),rows([0]*6))['ci95']==[0,0]
state=json.loads((R/'state.json').read_text());assert state['active_job'] is None
assert not (R/'control/local_heavy.lock').exists()
for cfg in (R/'runs').glob('*/config.json'):
    c=json.loads(cfg.read_text());assert c['mode']!='evaluate' or c.get('engineering_only')
protocol=json.loads((R/'PROTOCOL.json').read_text())
assert sha(P/'PROTOCOL.json')==sha(R/'PROTOCOL.json')
assert sha(P/'analyze.py')==protocol['controller_sha256']['analyze.py']
for n,h in {**protocol['source_sha256'],**protocol['controller_sha256']}.items():
    if n!='analyze.py':assert sha(R/n)==h,n
run=R/'runs/20261029T140719_train_306035'
points=json.loads((run/'checkpoints.json').read_text())['points'];assert len(points)==2
for x in points:assert sha(R/x['path'])==x['sha256']
shutil.copyfile(R/'reports/workflow-result.json',P/'stopped-workflow-result.json')
shutil.copyfile(R/'analyze.py',P/'repaired-analyze.py')
receipt=dict(at=time.time(),protocol_sha256=sha(R/'PROTOCOL.json'),file='analyze.py',old_sha256=sha(P/'analyze.py'),new_sha256=sha(R/'analyze.py'),passed=True,no_scientific_evaluation_started=True,training_and_model_sources_unchanged=True,random_draws_seeds_sample_sizes_weights_thresholds_unchanged=True,method='Exact half-score integer bootstrap accumulation and rational point estimate; no epsilon decision threshold',tests=checks,recovery_points=points,validation_sha256=sha(Path(__file__)))
(P/'receipt.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
print(json.dumps(receipt,indent=2))
