"""Read-only identity-bound observation; no job or training mutation."""
from pathlib import Path
import sys

R=Path(r'D:/project')
p=R/'scripts/inspect_NT1_job.py'
s=p.read_text(encoding='utf-8')
s=s.replace("'trial-metrics.json']:","'trial-metrics.json','training-updates.json','NT1-selfplay-snapshot-audit.json','phase-timing-train.json','actual-resource-share.json']:")
n="result['recovery_points']=[{k:v for k,v in p.items() if k in ['generation','cursor','commit_id','committed_unix']} for p in d['points']]"
assert n in s
s=s.replace(n,n+";result['recovery_index_full']=d")
s=s.replace("for name in ['progress.json',", "result['owned_physical_free_bytes']=__import__('shutil').disk_usage(r).free\nresult['owned_space_observed_unix']=__import__('time').time()\nfor name in ['progress.json',",1)
s=s.replace('print(x.stdout)', '''d=json.loads(x.stdout)
generation=max(point['generation'] for point in d['recovery_points'])
out=R/'research/autonomy/activations/NT1-TR17B-tactical-20261109/science-d0-001-live-20261109'/f'RECOVERY_INDEX_OBSERVED_g{generation}.json'
if not out.exists():out.write_text(json.dumps(d,indent=2)+'\\n',encoding='utf-8')
print(json.dumps({key:d.get(key) for key in ['service','progress.json','training-updates.json','NT1-selfplay-snapshot-audit.json','phase-timing-train.json','actual-resource-share.json','recovery_points','stderr.log','owned_physical_free_bytes','owned_space_observed_unix']},ensure_ascii=False))
''')
sys.argv=[str(p),'20261109T112313Z_nt1-d0-science-001_7aea65']
exec(compile(s,str(p),'exec'),{'__file__':str(p),'__name__':'__main__'})
