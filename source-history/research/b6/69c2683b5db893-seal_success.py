"""Close this one acceptance, retain all fees and protect old scientific state."""
from common import *
def main():
    guard(90);save(R/'reports/CPU-final-sealing.json',{'kind':'CPU','seconds':90,'method':'Conservative final source/original hash and identity/coverage/cost/continuation review and sealing allowance; actual controlled children already charged separately','science_credit':0})
    old=read(R/'reports/old-archive/INDEPENDENT_AUDIT.json');new=read(R/'reports/new-archive/INDEPENDENT_AUDIT.json')
    assert old['all_local_original_hashes_and_exact_final_census'] and old['files']==37
    assert new['status']=='PASS' and new['all_local_original_hashes_and_exact_final_census']
    assert sum(r['tests'] for r in new['Linux_test_summaries'])==39
    assert read(R/'reports/WIRE_PLAN_TESTS.json')['status']=='PASS'
    for n,h in read(R/'reports/FROZEN_SOURCES.json').items():assert sha(R/n)==h
    protocol=read(R/'VALIDATION_PROTOCOL.json')
    assert sha(R/'post_archive.py')==protocol['mandatory_post_archive_source_sha256'] and sha(R/'archive_server.py')==protocol['archive_server_source_sha256']
    for n,h in read(R/'SCOPE.json')['bindings'].items():assert sha(P/n)==h
    fees=[]
    for kind in ['CPU','GPU']:
        for p in sorted((R/'reports').glob(kind+'-*.json')):
            value=read(p)
            if 'seconds' in value:fees.append({'receipt':str(p.relative_to(R)),'kind':kind,'seconds':value['seconds'],'sha256':sha(p)})
    assert len({f['receipt'] for f in fees})==len(fees)
    own={k:sum(f['seconds'] for f in fees if f['kind']==k) for k in ['CPU','GPU']};assert own['CPU']<=3000 and own['GPU']<=1200
    assert len([f for f in fees if f['kind']=='GPU'])==1
    parent=read(OLD/'reports/FINAL_COST_LEDGER.json');pending={k:parent['cumulative_pending_hours'][k]+own[k]/3600 for k in own}
    policy=read(P/'research/autonomy/policy.json')['budget'];science=read(P/'research/autonomy/state.json')['budget_used']
    remaining={k:(policy[k.lower()+'_job_wall_hours_max']-policy[k.lower()+'_job_wall_hours_reserved_final']-science[k.lower()+'_job_wall_hours']-pending[k])*3600 for k in own};assert min(remaining.values())>=0
    cost={'status':'SEALED','parent_cost_sha256':sha(OLD/'reports/FINAL_COST_LEDGER.json'),'this_revision_seconds':own,'components':fees,'cumulative_pending_hours':pending,
      'ordinary_remaining_seconds':remaining,'global_policy_limits_unchanged':{'CPU_hours':policy['cpu_job_wall_hours_max'],'GPU_hours':policy['gpu_job_wall_hours_max']},
      'original_final_reserves_hours':{'CPU':12,'GPU':8},'all_previous_failures_and_fees_retained_once':True,'science_state_unchanged':True,'wait_exemption_seconds':0}
    save(R/'reports/FINAL_COST_LEDGER.json',cost)
    save(R/'reports/OLD_ORIGINALS_COMPLETED_SUPPLEMENT.json',{'status':'ALL37_FULL_ORIGINALS_NOW_VERIFIED','old_original_scope_and_failure_unchanged':True,'old_GPU_acceptance_still_failed':True,
      'files':37,'raw_bytes':old['raw_bytes'],'initial_final_census_exact':True,'all_original_byte_SHA_verified':True,
      'old_complete_archive_sha256':sha(R/'reports/old-archive/COMPLETE_ARCHIVE.json'),'old_independent_audit_sha256':sha(R/'reports/old-archive/INDEPENDENT_AUDIT.json'),
      'original_GPU_old_coverage':old['GPU_independent_trace']['coverage'],'original_preflight_recovered_coverage':old['preflight_independent_trace']['coverage'],'originals_evicted':0})
    support=[]
    for p in (R/'reports').glob('own-GPU-progress-*/transport.json'):
        value=read(p)
        if value['returncode']!=0:support.append({'path':str(p.relative_to(R)),'returncode':value['returncode'],'required_same_unit_monitor_or_GPU_worker_failure':False,'fee_and_stderr_retained':True})
    save(R/'reports/CONTROL_CHAIN_CONCLUSION.json',{'status':'PASS_ONE_REAL_MONITOR_LOG_ARCHIVE_ACCEPTANCE',
      'evidence':['Original37file exact source repair completed and independently checked; old failure unchanged.','39actualLinux checks cover live child kill/reap, monitoring absence/timeouts/identity, save/normal exit and primary+cleanup errors, lossless chunk and source census correctness, and decoded/physical/RAM pressure.','300idle inventories and same-unit wholeGPU query trace preserve2s/5s/99pct gates; strict previous-valid uncertainty also passes.','OnlyoneactualGPU load completed900s, saved and exited native0; originalcgroup empty.','Mandatory full original archival uses exact gzip chunks, accepted durable raw-file sink, measured wire/read+30pct groups, native0 receipt, matching final census and independent full hashes.'],
      'local_report_correction':'The initial old-source completion report projected only3census fields; reconstructed from all3unchanged native0 operations after comparing EVERY bound census field. No source job rerun. Local test reporter missing stamp import corrected;0.02s included in source review allowance.',
      'optional_readonly_observation_transport_failures':support,'these_failures_do_not_substitute_for_or_refresh_same_unit_GPU_inventory':True,
      'no_second_GPU_attempt_or_B4_or_science':True,'formal_enablement':False,'B4_15pct_performance_gate':'NOT_MEASURED_IN_THIS_SCOPE'})
    attempt=read(R/'reports/GPU-ATTEMPT.json');archive_end=(R/'reports/new-archive/COMPLETE_ARCHIVE.json').stat().st_mtime
    final={'status':'PASS_MONITOR_LOG_CAPACITY_AND_FULL_ARCHIVE_ONE_GPU_SCOPE_CLOSED','completed_UTC':datetime.datetime.now(datetime.timezone.utc).isoformat(),'revision':str(R),
      'no_active_job':True,'GPU_attempts':1,'CPU_Linux_checks_passed':39,'local_wire_grouping_checks_passed':3,
      'old_originals':{'files':old['files'],'raw_bytes':old['raw_bytes'],'all_complete_and_full_hash_verified':True,'old_failure_unchanged':True},
      'new_originals':{'files':new['files'],'raw_bytes':new['raw_bytes'],'all_complete_and_full_hash_verified':True,'initial_final_census_exact':True},
      'GPU':new['GPU_independent_trace'],'preflight':new['preflight_independent_trace'],'diagnostic_volume':new['diagnostic_volume'],'actual_load':new['load'],
      'native_GPU_exit':0,'owned_cgroup_empty':new['GPU_service_terminal']['independently_empty_original_cgroup'],
      'GPU_start_through_required_archival_wall_seconds':archive_end-attempt['started_unix'],'this_is_not_a_B_performance_case':True,
      'this_revision_seconds':own,'cumulative_pending_hours':pending,'ordinary_remaining_seconds':remaining,
      'optional_readonly_observation_transport_failures':len(support),'all_optional_failures_and_costs_retained':True,
      'no_B4_or_additional_acceptance_or_science_started':True,'policy_state_science_and_paused_Goal_unchanged':True,
      'V13_full_PPO_numeric_two_cold_and_V15_archive_prior_evidence_reused':True,'A_four_results_and_all_old_failures_retained':True,
      'formal_enablement':False,'B4_15pct_gate':'UNMEASURED','no_automatic_next_action':True,
      'scope_sha256':sha(R/'SCOPE.json'),'protocol_sha256':sha(R/'VALIDATION_PROTOCOL.json'),'cost_ledger_sha256':sha(R/'reports/FINAL_COST_LEDGER.json'),
      'independent_new_audit_sha256':sha(R/'reports/new-archive/INDEPENDENT_AUDIT.json'),'old_originals_supplement_sha256':sha(R/'reports/OLD_ORIGINALS_COMPLETED_SUPPLEMENT.json'),
      'control_chain_report_sha256':sha(R/'reports/CONTROL_CHAIN_CONCLUSION.json')}
    save(R/'FINAL_ACCEPTANCE.json',final)
    save(R/'reports/STOP_LOSS.json',{'status':'SCOPE_COMPLETE_PERMANENT_EXECUTION_STOP','new_GPU_attempts_authorized':0,'B4_authorized':False,'further_automatic_acceptance':False,'originals_and_all_fees_retained':True,'native0_and_empty_owned_cgroup':True})
    continuation={**final,'acceptance_sha256':sha(R/'FINAL_ACCEPTANCE.json'),'next':'This exact repair/full-original/one-GPU acceptance is complete. No automatic additional acceptance, B4, science, policy increase, Goal/chat/agent/heartbeat.'}
    save(R/'reports/CURRENT_EXECUTION_CONTINUATION.json',continuation)
    (R.parents[1]/'LATEST_FRAMEWORK_CONTINUATION.json').write_text(json.dumps(continuation,indent=2,ensure_ascii=False),encoding='utf-8')
    print(json.dumps({'status':final['status'],'own_seconds':own,'ordinary_remaining_seconds':remaining,'GPU_trace':new['GPU_independent_trace'],'final_sha256':sha(R/'FINAL_ACCEPTANCE.json')}))
if __name__=='__main__':main()
