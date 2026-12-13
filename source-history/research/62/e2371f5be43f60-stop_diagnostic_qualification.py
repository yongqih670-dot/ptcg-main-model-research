"""Interrupt only this pre-freeze disposable B at a committed archive pause."""
import datetime,json,shlex,subprocess,time
from pathlib import Path
ROOT=Path(__file__).resolve().parent;case='framework-v4-20261107T000850Z-9dca7deaf6';started=time.monotonic()
if (ROOT/'PERFORMANCE_PROTOCOL.json').exists():raise ValueError('Never stop/replace a frozen measurement with this helper')
folder=ROOT/'reports'/('job-'+case);request=json.loads((folder/'REQUEST.json').read_text())
if request.get('benchmark_case') is not None or request['worker']!='checkpoint_watchdog.py' or request['arguments']!=['B','candidate','--qualification']:raise ValueError('Only the registered pre-freeze B qualification allowed')
code=r'''
import json,os,pathlib,signal,subprocess,sys,time
case,expected=sys.argv[1:];root=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3/engineering')/case
assert case=='framework-v4-20261107T000850Z-9dca7deaf6' and root.resolve()==root and root.stat().st_uid==os.getuid()
t=json.loads((root/'ticket.json').read_text());unit=t['unit'];inv='e8facf3dc0a34eb79fe2e3b6584eee43'
assert t['case']==case and t['manifest_sha256']==expected and t['science_credit']==0 and unit=='ptcg-framework-v4-9dca7deaf6.service'
def props():
 q=subprocess.run(['systemctl','--user','show',unit,'--property=MainPID,InvocationID,ControlGroup,Result,ExecMainStatus,ExecMainCode'],capture_output=True,text=True,timeout=5,check=True)
 return dict(x.split('=',1) for x in q.stdout.splitlines() if '=' in x)
before=props();assert before['MainPID']=='716200' and before['InvocationID']==inv and before['ControlGroup'].endswith('/'+unit)
work=root/'packet'/case;index=json.loads((work/'recovery-v2.json').read_text());point=max(index['points'],key=lambda x:x['generation']);ack=json.loads((work/'reliable-ACK.json').read_text())
assert ack['run_id']==case and ack['unit']==unit and ack['invocation']==inv and point['generation']>ack['generation'], 'Not in an unacknowledged durable-publication archive pause; no signal sent'
source=json.loads((root/'packet/INPUT_SOURCES.json').read_text())['B']['index']['points'][-1]
assert point['cursor']==source['cursor'] and 171<point['model']['state_revision']<225 and not (work/'full-update.json').exists()
for ref in [point['model']['object'],point['tail'],*point['references']]:
 p=work/ref['path'];assert p.resolve()==p and not p.is_symlink() and p.stat().st_uid==os.getuid() and p.stat().st_size==ref['bytes']
group=pathlib.Path('/sys/fs/cgroup')/pathlib.Path(before['ControlGroup']).relative_to('/');workers=[]
for pid in (group/'cgroup.procs').read_text().split():
 p=pathlib.Path('/proc')/pid
 try:cmd=(p/'cmdline').read_bytes().split(b'\0')
 except FileNotFoundError:continue
 if str(root/'packet/full_worker.py').encode() in cmd and b'--cold' not in cmd:
  assert p.stat().st_uid==os.getuid() and unit in (p/'cgroup').read_text();workers.append(int(pid))
assert len(workers)==1 and props()==before
intent={'case':case,'before':before,'latest_committed_point':point,'last_full_graph_ACK':ack,'owned_worker_pid':workers[0],'reason':'Measured independent publication/transfer peaks were added, causing excessive checkpoint frequency and an unfit remaining qualification envelope. Preserve the fully committed private prefix, fix prospective scheduler and opaque-byte base selection. No science/benchmark replacement.','signal':'SIGINT to exact full_worker only','all_source_files_retained':True,'science_credit':0}
path=root/'diagnostic-stop-intent.json'
with path.open('x') as f:json.dump(intent,f,indent=2);f.flush();os.fsync(f.fileno())
os.kill(workers[0],signal.SIGINT)
deadline=time.monotonic()+25
while True:
 after=props()
 if after['MainPID']=='0' and not after.get('ControlGroup'):break
 if time.monotonic()>=deadline:raise TimeoutError('Owned stop pending; do not issue another signal or clear any lock')
 time.sleep(.2)
assert not group.exists() or not any(x.read_text().split() for x in group.rglob('cgroup.procs'))
out={'case':case,'before':before,'after':after,'latest_generation':point['generation'],'latest_model_revision':point['model']['state_revision'],'preserved_positive_private_steps':point['model']['state_revision']-171,'exact_owned_worker_SIGINT':True,'canonical_cgroup_empty':True,'all_original_bytes_and_old_ticket_retained':True,'science_credit':0}
with (root/'diagnostic-stop-terminal.json').open('x') as f:json.dump(out,f,indent=2)
print(json.dumps(out))
'''
command=['ssh','-T','-i',r'C:/Users/project_user\.ssh\project_key','-p','22022','-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=10','project_user@192.0.2.1','/usr/bin/python3','-B','-c',shlex.quote(code),case,request['manifest_sha256']]
stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')
try:
 result=subprocess.run(command,capture_output=True,text=True,timeout=35)
 record={'at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'returncode':result.returncode,'stdout':result.stdout,'stderr':result.stderr,'original_GPU_cost_receipt_unchanged':True}
 with (folder/('diagnostic-stop-'+stamp+'.json')).open('x') as f:json.dump(record,f,indent=2)
 print(json.dumps(record))
 if result.returncode:raise RuntimeError('No proven completed stop; preserve identity and do not clear lock')
finally:
 with (ROOT/'reports'/('preparation-diagnostic-stop-'+stamp+'.json')).open('x') as f:json.dump({'aggregation_id':'framework-v4-diagnostic-stop-'+stamp,'kind':'CPU','charged_seconds':time.monotonic()-started,'method':'Actual bounded identity/committed-pause verification and SIGINT/empty-cgroup proof of this exact disposable qualification; original GPU case charged separately.','science_credit':0},f,indent=2)
