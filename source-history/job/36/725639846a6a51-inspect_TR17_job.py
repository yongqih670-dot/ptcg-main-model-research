"""Read only one registered owned job's bounded logs and progress."""
import sys,subprocess,json
from pathlib import Path
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root))
from ptcg_lab.io import read_json,atomic_json,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
run=root/'runs'/sys.argv[1];config=read_json(run/'config.json');lease=read_json(run/'remote-job.json')
if run.name!=lease['run_id'] or config.get('forward_phase')!='TR17':raise ValueError('Registered TR17 job only')
script="""import json,os
from pathlib import Path
p=Path('/srv/storage2/project_user/ptcg-hybrid-v3/jobs')/RUN
if p.resolve()!=p or p.stat().st_uid!=os.getuid():raise ValueError('Owned exact job only')
out={}
for name in ['engine-manifest.json','progress.json','resources.json','payload-config.json','latest-exact-GPU-restore.json','metrics.json','logs/payload.log','error.json','trial-metrics.json']:
 q=p/name
 if q.exists():
  raw=q.read_bytes()
  out[name]=raw[-5000:].decode(errors='replace') if name.endswith('.log') else json.loads(raw)
print(json.dumps(out,ensure_ascii=False))
""".replace('RUN',repr(run.name))
result=subprocess.run(ssh_command(config)+['python3 -'],input=script,capture_output=True,text=True,encoding='utf-8',timeout=30)
if result.returncode:raise RuntimeError(result.stderr[:2000])
row={'at':utcnow(),'run_id':run.name,'observation':json.loads(result.stdout)}
folder=run/'diagnostics';folder.mkdir(exist_ok=True)
atomic_json(folder/('read-'+row['at'].replace(':','').replace('+','_')+'.json'),row)
obs=row['observation'];compact={k:obs[k] for k in ('progress.json','latest-exact-GPU-restore.json','metrics.json','logs/payload.log') if k in obs}
if 'resources.json' in obs:compact['GPU']=obs['resources.json'].get('gpu')
print(json.dumps(compact,ensure_ascii=False,indent=2))
