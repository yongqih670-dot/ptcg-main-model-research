"""Bounded read-only evidence capture for the stopped positive TR16 raw."""
from pathlib import Path
import json,subprocess,sys
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import read_json,atomic_json,utcnow
from ptcg_lab.server_boundary_audit import ssh_command
D=R/'research/autonomy/activations/TR16-volume-600000-20261102/clock-recovery-20261103'
rid='20261102T153218Z_tr16-volume-segment-001_ab385e';cfg=read_json(R/'runs'/rid/'config.json')
remote=r'''
import os,json,signal,subprocess,hashlib
from pathlib import Path
signal.alarm(80)
r=Path('/srv/storage2/project_user/ptcg-hybrid-v3');j=r/'jobs'/RUNID
assert r.resolve()==r and j.resolve()==j and r.stat().st_uid==j.stat().st_uid==os.getuid()==1005
t=json.loads((j/'ticket.json').read_text());identity=json.loads((j/'identity.json').read_text())
out=subprocess.run(['systemctl','--user','show',t['unit'],'-p','InvocationID','-p','ExecMainStartTimestampMonotonic','-p','ActiveState','-p','SubState','-p','ControlGroup'],capture_output=True,text=True,check=True,timeout=10).stdout
p=dict(x.split('=',1) for x in out.splitlines() if '=' in x)
assert p['InvocationID']==identity['invocation_id'] and p['ExecMainStartTimestampMonotonic']==identity['start_monotonic'] and p['ActiveState']=='failed' and not p['ControlGroup']
files={}
for name in ['failure.json','active-clock-server.json','active-clock-settings.json','progress.json','resource-training-control.json','resources.json','recovery-v2.json','phase-timing-worker.json','phase-timing-driver.json','phase-timing.json','inflight.json','framework-v2-cadence.jsonl','resource-samples.jsonl']:
 f=j/name
 if not f.exists():continue
 size=f.stat().st_size
 with f.open('rb') as stream:
  stream.seek(max(0,size-100000));raw=stream.read(100000)
 files[name]={'bytes':size,'mtime_ns':f.stat().st_mtime_ns,'tail':raw.decode('utf-8',errors='replace')}
series=[]
for f in sorted((j/'series').glob('[0-9]'*6+'.json')):
 n=int(f.stem)
 if n>=2861:
  v=json.loads(f.read_text());series.append({'series_id':n,'sha256':hashlib.sha256(f.read_bytes()).hexdigest(),'summary':v})
print(json.dumps({'identity':identity,'service':p,'files':files,'tail_series':series,
 'phase_timing_files':[f.name for f in j.glob('*timing*.json')],
 'host_CPU':subprocess.run(['cat','/proc/loadavg'],capture_output=True,text=True).stdout.strip()}))
'''.replace('RUNID',repr(rid))
result=subprocess.run(ssh_command(cfg),input=remote,text=True,capture_output=True,timeout=90)
if result.returncode:raise RuntimeError(result.stderr[-3000:])
value=json.loads(result.stdout);D.mkdir(exist_ok=True)
atomic_json(D/'READONLY_FAILURE_EVIDENCE.json',dict(value,at=utcnow()))
print(json.dumps({'saved':True,'identity':value['identity'],'series_after_checkpoint':len(value['tail_series']),
 'series_decisions':sum(x['summary'].get('learner_decisions',0) for x in value['tail_series']),
 'timing_files':value['phase_timing_files'],'files':{k:{'bytes':v['bytes'],'mtime_ns':v['mtime_ns']} for k,v in value['files'].items()}}))
