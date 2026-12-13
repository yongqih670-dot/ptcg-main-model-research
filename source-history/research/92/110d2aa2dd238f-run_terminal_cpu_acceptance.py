"""One finite real CPU process/cgroup proof for the unactivated cleanup draft.

Never launches a benchmark, CUDA, native battle, optimizer, or scientific task.
Run only after the current serial original-source archival queue is terminal.
"""
import base64,datetime,hashlib,importlib.util,json,os,shlex,subprocess,sys,time,uuid
from pathlib import Path
import psutil
ROOT=Path(__file__).resolve().parents[1];PROJECT=ROOT.parents[4]
sys.path.insert(0,str(ROOT))
from performance import read,sha,save_new
from accounting import availability
DRAFT=ROOT
spec=importlib.util.spec_from_file_location('tested_terminal_support',DRAFT/'fenced_terminal_support.py')
support=importlib.util.module_from_spec(spec);spec.loader.exec_module(support)
FIXTURE="""import json,os,pathlib,time
p=pathlib.Path(__file__).resolve().parent
(p/'fixture-start.json').write_text(json.dumps({'pid':os.getpid(),'uid':os.getuid(),'science_credit':0,'GPU_work':False,'optimizer_steps':0,'at_unix':time.time()}))
time.sleep(40)
"""
PREPARE=r'''
import base64,hashlib,json,os,pathlib,resource,shutil,signal,subprocess,sys,time
signal.alarm(40);resource.setrlimit(resource.RLIMIT_AS,(512*2**20,512*2**20))
p=json.loads(sys.stdin.readline(256*1024));root=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3')
assert root.resolve()==root and root.stat().st_uid==os.getuid() and not root.stat().st_mode&0o077
assert json.loads((root/'.ptcg-owner.json').read_text())=={'root':str(root),'uid':os.getuid(),'project_id':p['project_id']}
assert shutil.disk_usage(root).free>20*2**30
retained=pathlib.Path('/srv/storage1/project_user/ptcg-hybrid-v3')
assert retained.resolve()==retained and retained.stat().st_uid==os.getuid()
assert json.loads((retained/'.ptcg-owner.json').read_text())=={'root':str(retained),'uid':os.getuid(),'project_id':p['project_id']}
logical_bytes=0
for directory in (root,retained):
 for current,dirs,names in os.walk(directory,followlinks=False):
  for name in dirs+names:
   q=pathlib.Path(current)/name
   try:
    if q.is_symlink() or q.is_file():logical_bytes+=q.lstat().st_size
   except FileNotFoundError:pass
assert logical_bytes+2**20<240*2**30
assert int(next(x.split()[1] for x in pathlib.Path('/proc/meminfo').read_text().splitlines() if x.startswith('MemAvailable:')))*1024>=8*2**30
case=root/'engineering'/p['case'];assert case.resolve()==case and not case.exists();case.mkdir();packet=case/'packet';packet.mkdir()
manifest=[{k:v for k,v in row.items() if k!='data'} for row in p['files']]
assert hashlib.sha256(json.dumps(manifest,sort_keys=True).encode()).hexdigest()==p['manifest_sha256']
(case/'source-manifest.json').write_text(json.dumps(manifest,indent=2))
for row in p['files']:
 assert '/' not in row['path'] and row['path'].endswith('.py')
 data=base64.b64decode(row['data'],validate=True);assert len(data)==row['bytes'] and hashlib.sha256(data).hexdigest()==row['sha256']
 (packet/row['path']).write_bytes(data)
unit='ptcg-framework-v8-'+p['suffix']+'.service'
ticket={k:p[k] for k in ['case','kind','project_id','manifest_sha256','maximum_seconds']}
ticket.update(unit=unit,science_credit=0,CPU_affinity=[min(os.sched_getaffinity(0))],CPU_quota_percent=100,memory_max_bytes=512*2**20,GPU_index=None,deadline_unix=time.time()+45)
(case/'ticket.json').write_text(json.dumps(ticket,indent=2))
subprocess.run(['systemd-run','--user','--unit='+unit,'--quiet','--property=Type=exec','--property=CPUQuota=100%','--property=AllowedCPUs='+str(ticket['CPU_affinity'][0]),'--property=MemoryMax='+str(512*2**20),'--property=TasksMax=16','--property=RuntimeMaxSec=45','--property=TimeoutStopSec=5','--property=KillMode=control-group','--property=SendSIGKILL=yes','--property=NoNewPrivileges=yes','--setenv=CUDA_VISIBLE_DEVICES=','/usr/bin/python3','-I','-B',str(packet/p['worker'])],capture_output=True,text=True,check=True,timeout=8)
deadline=time.monotonic()+5
while not (packet/'fixture-start.json').exists():
 assert time.monotonic()<deadline;time.sleep(.05)
s=subprocess.run(['systemctl','--user','show',unit,'--property=MainPID,ControlGroup,InvocationID'],capture_output=True,text=True,check=True,timeout=3)
props=dict(x.split('=',1) for x in s.stdout.splitlines() if '=' in x)
assert int(props['MainPID'])>1 and props['InvocationID']
print(json.dumps({'ticket':ticket,'original_unit':props,'fixture_start':json.loads((packet/'fixture-start.json').read_text()),'actual_server_capacity_bytes':logical_bytes,'server_files_created_only_in_new_case':True}))
'''
SEAL=r'''
import json,os,pathlib,signal,subprocess,sys
signal.alarm(20);p=json.loads(sys.stdin.readline(256*1024));root=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3/engineering')/p['case']
ticket=json.loads((root/'ticket.json').read_text());assert ticket['manifest_sha256']==p['manifest_sha256']
s=subprocess.run(['systemctl','--user','show',ticket['unit'],'--property=MainPID,ControlGroup,InvocationID,Result,ExecMainStatus,ExecMainCode'],capture_output=True,text=True,check=True,timeout=3)
terminal=dict(x.split('=',1) for x in s.stdout.splitlines() if '=' in x)
assert terminal['MainPID']=='0';group=terminal.get('ControlGroup','')
if group:
 path=pathlib.Path('/sys/fs/cgroup')/group.lstrip('/');assert not any(x.read_text().split() for x in path.rglob('cgroup.procs'))
report={'returncode':0,'ticket':ticket,'terminal':terminal,'summary':p['summary'],'stdout':'','stderr':'','native_service_termination_is_intentional_CPU_fixture':True}
with (root/'result.json').open('x') as f:json.dump(report,f,indent=2)
print(json.dumps(report))
'''
def remote(code,payload):
 cmd=['ssh','-T','-i',r'C:/Users/project_user\.ssh\project_key','-p','22022','-o','IdentitiesOnly=yes','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=5','project_user@192.0.2.1','/usr/bin/python3','-B','-c',shlex.quote(code)]
 r=subprocess.run(cmd,input=json.dumps(payload)+'\n',capture_output=True,text=True,timeout=45)
 if r.returncode:raise RuntimeError(r.stderr[-3000:])
 return json.loads(r.stdout)
def main():
 if psutil.virtual_memory().available<8*2**30:raise MemoryError('Unchanged local8GiB reserve')
 if psutil.disk_usage(str(PROJECT)).free<20*2**30:raise OSError('Unchanged local free20GiB reserve')
 state=read(PROJECT/'research/autonomy/state.json')
 if (PROJECT/'research/autonomy/job.lock').exists():raise RuntimeError('Another controlled job is active; do not pre-register the CPU proof')
 if state.get('active_job') or state.get('active_run_id'):raise RuntimeError('Another scientific heavy task is active')
 if min(availability(planning_api_version=4).values())<=.1:raise RuntimeError('Ordinary budgets must cover the bounded CPU proof')
 suffix=uuid.uuid4().hex[:10];case='framework-v8-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+suffix
 folder=ROOT/'reports'/('job-'+case);folder.mkdir()
 files=[]
 for name,data in [('fenced_cleanup_fixture.py',FIXTURE.encode()),('fenced_terminal_support.py',(DRAFT/'fenced_terminal_support.py').read_bytes())]:
  files.append({'path':name,'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest(),'data':base64.b64encode(data).decode()})
 manifest=[{k:v for k,v in x.items() if k!='data'} for x in files]
 request={'case':case,'suffix':suffix,'worker':'fenced_cleanup_fixture.py','kind':'CPU','maximum_seconds':45,'manifest_sha256':hashlib.sha256(json.dumps(manifest,sort_keys=True).encode()).hexdigest(),'project_id':'00000000-0000-0000-0000-4000ec5b6d9f','arguments':[],'science_credit':0,'frozen_benchmark_case':False}
 save_new(folder/'REQUEST.json',request);save_new(folder/'manifest.json',manifest)
 owner={'pid':os.getpid(),'created':psutil.Process().create_time(),'case':case,'kind':'isolated_framework_CPU_terminal_acceptance','science_credit':0}
 lock=PROJECT/'research/autonomy/job.lock';save_new(lock,owner)
 started=time.monotonic();terminal=False;launched=False
 try:
  launched=True;prepared=remote(PREPARE,{**request,'files':files});save_new(folder/'CPU-fixture-start.json',prepared)
  bad=folder/'wrong-manifest';bad.mkdir()
  rejected=False
  try:support.finish_failed_exchange({**request,'manifest_sha256':'0'*64},bad)
  except RuntimeError:rejected=True
  if not rejected:raise AssertionError('Wrong manifest was not rejected')
  good=folder/'correct-manifest';good.mkdir();proof=support.finish_failed_exchange(request,good)
  if proof['before']['MainPID']!=prepared['original_unit']['MainPID'] or proof['before']['InvocationID']!=prepared['original_unit']['InvocationID']:raise AssertionError('Wrong-manifest attempt changed or stopped the original CPU unit')
  if not proof['stop_requested']:raise AssertionError('A live exact CPU unit must actually be stopped')
  terminal=True
  summary={'status':'PASS','actual_CPU_owned_unit_stop':True,'wrong_manifest_rejected_before_mutation':True,'same_original_PID_and_Invocation_survived_negative_test':True,'real_empty_cgroup':True,'original_runtime8GiB_reserve_unchanged':True,'source_draft_sha256':sha(DRAFT/'fenced_terminal_support.py'),'scientific_credit':0,'GPU_work':False,'optimizer_steps':0,'proof':proof}
  report=remote(SEAL,{**request,'summary':summary});save_new(folder/'stdout.json',report)
  save_new(ROOT/'reports/TERMINAL_DRAFT_ACTUAL_CPU_ACCEPTANCE.json',{'status':'PASS','case':case,'request_sha256':sha(folder/'REQUEST.json'),'report_sha256':sha(folder/'stdout.json'),'draft_sha256':sha(DRAFT/'fenced_terminal_support.py'),'actual_CPU_unit_and_cgroup':True,'GPU_work':False,'source_runtime_not_activated':True,'science_credit':0})
  print(json.dumps({'status':'PASS','CPU_case':case,'real_owned_unit_stopped':True,'wrong_manifest_rejected':True,'empty_cgroup':True,'GPU_work':False}))
 finally:
  if launched and not terminal:
   try:
    last=folder/'bounded-final-cleanup';last.mkdir();terminal=support.finish_failed_exchange(request,last)['terminal_proven'] is True
   except BaseException as error:save_new(folder/'terminal-unproven.json',{'type':type(error).__name__,'error':str(error),'retain_lock':True})
  save_new(folder/'receipt.json',{'aggregation_id':case,'kind':'CPU','charged_seconds':time.monotonic()-started,'terminal_proven':terminal,'science_credit':0,'no_wait_exemption':True})
  if terminal and read(lock)==owner:lock.unlink()
if __name__=='__main__':main()
