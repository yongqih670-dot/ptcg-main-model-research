"""Read-only terminal reconciliation; never clears an unproven/foreign lock."""
import base64,datetime,hashlib,json,shlex,subprocess,time
from pathlib import Path
import psutil
ROOT=Path(__file__).resolve().parent;PROJECT=ROOT.parents[4]
owner=json.loads((PROJECT/'research/autonomy/job.lock').read_text());case=owner['case']
if not case.startswith('framework-v10-'):raise ValueError('Not this independent task lock')
try:alive=psutil.Process(owner['pid']).create_time()==owner['created']
except psutil.NoSuchProcess:alive=False
if alive:raise ValueError('Original owned local controller is still live')
folder=ROOT/'reports'/('job-'+case);request=json.loads((folder/'REQUEST.json').read_text(encoding='utf-8'))
code='''
import base64,hashlib,json,pathlib,subprocess,sys
case=sys.argv[1];suffix=sys.argv[2];expected=sys.argv[3]
root=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3/engineering')/case
assert root.resolve()==root and case.startswith('framework-v10-')
ticket=json.loads((root/'ticket.json').read_text());assert ticket['case']==case and ticket['manifest_sha256']==expected and ticket['unit']=='ptcg-framework-v10-'+suffix+'.service'
s=subprocess.run(['systemctl','--user','show',ticket['unit'],'--property=MainPID,ControlGroup,Result,ExecMainStatus,ExecMainCode,InvocationID'],capture_output=True,text=True,timeout=5,check=True)
properties=dict(x.split('=',1) for x in s.stdout.splitlines() if '=' in x)
assert properties['MainPID']=='0' and not properties.get('ControlGroup'), 'Owned remote unit is not proven terminal; do not clear lock'
files={}
for name in ['ticket.json','result.json','unit.stderr','packet/watchdog-failure.json','packet/watchdog-terminal.json','packet/watchdog-resource-peak.json','packet/'+case+'/recovery-v2.json','packet/'+case+'/engineering-progress.json','packet/'+case+'/full-update.json','packet/'+case+'/TR17-real-input-parity.json','packet/'+case+'/cold-0.json','packet/'+case+'/cold-1.json']:
 p=root/name
 if p.exists():
  assert p.stat().st_size<=4*2**20
  data=p.read_bytes();files[name]={'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest(),'base64':base64.b64encode(data).decode()}
print(json.dumps({'ticket':ticket,'terminal':properties,'files':files,'server_files_written':0}))
'''
command=['ssh','-T','-i',r'C:/Users/project_user\.ssh\project_key','-p','22022','-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=10','project_user@192.0.2.1','/usr/bin/python3','-B','-c',shlex.quote(code),case,request['suffix'],request['manifest_sha256']]
started=time.monotonic();result=subprocess.run(command,capture_output=True,text=True,timeout=30)
number=1
while (folder/f'terminal-reconciliation-{number:03d}').exists():number+=1
out=folder/f'terminal-reconciliation-{number:03d}';out.mkdir();(out/'stderr.txt').write_text(result.stderr,encoding='utf-8')
if result.returncode:raise RuntimeError(result.stderr[-2000:])
report=json.loads(result.stdout)
for name,ref in report['files'].items():
 data=base64.b64decode(ref['base64'],validate=True)
 if len(data)!=ref['bytes'] or hashlib.sha256(data).hexdigest()!=ref['sha256']:raise ValueError('Recovered original terminal bytes differ')
 path=out/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
if 'result.json' in report['files']:
 raw=base64.b64decode(report['files']['result.json']['base64']);parsed=json.loads(raw)
else:
 parsed={'ticket':report['ticket'],'terminal':report['terminal'],'returncode':1,'reconciler_outcome_not_original_local_exit_code':True,'original_local_exit_unknown':True,'summary':{}}
with (folder/'terminal-report.json').open('x',encoding='utf-8') as f:json.dump(parsed,f,indent=2)
record={'at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'complete':True,'terminal_proven':True,'original_local_owner_dead':True,'original_owner':owner,'terminal':report['terminal'],'original_result_recovered':'result.json' in report['files'],'whole_support_seconds':time.monotonic()-started,'original_cost_receipt_unchanged':True,'server_files_written':0}
with (out/'receipt.json').open('x',encoding='utf-8') as f:json.dump(record,f,indent=2)
current=json.loads((PROJECT/'research/autonomy/job.lock').read_text())
if current!=owner:raise ValueError('Owned lock identity changed during reconciliation')
(PROJECT/'research/autonomy/job.lock').unlink()
print(json.dumps({'case':case,'terminal':report['terminal'],'original_result':parsed.get('returncode'),'watchdog_failure':json.loads((out/'packet/watchdog-failure.json').read_text()) if (out/'packet/watchdog-failure.json').exists() else None,'only_owned_lock_released':True}))
