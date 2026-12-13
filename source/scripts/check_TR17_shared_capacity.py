"""Read current authorized GPU capacity and the exact owned job's control state."""
import json,subprocess,sys
from pathlib import Path
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root))
from ptcg_lab.io import read_json,atomic_json,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
run=root/'runs'/sys.argv[1];config=read_json(run/'config.json')
if config.get('forward_phase')!='TR17':raise ValueError('Registered TR17 run required')
script="""import json,os,subprocess
from pathlib import Path
p=Path('/srv/storage2/project_user/ptcg-hybrid-v3/jobs')/RUN
if p.resolve()!=p or p.stat().st_uid!=os.getuid():raise ValueError('Owned exact job required')
r=subprocess.run(['nvidia-smi','--query-gpu=index,uuid,memory.free,utilization.gpu','--format=csv,noheader,nounits'],capture_output=True,text=True,check=True)
rows=[]
for line in r.stdout.splitlines():
 fields=[x.strip() for x in line.split(',')]
 if int(fields[0]) in (4,5,6,7):rows.append({'index':int(fields[0]),'uuid':fields[1],'free_MiB':int(fields[2]),'utilization_percent':int(fields[3])})
out={'authorized_GPUs':rows}
for name in ['resource-training-control.json','resources.json','active-clock-server.json']:
 if (p/name).exists():out[name]=json.loads((p/name).read_bytes())
print(json.dumps(out))
""".replace('RUN',repr(run.name))
r=subprocess.run(ssh_command(config)+['python3 -'],input=script,capture_output=True,text=True,encoding='utf-8',timeout=30)
if r.returncode:raise RuntimeError(r.stderr[:2000])
out={'at':utcnow(),'run_id':run.name,'observation':json.loads(r.stdout)}
target=run/'diagnostics'/('capacity-'+out['at'].replace(':','').replace('+','_')+'.json')
atomic_json(target,out)
print(json.dumps(out,ensure_ascii=False,indent=2))
