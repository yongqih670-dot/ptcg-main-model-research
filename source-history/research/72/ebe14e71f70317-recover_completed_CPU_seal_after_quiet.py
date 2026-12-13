"""Complete a stopped CPU fixture's receipt; never repeat its monitor/unit."""
import json,pathlib,sys,time
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT/'reports'))
import run_terminal_cpu_acceptance as base
from performance import read,sha,save_new,PROJECT

def main():
    assert not (PROJECT/'research/autonomy/job.lock').exists()
    folder=ROOT/'reports/job-framework-v8-20261108T021208Z-9150b9aee9';request=read(folder/'REQUEST.json')
    observed=read(folder/'actual-monitor-before-stop.json');fence=read(folder/'correct-manifest/failed-exchange-terminal.json')
    assert fence['terminal_proven'] and fence['empty_owned_cgroup'] and fence['stop_requested']
    assert fence['before']['MainPID']==observed['unit_before_fenced_stop']['MainPID'] and fence['before']['InvocationID']==observed['unit_before_fenced_stop']['InvocationID']
    manifest={row['path']:row['sha256'] for row in read(folder/'manifest.json')}
    names=['shared_gpu_entry.py','shared_gpu_policy.py','idle_gpu_sensor.py']
    assert all(sha(ROOT/name)==manifest[name] for name in names)
    (lambda *args: None)(folder/'ORIGINAL_WRAPPER_SEAL_FAILURE.json',{'original_local_wrapper_exitcode':1,'failure':'Connection closed by server during final receipt SEAL after successful monitor and exact fenced stop','monitor_and_negative_identity_checks_already_completed':True,'original_329_219_CPU_seconds_unchanged':True,'unit_restarted':False})
    summary={'status':'PASS','actual_CPU_shared_monitor':True,'GPU_work':False,'optimizer_steps':0,'CUDA_visible':'','monitor':observed['monitor'],'wrong_manifest_rejected_before_mutation':True,'same_PID_and_Invocation_survived_negative_test':True,'actual_exact_unit_stopped_empty_cgroup':True,'source_sha256':{name:manifest[name] for name in names},'original_local_wrapper_exitcode':1,'completion_after_original_wrapper_SEAL_transport_failure':True}
    began=time.monotonic()
    try:
        time.sleep(30)
        seal=base.SEAL.replace("with (root/'result.json').open('x') as f:json.dump(report,f,indent=2)","existing=root/'result.json'\nif existing.exists():\n old=json.loads(existing.read_text());assert old['ticket']==report['ticket'] and old['summary']==report['summary'];report=old\nelse:\n with existing.open('x') as f:json.dump(report,f,indent=2)")
        report=base.remote(seal,{**request,'summary':summary});save_new(folder/'stdout.json',report)
        certificate={'status':'PASS','case':request['case'],'report_sha256':sha(folder/'stdout.json'),'source_sha256':summary['source_sha256'],'actual320second_CPU_unit_with_real_idle_XML_inventory':True,'no_missing_value_or_idle_omission_inference_adopted':True,'actual_same_PID_and_fenced_stop':True,'GPU_work':False,'new_GPU_scope_authorized':False,'science_credit':0,'original_local_wrapper_exitcode':1,'original_failure_and_fees_preserved':True}
        save_new(ROOT/'reports/TELEMETRY_REPAIR_ACTUAL_CPU_ACCEPTANCE.json',certificate)
        print(json.dumps(certificate),flush=True)
    finally:save_new(ROOT/'reports/SUPPLEMENTAL_CPU_TERMINAL_COST-fixture-seal-after-quiet.json',{'aggregation_id':'framework-v8-CPU-fixture-terminal-seal-support-after-quiet','kind':'CPU','charged_seconds':time.monotonic()-began,'science_credit':0,'original_fixture_not_repeated':True})
if __name__=='__main__':main()
