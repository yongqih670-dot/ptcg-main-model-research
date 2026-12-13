"""Stop only the exact orphaned failed B unit after binding its real identity."""
import base64,datetime,json,shlex,subprocess,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from performance import read,sha,save_new
case='framework-v4-20261107T110435Z-b23916aa5f';folder=ROOT/'reports'/('job-'+case)
request=read(folder/'REQUEST.json');started=time.monotonic()
code=r'''
import json,os,pathlib,resource,signal,subprocess,sys,time
signal.alarm(45);resource.setrlimit(resource.RLIMIT_AS,(128*2**20,128*2**20));os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
case,expected=sys.argv[1:];assert case=='framework-v4-20261107T110435Z-b23916aa5f'
root=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3');assert root.resolve()==root and root.stat().st_uid==os.getuid()
assert json.loads((root/'.ptcg-owner.json').read_text())=={'root':str(root),'uid':os.getuid(),'project_id':'00000000-0000-0000-0000-4000ec5b6d9f'}
source=root/'engineering'/case;assert source.resolve()==source and source.stat().st_uid==os.getuid()
ticket=json.loads((source/'ticket.json').read_text());unit=ticket['unit'];assert ticket['case']==case and ticket['manifest_sha256']==expected and unit=='ptcg-framework-v4-b23916aa5f.service' and ticket['science_credit']==0
def props():
 r=subprocess.run(['systemctl','--user','show',unit,'--property=MainPID,InvocationID,ControlGroup,ActiveState,Result,ExecMainStatus,ExecMainCode'],capture_output=True,text=True,timeout=5,check=True)
 return dict(line.split('=',1) for line in r.stdout.splitlines() if '=' in line)
before=props()
if before['MainPID']!='0':
 assert before['MainPID']=='1943010' and before['InvocationID']=='a3dc562dfb0a449185c5bd5803375c58' and before['ControlGroup'].endswith('/'+unit)
 pid=pathlib.Path('/proc')/before['MainPID'];assert unit in (pid/'cgroup').read_text() and pid.stat().st_uid==os.getuid()
 group=pathlib.Path('/sys/fs/cgroup')/before['ControlGroup'].lstrip('/');assert group.resolve()==group
 for item in group.rglob('cgroup.procs'):
  for value in item.read_text().split():assert unit in (pathlib.Path('/proc')/value/'cgroup').read_text()
 stopped=subprocess.run(['systemctl','--user','stop',unit],capture_output=True,text=True,timeout=20)
else:stopped=None
after=props();assert after['MainPID']=='0' and not after.get('ControlGroup')
canonical=pathlib.Path('/sys/fs/cgroup/user.slice/user-1005.slice/research@example.invalid/app.slice')/unit
assert not canonical.exists() or not any(item.read_text().split() for item in canonical.rglob('cgroup.procs'))
work=source/'packet'/case
print(json.dumps({'case':case,'ticket':ticket,'before':before,'after':after,'stop_returncode':stopped.returncode if stopped else None,'stop_stderr':stopped.stderr if stopped else None,'only_exact_owned_unit_stopped':True,'cgroup_empty':True,'work_top_files':[p.name for p in work.iterdir() if p.is_file()],'original_server_result_exists':(source/'result.json').exists(),'server_data_files_written_or_removed':0,'science_credit':0,'terminal_observed_unix':time.time()}))
'''
save_new(folder/'ORPHAN_STOP_REQUEST.json',{'at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'case':case,'request_manifest_sha256':request['manifest_sha256'],'reason':'Original local8GiB protection failed and finite measurement executor stopped; preserve all original artifacts and stop exact owned leftover unit. No retry or replacement frozen measurement.','remote_code_sha256':__import__('hashlib').sha256(code.encode()).hexdigest(),'expected_invocation':'a3dc562dfb0a449185c5bd5803375c58','expected_MainPID':'1943010'})
command=['ssh','-T','-i',r'C:/Users/project_user\.ssh\project_key','-p','22022','-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=10','project_user@192.0.2.1','/usr/bin/python3','-B','-c',shlex.quote('import base64;exec(base64.b64decode('+repr(base64.b64encode(code.encode()).decode())+'))'),case,request['manifest_sha256']]
try:
    result=subprocess.run(command,capture_output=True,text=True,timeout=55)
    with (folder/'ORPHAN_STOP.stdout').open('x',encoding='utf-8') as stream:stream.write(result.stdout)
    with (folder/'ORPHAN_STOP.stderr').open('x',encoding='utf-8') as stream:stream.write(result.stderr)
    if result.returncode:raise RuntimeError(result.stderr[-3000:])
    proof=json.loads(result.stdout);save_new(folder/'ORPHAN_STOP_TERMINAL_PROOF.json',proof);print(json.dumps(proof))
finally:
    save_new(ROOT/'reports/preparation-frozen-B-owned-terminal-stop.json',{'aggregation_id':'framework-v4-frozen-B-owned-terminal-stop','kind':'CPU','charged_seconds':time.monotonic()-started,'method':'Actual finite identity-bound terminal verification and cooperative stop of only the orphaned failed B unit; original fees unchanged, GPU tail accounting is separate.','science_credit':0})
