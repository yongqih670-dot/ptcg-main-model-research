"""Bounded read-only observation of this revision's exact owned job."""
import datetime,json,shlex,subprocess,sys,time,uuid
from pathlib import Path
ROOT=Path(__file__).resolve().parent
CODE=r'''
import json,os,pathlib,resource,signal,subprocess,sys,time
signal.alarm(20);resource.setrlimit(resource.RLIMIT_AS,(128*2**20,128*2**20))
os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
case=sys.argv[1];assert case.startswith('framework-v12-') and '/' not in case and '\\' not in case
root=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3/engineering')/case
if not root.exists():
 print(json.dumps({'case':case,'phase':'server admission has not yet created this case','server_files_written':0}));sys.exit(0)
assert root.resolve()==root and root.stat().st_uid==os.getuid()
ticket=json.loads((root/'ticket.json').read_text());assert ticket['case']==case and ticket['science_credit']==0
assert ticket['manifest_sha256']==sys.argv[2] and ticket['project_id']=='00000000-0000-0000-0000-4000ec5b6d9f'
p=subprocess.run(['systemctl','--user','show',ticket['unit'],'--property=MainPID,InvocationID,ControlGroup,ActiveState,Result'],capture_output=True,text=True,timeout=5)
rows={'case':case,'unit':ticket['unit'],'properties':dict(x.split('=',1) for x in p.stdout.splitlines() if '=' in x),'systemctl_returncode':p.returncode,'deadline_seconds_left':ticket['deadline_unix']-time.time()}
work=root/'packet'/case
rows['prepared_work_exists']=work.exists()
if work.exists():rows['work_top_level_files']=[p.name for p in work.iterdir() if p.is_file()][:40]
path=work/'recovery-v2.json'
if path.exists():
 points=json.loads(path.read_text()).get('points',[])
 if points:
  point=max(points,key=lambda x:x['generation']);rows['latest_durable_point']={'generation':point['generation'],'model_revision':point['model']['state_revision']}
path=work/'TR17-real-input-parity.json'
if path.exists():rows['parity_scalars']={k:v for k,v in json.loads(path.read_text()).items() if isinstance(v,(int,float,bool,str))}
path=work/'framework-v2-cadence.jsonl'
if path.exists():
 assert path.stat().st_size<=1024*1024
 cadence=[json.loads(line) for line in path.read_text().splitlines()]
 rows['durable_publication_high_water_seconds']=max((x['commit_seconds'] for x in cadence),default=0)
 rows['first_durable_cadence']=cadence[:7]
 rows['recent_durable_cadence']=cadence[-3:]
path=root/'packet/phase-timing-main.json'
if path.exists():
 assert path.stat().st_size<=1024*1024
 phase=json.loads(path.read_text());keys=('PPO_forward_backward_step_host_elapsed','durable_checkpoint_publication','outbox_reference_graph_queue','reliable_save_and_full_ACK')
 rows['host_phase_nonadditive']={'wall_seconds':phase['wall_seconds'],'inclusive_seconds':{k:phase['inclusive_seconds_nonadditive'].get(k) for k in keys},'calls':{k:phase['calls'].get(k) for k in keys}}
for name in ('qualification-checks.stdout','qualification-checks.stderr'):
 path=root/'packet'/name
 if path.exists():rows[name]=path.read_text()[-240:]
for name in ('engineering-progress.json','reliable-ACK.json','full-update.json','cold-0.json','cold-1.json','closeout-progress.json'):
 path=work/name
 if path.exists():
  assert path.stat().st_size<=1024*1024
  value=json.loads(path.read_text());rows[name]=value if name!='full-update.json' else {k:value.get(k) for k in ('positive_optimizer_steps','unique_PPO_trained_decisions','decisions','version','minibatch')}
path=root/'packet/watchdog-terminal.json'
if path.exists():rows['watchdog-terminal']=json.loads(path.read_text())
path=root/'packet/watchdog-resource-peak.json'
if path.exists():rows['owned_RSS_peak']=json.loads(path.read_text())
path=root/'unit.stderr'
if path.exists():
 with path.open('rb') as f:
  f.seek(max(0,path.stat().st_size-3000));rows['stderr_tail']=f.read().decode(errors='replace')
print(json.dumps(rows))
'''
def main():
 case=sys.argv[1]
 request=json.loads((ROOT/'reports'/('job-'+case)/'REQUEST.json').read_text(encoding='utf-8'));assert request['case']==case
 started=time.monotonic();stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:6]
 path=ROOT/'reports'/('observation-'+stamp+'.json')
 command=['ssh','-T','-i',r'C:/Users/project_user\.ssh\project_key','-p','22022','-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=10','project_user@192.0.2.1','/usr/bin/python3','-B','-c',shlex.quote(CODE),shlex.quote(case),request['manifest_sha256']]
 try:
  result=subprocess.run(command,capture_output=True,text=True,timeout=30)
  if result.returncode:
   path.write_text(json.dumps({'status':'READ_ONLY_OBSERVATION_FAILED','case':case,'returncode':result.returncode,'stderr':result.stderr[-4000:]},indent=2),encoding='utf-8')
   raise RuntimeError(result.stderr[-1500:])
  value=json.loads(result.stdout);path.write_text(json.dumps(value,indent=2),encoding='utf-8');print(json.dumps(value))
 finally:
  fee={'aggregation_id':'framework-v12-observation-'+stamp,'kind':'CPU','charged_seconds':time.monotonic()-started,'method':'Entire actual bounded read-only SSH support wall; no wait exemption or server writes.','science_credit':0}
  with (ROOT/'reports'/('preparation-observation-'+stamp+'.json')).open('x',encoding='utf-8') as f:json.dump(fee,f,indent=2)
if __name__=='__main__':main()
