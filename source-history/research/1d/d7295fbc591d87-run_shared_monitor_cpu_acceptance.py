"""Actual same-unit pmon reader with a CUDA-hidden12second CPU child."""
import base64,datetime,hashlib,json,os,pathlib,sys,time,uuid
import psutil
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'reports'))
import run_terminal_cpu_acceptance as base
from performance import read,sha,save_new,PROJECT
from shared_gpu_policy import require_authorization
COLLECT=r'''
import json,pathlib,signal,subprocess,sys,time,hashlib
signal.alarm(35);p=json.loads(sys.stdin.readline(256*1024));root=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3/engineering')/p['case'];ticket=json.loads((root/'ticket.json').read_text());assert ticket['manifest_sha256']==p['manifest_sha256']
deadline=time.monotonic()+30
while True:
 q=subprocess.run(['systemctl','--user','show',ticket['unit'],'--property=MainPID,ControlGroup,Result,ExecMainStatus,InvocationID'],capture_output=True,text=True,check=True,timeout=3)
 terminal=dict(x.split('=',1) for x in q.stdout.splitlines() if '=' in x)
 if terminal.get('MainPID')=='0' and (root/'packet/shared-load-summary.json').exists():break
 assert time.monotonic()<deadline;time.sleep(.2)
assert not terminal.get('ControlGroup')
m=json.loads((root/'packet/shared-load-summary.json').read_text());assert m['complete'] and m['CPU_readonly_fixture'] and m['GPU_work'] is False and m['coverage']==1 and m['samples']>=12 and m['maximum_gap_seconds']<=5
raw=root/'packet/shared-load-trace.jsonl';assert hashlib.sha256(raw.read_bytes()).hexdigest()==m['raw_trace_sha256']
summary={'status':'PASS','actual_CPU_shared_monitor':True,'GPU_work':False,'optimizer_steps':0,'CUDA_visible':'','monitor':m}
report={'returncode':0,'ticket':ticket,'terminal':terminal,'summary':summary,'stdout':'','stderr':''}
with (root/'result.json').open('x') as f:json.dump(report,f,indent=2)
print(json.dumps(report))
'''
def main():
    require_authorization(ROOT)
    assert psutil.virtual_memory().available>=8*2**30 and not (PROJECT/'research/autonomy/job.lock').exists()
    state=read(PROJECT/'research/autonomy/state.json');assert not state.get('active_job') and not state.get('active_run_id')
    suffix=uuid.uuid4().hex[:10];case='framework-v6-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+suffix
    folder=ROOT/'reports'/('job-'+case);folder.mkdir();files=[]
    for name in ['shared_gpu_entry.py','shared_gpu_policy.py','GPU_SHARED_PROPOSAL.json','GPU_SHARED_AUTHORITY.json']:
        data=(ROOT/name).read_bytes();files.append({'path':name,'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest(),'data':base64.b64encode(data).decode()})
    manifest=[{k:v for k,v in x.items() if k!='data'} for x in files]
    request={'case':case,'suffix':suffix,'worker':'shared_gpu_entry.py','kind':'CPU','maximum_seconds':45,'manifest_sha256':hashlib.sha256(json.dumps(manifest,sort_keys=True).encode()).hexdigest(),'project_id':'00000000-0000-0000-0000-4000ec5b6d9f','arguments':['--cpu-monitor-fixture'],'science_credit':0,'frozen_benchmark_case':False}
    save_new(folder/'REQUEST.json',request);save_new(folder/'manifest.json',manifest)
    owner={'pid':os.getpid(),'created':psutil.Process().create_time(),'case':case,'kind':'isolated_framework_CPU_monitor_acceptance','science_credit':0};lock=PROJECT/'research/autonomy/job.lock';save_new(lock,owner)
    prepare=base.PREPARE.replace("row['path'].endswith('.py')","row['path'].endswith(('.py','.json'))").replace("str(packet/p['worker'])],capture_output", "str(packet/p['worker']),'--cpu-monitor-fixture'],capture_output")
    assert prepare!=base.PREPARE and "--cpu-monitor-fixture'],capture_output" in prepare
    began=time.monotonic();terminal=False
    try:
        started=base.remote(prepare,{**request,'files':files});save_new(folder/'CPU-fixture-start.json',started)
        report=base.remote(COLLECT,request);save_new(folder/'stdout.json',report);terminal=True
        certificate={'status':'PASS','case':case,'request_sha256':sha(folder/'REQUEST.json'),'report_sha256':sha(folder/'stdout.json'),'monitor_source_sha256':sha(ROOT/'shared_gpu_entry.py'),'policy_source_sha256':sha(ROOT/'shared_gpu_policy.py'),'actual_same_unit_reader_and_CPU_child':True,'GPU_work':False,'scientific_credit':0}
        save_new(ROOT/'reports/SHARED_MONITOR_ACTUAL_CPU_ACCEPTANCE.json',certificate);print(json.dumps(certificate),flush=True)
    finally:
        if not terminal:
            try:
                cleanup=folder/'bounded-final-cleanup';cleanup.mkdir();terminal=base.support.finish_failed_exchange(request,cleanup)['terminal_proven'] is True
            except BaseException as e:save_new(folder/'terminal-unproven.json',{'error':str(e),'retain_lock':True})
        save_new(folder/'receipt.json',{'aggregation_id':case,'kind':'CPU','charged_seconds':time.monotonic()-began,'terminal_proven':terminal,'science_credit':0,'no_wait_exemption':True})
        if terminal and read(lock)==owner:lock.unlink()
if __name__=='__main__':main()
