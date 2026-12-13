from common import *
from wrapper import wrap
import ast
def main():
    tests=sorted((R/'reports').glob('LOCAL_TRANSPORT_TESTS-*.json'));assert read(tests[-1])['status']=='PASS'
    assert read(R/'reports/ORIGINAL_RPC_TERMINAL.json')['status']=='OLD_REQUEST_CODE_NOT_RUNNING'
    for p in R.glob('*.py'):ast.parse(p.read_text(encoding='utf-8'),filename=str(p))
    ast.parse(wrap((R/'archive_server.py').read_text(encoding='utf-8'),'compile-only',time.time()+60))
    names=['common.py','client.py','transport.py','wrapper.py','archive_server.py','sink.py','archive_protocol.py','accepted_client.py']
    save(R/'reports/SOURCE_FREEZE.json',{n:sha(R/n) for n in names})
    save(R/'CPU_COMPLETION_PROTOCOL.json',{'status':'FROZEN_CPU_ONLY_NO_GPU_REPLAY','scope_sha256':sha(R/'SCOPE.json'),
      'source_sha256':sha(R/'reports/SOURCE_FREEZE.json'),'manifest_source':read(R/'SCOPE.json')['source'],
      'original_initial_census_sha256':sha(OLD/'reports/new-archive/rpc-3/result.json'),'expected_files':62,'expected_raw_bytes':20658023,
      'CPU_total_seconds':1800,'final_CPU_allowance_reserved_seconds':120,'single_job_limit_seconds':600,'actual_roles_seconds':{'probe':60,'small_original':90,'census':120,'shard':300},
      'connections_max':10,'extra_connections_max':2,'per_incomplete_request_recovery_max':1,'recovery_requires_actual_exact_failed_wrapper_absence':True,
      'only_explicit_255_connectionclosed_or_reset_transport_failure_is_retryable':True,'identity_hash_protocol_budget_failure_not_retryable':True,
      'sequence':['originalCPUterminal_actual_proc_verified','local_real_child_checks','small_request','small_original','unchanged_initial62census','missing_content_hash_objects','exact_final62census','independent898rawframe_replay','append_originalV18_completion_supplement_and_all_fees'],
      'old180s_no_refund':True,'new_GPU_or_sampler_or_science_jobs':0,'no_new_services_or_system_changes':True})
    charge('source-review',60,'Conservative consolidated transport/source/protocol review, compile check and freeze; failed first local test run remains separately charged')
    print(json.dumps({'status':'CPU_SOURCE_FROZEN','CPU_paid':paid(),'protocol_sha256':sha(R/'CPU_COMPLETION_PROTOCOL.json')}))
if __name__=='__main__':main()
