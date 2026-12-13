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
out['preparation_files']=[q.name for q in sorted(p.iterdir()) if q.is_file()]
identity=json.loads((p/'identity.json').read_bytes())
import subprocess
props=subprocess.run(['systemctl','--user','show',identity['unit'],'--property=ExecMainPID','--property=ActiveState','--property=SubState'],capture_output=True,text=True,check=True).stdout
out['owned_service_properties']=props
pid=int(next(line.split('=',1)[1] for line in props.splitlines() if line.startswith('ExecMainPID=')))
if pid and Path('/proc',str(pid)).exists():
 proc=Path('/proc',str(pid))
 if proc.stat().st_uid!=os.getuid():raise ValueError('Owned service PID only')
 out['owned_main_io']=(proc/'io').read_text();out['owned_main_wait']=(proc/'wchan').read_text()
 out['owned_main_children']=(proc/'task'/str(pid)/'children').read_text()
 children={}
 for child in out['owned_main_children'].split()[:8]:
  cp=Path('/proc',child)
  if cp.exists() and cp.stat().st_uid==os.getuid():
   children[child]={'io':(cp/'io').read_text(),'wait':(cp/'wchan').read_text(),
    'status': '\\n'.join(l for l in (cp/'status').read_text().splitlines() if l.startswith(('State:','VmRSS:','Threads:')))}
   opened=[]
   for fd in list((cp/'fd').iterdir())[:64]:
    try:
     target=fd.resolve();position=(cp/'fdinfo'/fd.name).read_text()
     if str(target).startswith('/srv/storage2/project_user/ptcg-hybrid-v3/') and target.is_file():
      opened.append({'path':str(target),'bytes':target.stat().st_size,
       'position':next((l for l in position.splitlines() if l.startswith('pos:')),None)})
    except (FileNotFoundError,PermissionError,OSError):pass
   children[child]['owned_open_project_files']=opened
 out['owned_children_resources']=children
for name in ['engine-manifest.json','progress.json','resources.json','payload-config.json','recovery-v2.json','latest-exact-GPU-restore.json','complete-inherited-state-restore.json','TR17-numerical-parity-diagnosis-progress.json','TR17-numerical-parity-diagnosis.json','TR17-layer-source-trace.json','TR17-real-input-parity.json','TR17-real-input-parity-failed.json','TR17-real-full-BPTT.json','TR17-next-step-reference.json','TR17-cold-next-step-comparison.json','framework-v2-cold-recovery.json','metrics.json','logs/payload.log','stdout.log','stderr.log','failure.json','error.json','trial-metrics.json']:
 q=p/name
 if q.exists():
  raw=q.read_bytes()
  out[name]=raw[-5000:].decode(errors='replace') if name.endswith('.log') else json.loads(raw)
cadence=p/'framework-v2-cadence.jsonl'
if cadence.exists():
 if cadence.stat().st_size>2*2**20:raise ValueError('Bounded cadence metadata only')
 raw=cadence.read_bytes();rows=[json.loads(line) for line in raw.splitlines() if line]
 gaps=[row['reliable_commit_gap_seconds'] for row in rows if row.get('reliable_commit_gap_seconds') is not None]
 out['reliable_checkpoint_cadence']={'sha256':__import__('hashlib').sha256(raw).hexdigest(),'record_count':len(rows),
  'maximum_gap_seconds':max(gaps) if gaps else None,'all_gaps_within800':all(g<=800 for g in gaps),'latest_records':rows[-3:]}
print(json.dumps(out,ensure_ascii=False))
""".replace('RUN',repr(run.name))
result=subprocess.run(ssh_command(config)+['python3 -'],input=script,capture_output=True,text=True,encoding='utf-8',timeout=30)
if result.returncode:raise RuntimeError(result.stderr[:2000])
row={'at':utcnow(),'run_id':run.name,'observation':json.loads(result.stdout)}
folder=run/'diagnostics';folder.mkdir(exist_ok=True)
atomic_json(folder/('read-'+row['at'].replace(':','').replace('+','_')+'.json'),row)
obs=row['observation'];compact={k:obs[k] for k in ('progress.json','latest-exact-GPU-restore.json','complete-inherited-state-restore.json','TR17-numerical-parity-diagnosis-progress.json','TR17-numerical-parity-diagnosis.json','TR17-real-input-parity.json','TR17-real-input-parity-failed.json','TR17-real-full-BPTT.json','TR17-next-step-reference.json','TR17-cold-next-step-comparison.json','framework-v2-cold-recovery.json','metrics.json','logs/payload.log','stdout.log','stderr.log','failure.json') if k in obs}
if 'TR17-layer-source-trace.json' in obs:compact['TR17-layer-source-trace.json']=obs['TR17-layer-source-trace.json']
if 'reliable_checkpoint_cadence' in obs:compact['reliable_checkpoint_cadence']=obs['reliable_checkpoint_cadence']
compact.update({k:obs[k] for k in ('owned_service_properties','owned_main_io','owned_main_wait','owned_main_children','owned_children_resources') if k in obs})
if 'progress.json' not in obs:compact['preparation_files']=obs['preparation_files']
if 'resources.json' in obs:compact['GPU']=obs['resources.json'].get('gpu')
if 'recovery-v2.json' in obs:
 index=obs['recovery-v2.json']
 compact['recovery-v2.json']={k:index[k] for k in ('run_id','epoch')}
 compact['recovery-v2.json']['points']=[{k:p[k] for k in ('generation','cursor','model','commit_id')} for p in index['points']]
print(json.dumps(compact,ensure_ascii=False,indent=2))
