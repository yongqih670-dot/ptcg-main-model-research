from common import *
def main():
    (R/'reports').mkdir(exist_ok=True)
    parent=read(PARENT/'reports/FINAL_COST_LEDGER.json');policy=read(P/'research/autonomy/policy.json')['budget'];state=read(P/'research/autonomy/state.json')
    remaining=(policy['cpu_job_wall_hours_max']-policy['cpu_job_wall_hours_reserved_final']-state['budget_used']['cpu_job_wall_hours']-parent['cumulative_pending_hours']['CPU'])*3600
    assert remaining>=1800 and state['active_job'] is None and state['active_run_id'] is None
    paths=[P/'research/autonomy/policy.json',P/'research/autonomy/state.json',PARENT/'FINAL_ACCEPTANCE.json',PARENT/'reports/FINAL_COST_LEDGER.json',ORIGINAL/'FINAL_ACCEPTANCE.json',ORIGINAL/'reports/new-archive/rpc-3/result.json',ORIGINAL/'reports/GPU_SERVICE_RESULT.json']
    save(R/'SCOPE.json',{'status':'DIRECT_USER_AUTHORIZED_SERIAL_AUTHENTICATED_CPU_COMPLETION','source_kind':'primary_user_message',
      'direct_user_text':'减少频繁新建连接、串行传输、尽量复用已认证连接，并采用有次数上限的间隔重试。',
      'CPU_seconds_max':1800,'design_tightened_inside_existing_budget':True,'ordinary_CPU_seconds_at_registration':remaining,
      'SSH_authentication_attempts_max':3,'preauth_backoff_seconds':[30,60],'serial_only':True,'one_authenticated_foreground_SSH_process_for_all_requests':True,
      'authenticated_session_whole_seconds_max':600,'preauth_wait_for_HELLO_seconds_max':20,'requests_in_session_max':8,
      'retry_only_confirmed_preauth_refusal_before_command_or_payload':True,'authenticated_disconnect_or_identity_hash_protocol_error_stops':True,
      'new_GPU_or_sampling_or_science_or_B4':0,'original_GPU900seconds_and_CPU300frames_not_repeated':True,
      'no_server_daemon_service_sshd_or_shared_environment_change':True,'all_old_results_costs_and180second_reserve_retained':True,
      'source':read(ORIGINAL/'reports/NEW_SOURCE.json'),'expected_files':62,'expected_raw_bytes':20658023,
      'bindings':{str(p.relative_to(P)):sha(p) for p in paths}})
    for n in ['archive_server.py','archive_protocol.py','accepted_client.py','sink.py']:(R/n).write_bytes((PARENT/n).read_bytes())
    charge('registration',60,'Conservative initial ledger/client capability/source review and bounded serial-session scope registration')
    latest=R.parents[1]/'LATEST_FRAMEWORK_CONTINUATION.json';(R/'reports/PREVIOUS_LATEST.json').write_bytes(latest.read_bytes())
    latest.write_text(json.dumps({'status':'SERIAL_AUTHENTICATED_CPU_ARCHIVE_COMPLETION_ACTIVE','revision':str(R),'CPU_seconds_max':1800,'SSH_attempts_max':3,'backoff_seconds':[30,60],'new_GPU_jobs':0,'no_B4_science_Goal_chat_agent_heartbeat':True},indent=2),encoding='utf-8')
    print(json.dumps({'ordinary_CPU_seconds':remaining,'new_CPU_cap':1800,'SSH_attempts_max':3,'backoff_seconds':[30,60]}))
if __name__=='__main__':main()
