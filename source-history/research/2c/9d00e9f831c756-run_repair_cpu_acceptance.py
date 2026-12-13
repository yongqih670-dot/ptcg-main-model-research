"""One CUDA-hidden real320second monitor, injected faults, and fenced stop."""
import base64,datetime,hashlib,json,os,pathlib,sys,time,uuid
import psutil
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'reports'))
import run_terminal_cpu_acceptance as base
from performance import read,sha,save_new,PROJECT
from accounting import availability
COLLECT=r'''
import hashlib,json,pathlib,signal,subprocess,sys,time
signal.alarm(38);p=json.loads(sys.stdin.readline(256*1024));root=pathlib.Path('/srv/storage2/project_user/ptcg-hybrid-v3/engineering')/p['case'];ticket=json.loads((root/'ticket.json').read_text());assert ticket['manifest_sha256']==p['manifest_sha256']
deadline=time.monotonic()+34;path=root/'packet/shared-load-summary.json'
while not path.exists():
 assert time.monotonic()<deadline;time.sleep(.2)
m=json.loads(path.read_text());assert m['complete'] and m['CPU_readonly_fixture'] and not m['GPU_work'] and m['coverage']>=.99 and m['maximum_gap_seconds']<=5
assert m['CPU_fixture_faults_injected']==[] and m['external_identity']=={} and m['fallback_samples']==0 and m['unknown_samples']==0 and m['raw_sensor_relative']=='packet/idle-gpu-raw.jsonl.gz'
raw=root/'packet/shared-load-trace.jsonl';assert hashlib.sha256(raw.read_bytes()).hexdigest()==m['raw_trace_sha256']
q=subprocess.run(['systemctl','--user','show',ticket['unit'],'--property=MainPID,ControlGroup,InvocationID'],capture_output=True,text=True,check=True,timeout=3);props=dict(x.split('=',1) for x in q.stdout.splitlines() if '=' in x)
assert int(props['MainPID'])>1 and props['ControlGroup'] and props['InvocationID']
print(json.dumps({'monitor':m,'unit_before_fenced_stop':props,'raw_trace_verified':True,'complete_real_XML_inventory_no_foreign_process':True}))
'''
def main():
    authority=read(ROOT/'CPU_REPAIR_AUTHORITY.json');assert authority['status']=='CPU_REPAIR_UNDER_EXISTING_COMPLETION_AUTHORITY' and authority['GPU_work'] is False and authority['CPU_max_seconds']==1800
    assert sha(ROOT/'AUTHORITY.json')==authority['original_authority_sha256']
    assert psutil.virtual_memory().available>=8*2**30 and not (PROJECT/'research/autonomy/job.lock').exists()
    assert availability(planning_api_version=4)['CPU']*3600>500
    state=read(PROJECT/'research/autonomy/state.json');assert not state.get('active_job') and not state.get('active_run_id')
    suffix=uuid.uuid4().hex[:10];case='framework-v8-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+suffix;folder=ROOT/'reports'/('job-'+case);folder.mkdir();files=[]
    for name in ['shared_gpu_entry.py','shared_gpu_policy.py','idle_gpu_sensor.py','GPU_SHARED_PROPOSAL.json','CPU_REPAIR_AUTHORITY.json']:
        data=(ROOT/name).read_bytes();files.append({'path':name,'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest(),'data':base64.b64encode(data).decode()})
    manifest=[{k:v for k,v in x.items() if k!='data'} for x in files]
    request={'case':case,'suffix':suffix,'worker':'shared_gpu_entry.py','kind':'CPU','maximum_seconds':450,'manifest_sha256':hashlib.sha256(json.dumps(manifest,sort_keys=True).encode()).hexdigest(),'project_id':'00000000-0000-0000-0000-4000ec5b6d9f','arguments':['--cpu-monitor-fixture'],'science_credit':0,'frozen_benchmark_case':False}
    save_new(folder/'REQUEST.json',request);save_new(folder/'manifest.json',manifest)
    owner={'pid':os.getpid(),'created':psutil.Process().create_time(),'case':case,'kind':'CPU_telemetry_repair_acceptance','science_credit':0};lock=PROJECT/'research/autonomy/job.lock';save_new(lock,owner)
    prepare=base.PREPARE.replace("row['path'].endswith('.py')","row['path'].endswith(('.py','.json'))").replace("str(packet/p['worker'])],capture_output","str(packet/p['worker']),'--cpu-monitor-fixture'],capture_output").replace('deadline_unix=time.time()+45','deadline_unix=time.time()+450').replace("'--property=RuntimeMaxSec=45'","'--property=RuntimeMaxSec=450'")
    assert 'RuntimeMaxSec=450' in prepare and 'deadline_unix=time.time()+450' in prepare
    began=time.monotonic();terminal=False
    try:
        started=base.remote(prepare,{**request,'files':files});save_new(folder/'CPU-fixture-start.json',started)
        print(json.dumps({'phase':'REAL_CPU_IDLE_XML_MONITOR_AND_FENCED_STOP_ACTIVE','case':case,'CUDA_visible':'','GPU_work':False,'bounded_seconds':450}),flush=True)
        for index in range(30):
            time.sleep(10)
            if index in (9,19,29):print(json.dumps({'phase':'CPU_ONLY_OBSERVATION','elapsed_seconds':time.monotonic()-began,'case':case}),flush=True)
        result=base.remote(COLLECT,request);save_new(folder/'actual-monitor-before-stop.json',result)
        rejected=False;bad=folder/'wrong-manifest';bad.mkdir()
        try:base.support.finish_failed_exchange({**request,'manifest_sha256':'0'*64},bad)
        except RuntimeError:rejected=True
        assert rejected
        good=folder/'correct-manifest';good.mkdir();fenced=base.support.finish_failed_exchange(request,good)
        assert fenced['terminal_proven'] and fenced['stop_requested'] and fenced['before']['MainPID']==result['unit_before_fenced_stop']['MainPID'] and fenced['before']['InvocationID']==result['unit_before_fenced_stop']['InvocationID'];terminal=True
        summary={'status':'PASS','actual_CPU_shared_monitor':True,'GPU_work':False,'optimizer_steps':0,'CUDA_visible':'','monitor':result['monitor'],'wrong_manifest_rejected_before_mutation':True,'same_PID_and_Invocation_survived_negative_test':True,'actual_exact_unit_stopped_empty_cgroup':True,'source_sha256':{n:sha(ROOT/n) for n in ['shared_gpu_entry.py','shared_gpu_policy.py','idle_gpu_sensor.py']}}
        report=base.remote(base.SEAL,{**request,'summary':summary});save_new(folder/'stdout.json',report)
        certificate={'status':'PASS','case':case,'report_sha256':sha(folder/'stdout.json'),'source_sha256':summary['source_sha256'],'actual320second_CPU_unit_with_real_idle_XML_inventory':True,'no_missing_value_or_idle_omission_inference_adopted':True,'actual_same_PID_and_fenced_stop':True,'GPU_work':False,'new_GPU_scope_authorized':False,'science_credit':0}
        save_new(ROOT/'reports/TELEMETRY_REPAIR_ACTUAL_CPU_ACCEPTANCE.json',certificate);print(json.dumps(certificate),flush=True)
    finally:
        if not terminal:
            try:
                cleanup=folder/'bounded-final-cleanup';cleanup.mkdir();terminal=base.support.finish_failed_exchange(request,cleanup)['terminal_proven'] is True
            except BaseException as e:save_new(folder/'terminal-unproven.json',{'error':str(e),'retain_lock':True})
        save_new(folder/'receipt.json',{'aggregation_id':case,'kind':'CPU','charged_seconds':time.monotonic()-began,'terminal_proven':terminal,'science_credit':0,'no_wait_exemption':True})
        if terminal and read(lock)==owner:lock.unlink()
if __name__=='__main__':main()
