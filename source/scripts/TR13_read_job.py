"""Bounded read-only diagnostics of a single registered own TR13 run."""
import json
import subprocess
import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json
from ptcg_lab.server_boundary_audit import ssh_command

run=sys.argv[1]
if len(run)>110 or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-' for c in run):raise ValueError('run id')
config=read_json(ROOT/'runs'/run/'config.json')
code="""import json
from pathlib import Path
p=Path('/srv/storage2/project_user/ptcg-hybrid-v3/jobs')/RUN
for name in ['payload-config.json','derived-inheritance.json','checkpoint-commits/index.json','recovery-v2.json','derived-gpu-bootstrap.json','derived-gpu-restore.json','framework-v2-cold-recovery.json','progress.json','resources.json','failure.json','trial-metrics.json']:
 f=p/name
 if f.exists():
  print(name,{'bytes':f.stat().st_size,'mtime':f.stat().st_mtime})
  if name in ['progress.json','resources.json','failure.json','derived-gpu-bootstrap.json','derived-gpu-restore.json','framework-v2-cold-recovery.json']:
   d=json.loads(f.read_text());print(str({k:d.get(k) for k in ['at','stage','version','pending_decisions','error','gpu','complete','same_GPU_fresh_process_rng_and_outputs_exact','conditional_logp_max_error','CPU_GPU_value_max_error']})[:1800])
f=p/'logs/payload.log'
if f.exists():
 with f.open('rb') as s:s.seek(max(0,f.stat().st_size-2000));print(s.read().decode(errors='replace'))
""".replace('RUN',repr(run))
result=subprocess.run(ssh_command(config),input=code,text=True,capture_output=True,timeout=45)
print(result.stdout);print('ssh_exit',result.returncode,result.stderr[-200:])
