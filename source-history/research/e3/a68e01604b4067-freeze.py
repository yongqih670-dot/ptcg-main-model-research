from common import *
import ast
def main():
    tests=sorted((R/'reports').glob('SESSION_TESTS-*.json'));assert read(tests[-1])['status']=='PASS'
    for p in R.glob('*.py'):ast.parse(p.read_text(encoding='utf-8'),filename=str(p))
    names=['common.py','session.py','session_server.py','run_serial.py','archive_server.py','archive_protocol.py','accepted_client.py','sink.py']
    save(R/'reports/SOURCE_FREEZE.json',{n:sha(R/n) for n in names})
    save(R/'SERIAL_PROTOCOL.json',{'status':'FROZEN_BEFORE_REAL_SSH','scope_sha256':sha(R/'SCOPE.json'),'source_freeze_sha256':sha(R/'reports/SOURCE_FREEZE.json'),
      'same_authenticated_connection_for':['small_request','small_original','initial62census','missing_only_shards','final62census','normal_session_close'],
      'SSH_attempts_max':3,'backoff_seconds':[30,60],'authenticated_disconnect_does_not_trigger_new_session':True,
      'CPU_total_seconds_max':1800,'single_foreground_authenticated_job_whole_seconds_max':600,'new_GPU_jobs':0,
      'per_request_times_included_once_in_session_fee':True,'original180_and_all_parent_fees_retained':True,'old62byte_SHA_and_identity_manifest_not_relaxed':True})
    charge('source-review',60,'Conservative full serial-session/source/CPU budget/connection-count and all-chain review/freeze allowance')
    print(json.dumps({'status':'SERIAL_SOURCE_FROZEN','CPU_paid':paid(),'protocol_sha256':sha(R/'SERIAL_PROTOCOL.json')}))
if __name__=='__main__':main()
