"""Bounded read-only observation of this revision's exact owned job."""
import datetime,json,shlex,subprocess,sys,time,uuid
from pathlib import Path
ROOT=Path(__file__).resolve().parent
CODE=r'''
import json,os,pathlib,resource,signal,subprocess,sys,time
signal.alarm(20);resource.setrlimit(resource.RLIMIT_AS,(128*2**20,128*2**20))
os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
case=sys.argv[1];assert case.startswith('framework-v4-') and '/' not in case and '\\' not in case
root=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3/engineering')/case
assert root.resolve()==root and root.stat().st_uid==os.getuid()
ticket=json.loads((root/'ticket.json').read_text());assert ticket['case']==case and ticket['science_credit']==0
p=subprocess.run(['systemctl','--user','show',ticket['unit'],'--property=MainPID,InvocationID,ControlGroup,ActiveState,Result'],capture_output=True,text=True,timeout=5)
rows={'case':case,'unit':ticket['unit'],'properties':dict(x.split('=',1) for x in p.stdout.splitlines() if '=' in x),'systemctl_returncode':p.returncode,'deadline_seconds_left':ticket['deadline_unix']-time.time()}
work=root/'packet'/case
for name in ('engineering-progress.json','reliable-ACK.json','full-update.json','cold-0.json','cold-1.json','closeout-progress.json'):
 path=work/name
 if path.exists():
  assert path.stat().st_size<=1024*1024
  value=json.loads(path.read_text());rows[name]=value if name!='full-update.json' else {k:value.get(k) for k in ('positive_optimizer_steps','successful_first_epoch_unique','version','actual_batch_sizes')}
path=root/'packet/watchdog-terminal.json'
if path.exists():rows['watchdog-terminal']=json.loads(path.read_text())
path=root/'unit.stderr'
if path.exists():
 with path.open('rb') as f:
  f.seek(max(0,path.stat().st_size-3000));rows['stderr_tail']=f.read().decode(errors='replace')
print(json.dumps(rows))
'''
def main():
 case=sys.argv[1]
 started=time.monotonic();stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:6]
 path=ROOT/'reports'/('observation-'+stamp+'.json')
 command=['ssh','-T','-i',r'C:/Users/project_user\.ssh\project_key','-p','22022','-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=10','project_user@192.0.2.1','/usr/bin/python3','-B','-c',shlex.quote(CODE),shlex.quote(case)]
 try:
  result=subprocess.run(command,capture_output=True,text=True,timeout=30)
  if result.returncode:raise RuntimeError(result.stderr[-1500:])
  value=json.loads(result.stdout);path.write_text(json.dumps(value,indent=2),encoding='utf-8');print(json.dumps(value))
 finally:
  fee={'aggregation_id':'framework-v4-observation-'+stamp,'kind':'CPU','charged_seconds':time.monotonic()-started,'method':'Entire actual bounded read-only SSH support wall; no wait exemption or server writes.','science_credit':0}
  with (ROOT/'reports'/('preparation-observation-'+stamp+'.json')).open('x',encoding='utf-8') as f:json.dump(fee,f,indent=2)
if __name__=='__main__':main()
