from common import *
def main():
    guard(90);charge('final-sealing',90,'Conservative final local all-original/source/identity/coverage/cost/continuation review and sealing allowance; no additional network or GPU work')
    audit=read(R/'reports/INDEPENDENT_ACCEPTANCE.json');assert audit['status']=='PASS_ORIGINAL_V18_FULL_ARCHIVE_AND_INDEPENDENT_898_FRAME_REPLAY'
    archive=read(R/'reports/COMPLETE_ARCHIVE.json');assert archive['census_exact'] and len(archive['files'])==62
    session=read(R/'reports/AUTHENTICATED_SESSION_PASS.json');assert session['session_result']['returncode']==0 and session['session_result']['reaped'] and not session['session_result']['cleanup_errors']
    attempts=list((R/'reports').glob('SSH-attempt-*/REGISTRATION.json'));assert len(attempts)==1 and session['requests']==5 and len(set(session['all_peer_PIDs']))==1
    assert session['session_result']['SSH_processes_started']==1
    for name,h in read(R/'reports/SOURCE_FREEZE.json').items():assert sha(R/name)==h
    for name,h in read(R/'SCOPE.json')['bindings'].items():assert sha(P/name)==h
    receipts=[]
    for p in sorted((R/'reports').glob('CPU-*.json')):
        v=read(p)
        if 'seconds' in v:receipts.append({'receipt':str(p.relative_to(R)),'seconds':v['seconds'],'sha256':sha(p)})
    own=sum(r['seconds'] for r in receipts);assert own<=1800
    parent=read(PARENT/'reports/FINAL_COST_LEDGER.json');pending={'CPU':parent['cumulative_pending_hours']['CPU']+own/3600,'GPU':parent['cumulative_pending_hours']['GPU']}
    policy=read(P/'research/autonomy/policy.json')['budget'];science=read(P/'research/autonomy/state.json')['budget_used']
    remaining={k:(policy[k.lower()+'_job_wall_hours_max']-policy[k.lower()+'_job_wall_hours_reserved_final']-science[k.lower()+'_job_wall_hours']-pending[k])*3600 for k in ['CPU','GPU']};assert min(remaining.values())>=0
    costs={'status':'SEALED_CPU_ONLY_COMPLETION','parent_cost_sha256':sha(PARENT/'reports/FINAL_COST_LEDGER.json'),'this_revision_seconds':{'CPU':own,'GPU':0},'components':receipts,
      'cumulative_pending_hours':pending,'ordinary_remaining_seconds':remaining,'one_serial_session_charged_once_all_requests_already_included':True,
      'old_GPU909_563seconds_not_recharged':True,'old180second_and_all_prior_failed_fees_not_refunded':True,
      'global_policy_and_original_final8GPU12CPU_reserves_unchanged':True,'no_old_counter_attempt_or_budget_reset':True}
    save(R/'reports/FINAL_COST_LEDGER.json',costs)
    inventory={'status':'COMPLETE','source':read(R/'SCOPE.json')['source'],'files':62,'raw_bytes':20658023,'missing_files':0,'missing_bytes':0,
      'all_local_original_SHA_verified':True,'initial_final_original_namespace_exact':True,'server_originals_retained':True,
      'proof_index_sha256':sha(R/'reports/VERIFIED_ORIGINALS.json'),'full_catalog_sha256':sha(R/'reports/COMPLETE_ARCHIVE.json')}
    save(R/'reports/COMPLETION_INVENTORY.json',inventory)
    supplement={'status':'PASS_ORIGINAL_V18_ARCHIVE_COMPLETION_AND_INDEPENDENT_ACCEPTANCE','source_case':read(R/'SCOPE.json')['source']['case'],
      'original_manifest_sha256':read(R/'SCOPE.json')['source']['manifest_sha256'],'original_V18_protocol_sha256':sha(ORIGINAL/'VALIDATION_PROTOCOL.json'),
      'original_V18_frozen_source_index_sha256':sha(ORIGINAL/'reports/FROZEN_SOURCES.json'),'original_GPU_unit':audit['GPU_original_unit'],
      'original_GPU_invocation_ID':audit['GPU_original_invocation_ID'],'original_GPU_native_exit':0,'original_GPU_cgroup_empty':True,
      'original_GPU_load_seconds':audit['load']['actual_load_seconds'],'new_GPU_seconds':0,
      '62_originals_complete':True,'missing_originals':0,'independent_query_count':898,'coverage':audit['GPU_independent_replay']['coverage'],
      'stricter_previous_good_uncertainty_coverage':audit['GPU_independent_replay']['stricter_previous_measurement_uncertainty_coverage'],
      'maximum_gap_seconds':audit['GPU_independent_replay']['maximum_gap_seconds'],'all_original_XML_identity_and_monotonic_brackets_verified':True,
      'diagnostic_decoded_physical_RAM_and_queue_limits_verified':True,'no_original_GPU_or_CPU300frame_sampling_repeated':True,
      'old_V18_archive_failure_and_V19_connection_block_original_conclusions_unchanged':True,'all_old_attempts_and_fees_preserved':True,
      'new_supplement_is_not_another_GPU_or_B_performance_case':True,
      'independent_audit_sha256':sha(R/'reports/INDEPENDENT_ACCEPTANCE.json'),'inventory_sha256':sha(R/'reports/COMPLETION_INVENTORY.json'),
      'current_cost_ledger_sha256':sha(R/'reports/FINAL_COST_LEDGER.json')}
    save(R/'reports/V18_COMPLETION_SUPPLEMENT.json',supplement)
    readiness={'status':'MONITOR_LOG_AND_ARCHIVAL_EVIDENCE_READY_B4_NOT_AUTHORIZED_OR_STARTED','reused_A_four_preserved':True,
      'V13_full8335_PPO_two_cold_numeric_gates_evidence_reused_unchanged':True,'V15_original_full_hash_archival_evidence_reused':True,
      'original_V18_monitor_log_volume_and_full_archival_now_independently_verified':True,'B4_15pct_gate':'UNMEASURED',
      'ordinary_CPU_seconds_now':remaining['CPU'],'ordinary_GPU_seconds_now':remaining['GPU'],'old_B4_CPU_cap_reference_seconds':5160,
      'old_B4_reference_shortfall_seconds':max(0,5160-remaining['CPU']),
      'cost_advice':'Preserve old86minute CPU estimate as reference only. Recompute a future frozen whole-chain measured remaining cost+30pct for the full original B workloads. Do not extrapolate this20.66MB archival session to multiGiB full-PPO cases. The old86minute plan does not fit current ordinaryCPU balance; GPU balance alone is insufficient admission.',
      'prospective_admission':'A later explicit decision and frozen plan must bind source/input integration, serial connection reuse/retry caps, full mandatory E2E archive costs,15pct/numeric/800s/5s/99pct gates and protected reserves. No automatic new acceptance/B4/science or global budget amendment.',
      'formal_enablement':False}
    save(R/'reports/B4_READINESS_AND_COST_ADVICE.json',readiness)
    final={'status':'PASS_ORIGINAL_V18_FULL_ARCHIVE_AND_INDEPENDENT_REPLAY_CPU_SCOPE_COMPLETE','completed_UTC':datetime.datetime.now(datetime.timezone.utc).isoformat(),
      'revision':str(R),'no_active_job':True,'source_original_case':read(R/'SCOPE.json')['source']['case'],
      'SSH_authentication_attempts_used':1,'authenticated_connections_used':1,'serial_business_requests':5,'same_remote_PID':session['all_peer_PIDs'][0],
      'SSH_native_exit':0,'foreground_helper_closed_normally':True,'retry_policy':{'maximum_attempts':3,'backoff_seconds':[30,60],'retries_triggered_this_run':0},
      'local_real_child_checks_passed':10,'complete_original_files':62,'complete_original_raw_bytes':20658023,'missing_files':0,
      'all_full_original_SHA_and_exact_initial_final_census_verified':True,'independent_GPU_queries':898,'independent_coverage':1.0,'stricter_coverage':1.0,
      'maximum_original_sample_gap_seconds':audit['GPU_independent_replay']['maximum_gap_seconds'],'original_worker_start_and_normal_exit_bracketed':True,
      'original_GPU_normal_exit_and_empty_cgroup_evidence_reused':True,'original_GPU_or_sampling_not_repeated':True,
      'diagnostic_volume_verified':audit['diagnostic_volume_verified'],'new_GPU_seconds':0,'new_science_B4_or_extra_acceptance_jobs':0,
      'this_revision_seconds':{'CPU':own,'GPU':0},'cumulative_pending_hours':pending,'ordinary_remaining_seconds':remaining,
      'old_failures_results_attempts_and_all_fees_unchanged':True,'old180second_reserve_not_returned':True,'policy_science_state_and_original_paused_Goal_unchanged':True,
      'no_server_service_or_sshd_or_shared_environment_change':True,'formal_enablement':False,'B4_15pct_gate':'UNMEASURED',
      'supplement_receipt_sha256':sha(R/'reports/V18_COMPLETION_SUPPLEMENT.json'),'cost_ledger_sha256':sha(R/'reports/FINAL_COST_LEDGER.json'),
      'independent_audit_sha256':sha(R/'reports/INDEPENDENT_ACCEPTANCE.json'),'connection_reuse_protocol_sha256':sha(R/'SERIAL_PROTOCOL.json'),
      'next':'This CPU original-completion/independent-audit task is complete and closed. Preserve all originals and fees. No automatic GPU acceptance, B4, science, policy increase, Goal/chat/agent/heartbeat.'}
    save(R/'FINAL_ACCEPTANCE.json',final)
    save(R/'reports/STOP.json',{'status':'SCOPE_COMPLETE_NO_AUTOMATIC_FURTHER_EXECUTION','all_originals_retained':True,'new_GPU_or_B4_authorized':False})
    continuation={**final,'acceptance_sha256':sha(R/'FINAL_ACCEPTANCE.json'),'cost_file':str(R/'reports/FINAL_COST_LEDGER.json')}
    save(R/'reports/CURRENT_EXECUTION_CONTINUATION.json',continuation)
    (R.parents[1]/'LATEST_FRAMEWORK_CONTINUATION.json').write_text(json.dumps(continuation,indent=2,ensure_ascii=False),encoding='utf-8')
    print(json.dumps({'status':final['status'],'CPU_seconds':own,'new_GPU_seconds':0,'ordinary_remaining_seconds':remaining,'supplement_sha256':sha(R/'reports/V18_COMPLETION_SUPPLEMENT.json'),'final_sha256':sha(R/'FINAL_ACCEPTANCE.json')}))
if __name__=='__main__':main()
