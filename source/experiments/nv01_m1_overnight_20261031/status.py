"""Compact NV01 status line: endpoints, BO3 counts, failures, last event."""
import json,glob,sys
from pathlib import Path
R=Path(__file__).resolve().parent
eps=len(list(R.glob('control/nv-s*-endpoint.json')))
bo3={}
for out in R.glob('runs/*/outcomes.json'):
    cfgp=out.parent/'config.json'
    if not cfgp.exists():continue
    try:c=json.loads(cfgp.read_text(encoding='utf-8-sig'))
    except Exception:continue
    if c.get('mode')!='evaluate' or c.get('engineering_only'):continue
    k=(c['replicate'],c['arm']);bo3[k]=bo3.get(k,0)+len(json.loads(out.read_text(encoding='utf-8-sig')))
log=(R/'control'/'driver.log').read_text(encoding='utf-8').strip().splitlines()
last=json.loads(log[-1])
fails=sum(1 for l in log if 'eval_chunk_failed' in l)
print(f"endpoints={eps}/12 BO3={sorted(bo3.items())} eval_failures={fails}")
print(f"last: {last['clock']} {last['event']} {last.get('label') or (last.get('arm'),last.get('seed_index'))}")
