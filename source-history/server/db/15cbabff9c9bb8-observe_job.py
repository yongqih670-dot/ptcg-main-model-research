"""One-shot bounded read-only observation of this task's exact ticket unit."""
import json,shlex,subprocess,time,datetime
from pathlib import Path
ROOT=Path(__file__).resolve().parent;PROJECT=ROOT.parents[4]
owner=json.loads((PROJECT/'research/autonomy/job.lock').read_text());case=owner['case']
if not case.startswith('framework-v4-'):raise ValueError('Not this task lock')
code="""
import json,pathlib,subprocess,sys
root=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3/engineering')/sys.argv[1]
t=root/'ticket.json'
if not t.exists():print(json.dumps({'ticket_exists':False}));raise SystemExit()
ticket=json.loads(t.read_text());s=subprocess.run(['systemctl','--user','show',ticket['unit'],'--property=MainPID,ActiveState,SubState,Result,InvocationID,MemoryCurrent,MemoryPeak,CPUUsageNSec,ControlGroup'],capture_output=True,text=True,timeout=5)
d={'ticket_exists':True,'ticket':ticket,'properties':dict(x.split('=',1) for x in s.stdout.splitlines() if '=' in x)}
cg=d['properties'].get('ControlGroup')
if cg:
 d['owned_processes']=[]
 for pid in (pathlib.Path('/sys/fs/cgroup')/cg.lstrip('/')/'cgroup.procs').read_text().split():
  proc=pathlib.Path('/proc')/pid
  try:d['owned_processes'].append({'pid':int(pid),'command':proc.joinpath('cmdline').read_bytes().replace(bytes([0]),b' ').decode()[-600:],'wchan':proc.joinpath('wchan').read_text()})
  except FileNotFoundError:pass
 d['pilot_reports']={p.name:json.loads(p.read_text()) for p in (root/'packet').glob('*-summary.json')}
 work=root/'packet'/ticket['case']
 if work.exists():
  d['engineering_work']={'objects':len(list((work/'objects').glob('*.bin'))),'outbox_rows':len(list((work/'archive-outbox').glob('*.json'))),'ACKs':len(list((work/'archive-acks').glob('*.json')))}
  for name in ('engineering-progress.json','reliable-ACK.json','native-replay.json','TR17-real-input-parity.json','cold-0.json','cold-1.json','full-update.json'):
   if (work/name).exists():
    row=json.loads((work/name).read_text());d['engineering_work'][name]={k:v for k,v in row.items() if k not in ('full_model_synthetic_overflow','steps')}
 for name in ('watchdog-failure.json','watchdog-terminal.json'):
  if (root/'packet'/name).exists():d[name]=json.loads((root/'packet'/name).read_text())
p=root/'packet/summary.json'
if p.exists():
 report=json.loads(p.read_text());d['summary']={'status':report['status'],'rows':[{k:v for k,v in row.items() if k not in ('mapping','shards','source_engine_paths')} for row in report.get('rows',[])]}
print(json.dumps(d))
"""
cmd=['ssh','-T','-i',r'C:/Users/project_user\.ssh\project_key','-p','22022','-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=10','project_user@192.0.2.1','/usr/bin/python3','-B','-c',shlex.quote(code),case]
start=time.monotonic();p=subprocess.run(cmd,capture_output=True,text=True,timeout=20)
out=ROOT/'reports'/('observation-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'.json')
out.write_text(json.dumps({'wall_seconds':time.monotonic()-start,'returncode':p.returncode,'result':json.loads(p.stdout) if not p.returncode else None,'stderr':p.stderr},indent=2),encoding='utf-8');print(p.stdout if not p.returncode else p.stderr)
