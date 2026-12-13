"""Read-only original terminal timing audit; append expenses, never rewrite tickets."""
import datetime,hashlib,json,shlex,subprocess,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from performance import read,sha,save_new

case='framework-v4-20261107T110435Z-b23916aa5f'
folder=ROOT/'reports'/('job-'+case)
request=read(folder/'REQUEST.json')
code=r'''
import datetime,hashlib,json,pathlib,resource,signal,subprocess,sys,time
resource.setrlimit(resource.RLIMIT_AS,(512*2**20,512*2**20));signal.alarm(20)
root=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3/engineering')/sys.argv[1]
ticket=json.loads((root/'ticket.json').read_text())
assert ticket['case']==sys.argv[1] and ticket['manifest_sha256']==sys.argv[2]
assert ticket['unit']=='ptcg-framework-v4-b23916aa5f.service'
props='MainPID,ControlGroup,Result,ExecMainStatus,ExecMainCode,InvocationID,ExecMainStartTimestamp,ExecMainExitTimestamp,InactiveEnterTimestamp,ExecMainStartTimestampMonotonic,ExecMainExitTimestampMonotonic,InactiveEnterTimestampMonotonic'
s=subprocess.run(['systemctl','--user','show',ticket['unit'],'--property='+props],capture_output=True,text=True,check=True,timeout=5)
p=dict(x.split('=',1) for x in s.stdout.splitlines() if '=' in x)
assert p['MainPID']=='0' and not p.get('ControlGroup')
result=root/'result.json';data=result.read_bytes()
print(json.dumps({'observed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'server_time_unix':time.time(),'terminal':p,'ticket_sha256':hashlib.sha256((root/'ticket.json').read_bytes()).hexdigest(),'result_sha256':hashlib.sha256(data).hexdigest(),'result_mtime_unix':result.stat().st_mtime,'result':json.loads(data),'server_files_written':0}))
'''
cmd=['ssh','-T','-i',r'C:/Users/project_user\.ssh\project_key','-p','22022','-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=10','project_user@192.0.2.1','/usr/bin/python3','-B','-c',shlex.quote(code),case,request['manifest_sha256']]
started=time.monotonic()
try:
 result=subprocess.run(cmd,capture_output=True,text=True,timeout=30,check=True)
 audit=json.loads(result.stdout)
 audit['local_observed_at']=datetime.datetime.now(datetime.timezone.utc).isoformat()
 save_new(ROOT/'reports/FAILED_FIXED_B_ORIGINAL_TERMINAL_TIMING.json',audit)
 receipt=read(folder/'receipt.json');remote=audit['result']
 assert audit['result_sha256']==sha(folder/'terminal-reconciliation-001/result.json')
 service_start=remote['ticket']['deadline_unix']-remote['ticket']['maximum_seconds']
 remote_end=service_start+remote['wall_seconds']
 # Original binding permits ten seconds of host-clock difference. Charge it
 # conservatively instead of treating it as an exemption.
 actual_bound=max(remote_end,audit['result_mtime_unix'])+10
 total_bound=max(receipt['charged_seconds'],actual_bound-request['case_started_unix'])
 supplement=max(0,total_bound-receipt['charged_seconds'])
 save_new(ROOT/'reports/SUPPLEMENTAL_GPU_EXIT_COST.json',{
  'aggregation_id':'framework-v4-frozen-B-original-exit-tail','kind':'GPU',
  'case':case,'charged_seconds':supplement,'original_charged_seconds':receipt['charged_seconds'],
  'conservative_total_case_seconds':total_bound,'original_receipt_sha256':sha(folder/'receipt.json'),
  'original_receipt_unchanged':True,'original_remote_result_sha256':audit['result_sha256'],
  'remote_result_end_estimate_unix':remote_end,'original_result_mtime_unix':audit['result_mtime_unix'],
  'original_case_start_unix':request['case_started_unix'],'clock_binding_conservatism_seconds':10,
  'terminal_timing_proof_sha256':sha(ROOT/'reports/FAILED_FIXED_B_ORIGINAL_TERMINAL_TIMING.json'),
  'method':'Append positive remote-end minus original whole-case local debit. Bound terminal by original result mtime and add10s original clock tolerance; zero wait exemption.',
  'science_credit':0,'wait_exemption_seconds':0})
 print(json.dumps({'terminal':audit['terminal'],'original_GPU_seconds':receipt['charged_seconds'],'supplemental_GPU_seconds':supplement,'conservative_total_GPU_seconds':total_bound}))
finally:
 save_new(ROOT/'reports/preparation-frozen-B-original-exit-audit.json',{
  'aggregation_id':'framework-v4-frozen-B-original-exit-audit','kind':'CPU',
  'charged_seconds':time.monotonic()-started,'method':'Actual bounded read-only original service timing and append-only fee audit.','science_credit':0})
