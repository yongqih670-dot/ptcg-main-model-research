"""Read small, identity-bound metadata from one owned NT1 job; never mutate it."""
from pathlib import Path
import json,subprocess,sys
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import read_json
from ptcg_lab.server_boundary_audit import ssh_command
run=R/'runs'/sys.argv[1];lease=read_json(run/'remote-job.json');cfg=read_json(run/'config.json')
assert cfg['forward_phase']=='NT1' and lease['identity']
payload={'run':run.name,'lease':lease}
code='P='+repr(payload)+r'''
import json,os,sys,signal
from pathlib import Path
signal.alarm(25)
r=Path('/srv/storage2/project_user/ptcg-hybrid-v3');j=r/'jobs'/P['run'];assert r.resolve()==r and j.resolve().is_relative_to(r) and j.stat().st_uid==os.getuid()==1005
sys.path.insert(0,str(j/'control'));from ptcg_lab.systemd_job import inspect_service,identity
props=inspect_service(P['lease']['unit']);boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip();assert identity(props,boot)==P['lease']['identity']
result={'run_id':P['run'],'service':{k:props[k] for k in ['ActiveState','SubState','ControlGroup','ExecMainStatus','Result']},'files':[p.name for p in j.iterdir()]}
for name in ['progress.json','active-clock-server.json','clock-health-publication-reservation.json','latest-exact-GPU-restore.json','complete-inherited-state-restore.json','NT1-native-public-damage-audit.json','NT1-real-input-parity.json','NT1-real-full-BPTT.json','trial-metrics.json']:
 p=j/name
 if p.exists() and p.stat().st_size<64000:result[name]=json.loads(p.read_bytes())
if (j/'recovery-v2.json').exists():
 d=json.loads((j/'recovery-v2.json').read_bytes());result['recovery_points']=[{k:v for k,v in p.items() if k in ['generation','cursor','commit_id','committed_unix']} for p in d['points']]
for name in ['stderr.log','logs/payload.log','stdout.log']:
 p=j/name
 if p.exists():
  with p.open('rb') as f:f.seek(max(0,p.stat().st_size-3500));result[name]=f.read().decode('utf-8',errors='replace')
print(json.dumps(result))
'''
x=subprocess.run(ssh_command(cfg),input=code,text=True,capture_output=True,timeout=35)
if x.returncode:raise RuntimeError(x.stderr[-1000:])
print(x.stdout)
