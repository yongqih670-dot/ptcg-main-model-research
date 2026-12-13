"""Failure stop: local evidence and fees only. NO network or job invocation."""
from common import *
def main():
    assert (R/'reports/STOP_LOSS.json').exists()
    stop=read(R/'reports/STOP_LOSS.json');assert stop['stage']=='new-archive'
    old=read(R/'reports/old-archive/INDEPENDENT_AUDIT.json');gpu=read(R/'reports/GPU_SERVICE_RESULT.json');cpu=read(R/'reports/CPU_SERVICE_RESULT.json')
    assert old['all_local_original_hashes_and_exact_final_census'] and old['files']==37
    assert gpu['returncode']==0 and gpu['final']['MainPID']=='0' and gpu['independently_empty_original_cgroup']
    assert gpu['monitor']['status']==gpu['load']['status']=='PASS' and gpu['load']['actual_load_seconds']>=900
    assert gpu['monitor']['metrics']['coverage']>=.99 and gpu['monitor']['stricter_metrics']['coverage']>=.99
    for n,h in read(R/'reports/FROZEN_SOURCES.json').items():assert sha(R/n)==h
    for n,h in read(R/'SCOPE.json')['bindings'].items():assert sha(P/n)==h
    folders=sorted((R/'reports/new-archive').glob('rpc-*'));passed=[];failed=[];census=None
    for folder in folders:
        if (folder/'result.json').exists():
            result=read(folder/'result.json');assert result['status']=='PASS' and result['native_exitcode']==0;passed.append(str(folder.relative_to(R)))
            if result['census'] is not None:census=result['census']
        else:failed.append(folder)
    assert len(failed)==1 and census is not None
    failure=read(failed[0]/'FAILURE.json');assert failure['ready'] is None and failure['terminal'] is None
    assert (failed[0]/'stderr.txt').read_text(encoding='utf-8').strip()=='Connection closed by 192.0.2.1 port 22022'
    # Missing remote READY/TERMINAL means remote support charge cannot be proved.
    # Retain actual local wall, then reserve the balance of the fixed180s cap.
    number=int(failed[0].name.split('-')[-1]);existing=[p for p in (R/'reports').glob('CPU-archive-new-archive-'+str(number)+'-*.json')]
    assert len(existing)==1;local=read(existing[0])['seconds'];reserve=max(0,180-local)
    save(R/'reports/CPU-unverified-archive-bound-reserve.json',{'kind':'CPU','seconds':reserve,'method':'Conservative unverified remote support reserve to180s whole-job cap; actual local failed transport wall separately preserved. NOT a measured additional CPU execution claim.',
      'actual_local_wall_seconds':local,'whole_archive_budget_ceiling_seconds':180,'remote_READY_or_TERMINAL_received':False,'science_credit':0})
    save(R/'reports/CPU-final-failure-seal.json',{'kind':'CPU','seconds':90,'method':'Conservative final local source/fee/receipts/continuation sealing allowance; no network, archival retry, GPU or other controlled task','science_credit':0})
    components=[]
    for kind in ['CPU','GPU']:
        for p in sorted((R/'reports').glob(kind+'-*.json')):
            value=read(p)
            if 'seconds' in value:components.append({'receipt':str(p.relative_to(R)),'kind':kind,'seconds':value['seconds'],'sha256':sha(p)})
    own={k:sum(r['seconds'] for r in components if r['kind']==k) for k in ['CPU','GPU']};assert own['CPU']<=3000 and own['GPU']<=1200
    assert len([r for r in components if r['kind']=='GPU'])==1
    parent=read(OLD/'reports/FINAL_COST_LEDGER.json');pending={k:parent['cumulative_pending_hours'][k]+own[k]/3600 for k in own}
    policy=read(P/'research/autonomy/policy.json')['budget'];science=read(P/'research/autonomy/state.json')['budget_used']
    remaining={k:(policy[k.lower()+'_job_wall_hours_max']-policy[k.lower()+'_job_wall_hours_reserved_final']-science[k.lower()+'_job_wall_hours']-pending[k])*3600 for k in own};assert min(remaining.values())>=0
    ledger={'status':'SEALED_FAILURE_WITH_UNVERIFIED_SUPPORT_RESERVE','parent_cost_sha256':sha(OLD/'reports/FINAL_COST_LEDGER.json'),
      'this_revision_seconds':own,'components':components,'cumulative_pending_hours':pending,'ordinary_remaining_seconds':remaining,
      'CPU_unverified_support_bound_reserve_seconds':reserve,'measured_local_archive_failure_seconds':local,
      'CPU_charge_includes_90s_final_review_and_full180s_for_unverified_failed_archive_job':True,
      'all_previous_results_failures_and_fees_retained_once':True,'global_policy_and_final8GPU12CPU_reserves_unchanged':True,
      'science_state_unchanged':True,'wait_exemption_seconds':0}
    save(R/'reports/FINAL_COST_LEDGER.json',ledger)
    save(R/'reports/OLD_ORIGINALS_COMPLETED_SUPPLEMENT.json',{'status':'OLD_ALL37_FILES_COMPLETE','raw_bytes':old['raw_bytes'],
      'all_byte_hashes_and_initial_final_census_verified':True,'old_original_failure_and_fees_unchanged':True,
      'independent_old_audit_sha256':sha(R/'reports/old-archive/INDEPENDENT_AUDIT.json'),'originals_evicted':0})
    save(R/'reports/NEW_ORIGINALS_ARCHIVAL_FAILURE.json',{'status':'INCOMPLETE_STOP_NO_RETRY','initial_full_server_hash_census_files':len(census),
      'initial_full_server_hash_census_raw_bytes':sum(r['bytes'] for r in census),'initial_census_native0':True,
      'failure':'SSH closed while sending first shard request; BrokenPipe, noREADY/noTERMINAL. No successful data-export shard or final census.',
      'underlying_SSH_closure_cause':'UNCONFIRMED','full_raw_source_namespace':'Retained at /srv/storage2/project_user/ptcg-hybrid-v3/engineering/'+read(R/'reports/NEW_SOURCE.json')['case'],
      'original_controlled_GPU_native0_and_empty_cgroup':True,'last_readonly_CPU_RPC_terminal':'UNVERIFIED; no remote identity received, fixed170s remote deadline/180s local cap reserved in full.',
      'raw_GPU_XML_independent_local_replay':'NOT_COMPLETED; raw gzip remains on server. Runtime100pct is preserved as a runtime report, not substituted for independent acceptance.',
      'all_local_partial_files_and_control_receipts_preserved':True,'automatic_retries':0})
    save(R/'reports/CONTROL_CHAIN_CONCLUSION.json',{'status':'OVERALL_NOT_ACCEPTED_ARCHIVE_TRANSPORT_FAILURE_GPU_RUNTIME_PASSED',
      'passed':['Old37file full original archive and independent300frame/rawGPU/identity/clock replay, original failure retained.','39actualLinux prechecks completed native0;300idle frames runtime100pct/strict100pct.','One actualGPU load900s/112478kernel iterations, FP32 repeat0 error, native0 and empty cgroup.','Runtime898completequeries,0unknown, maxgap1.025113741s; decoded67077528bytes/physical5915031bytes/recentRAM2091847bytes within admitted limits.'],
      'failed':['Required new-original archive SSH closed before shardREADY. No automatic archival or GPU retry.'],
      'uncompleted':['Complete new original local namespace/finalcensus/independent wholeGPU raw trace replay.','B4 performance15pct gate and formal activation.'],
      'local_report_fix_no_job_rerun':'Old completion report schema corrected by comparing every stronger census field from all3unchanged native0 RPCs. Local test reporter missing stamp import corrected; cost covered in source review. No old controlled operation rerun.',
      'no_further_network_or_compute_after_failure':True,'no_other_user_process_or_system_changes':True})
    runtime=gpu['monitor'];volume=runtime['diagnostic_volume']
    final={'status':'CLOSED_FAILURE_NEW_ARCHIVE_TRANSPORT_GPU_RUNTIME_PASS_NO_RETRY','completed_UTC':datetime.datetime.now(datetime.timezone.utc).isoformat(),'revision':str(R),
      'no_active_GPU_job':True,'GPU_native_exit':0,'GPU_MainPID':0,'owned_GPU_cgroup_empty':True,
      'last_CPU_readonly_RPC_terminal':'UNVERIFIED_NO_READY_NO_TERMINAL; full180s quota conservatively reserved',
      'GPU_attempts':1,'automatic_GPU_retries':0,'automatic_archive_retries':0,
      'old_originals':{'files':37,'raw_bytes':old['raw_bytes'],'all_complete_and_full_hash_verified':True,'old_failed_real_validation_unchanged':True},
      'new_originals':{'initial_full_SHA_census_files':len(census),'initial_full_SHA_census_bytes':sum(r['bytes'] for r in census),'complete_local_namespace':False,'final_census_received':False,'server_originals_retained':True},
      'GPU_runtime_report':{'status':runtime['status'],'load':gpu['load'],'query_count':runtime['query_count'],'metrics':runtime['metrics'],'stricter_metrics':runtime['stricter_metrics'],'diagnostic_volume':volume},
      'independent_new_GPU_raw_replay':'NOT_COMPLETED','Linux_CPU_prechecks':39,'local_wire_plan_checks':3,
      'overall_acceptance':'FAIL_REQUIRED_ARCHIVE_LINK','formal_enablement':False,'B4_15pct_gate':'UNMEASURED','no_B4_science_or_extra_acceptance_started':True,
      'policy_state_science_and_original_paused_Goal_unchanged':True,'all_prior_results_and_fees_retained':True,
      'this_revision_seconds':own,'CPU_unverified_support_bound_reserve_seconds':reserve,'cumulative_pending_hours':pending,'ordinary_remaining_seconds':remaining,
      'scope_sha256':sha(R/'SCOPE.json'),'protocol_sha256':sha(R/'VALIDATION_PROTOCOL.json'),'cost_ledger_sha256':sha(R/'reports/FINAL_COST_LEDGER.json'),
      'new_archival_failure_sha256':sha(R/'reports/NEW_ORIGINALS_ARCHIVAL_FAILURE.json'),'control_conclusion_sha256':sha(R/'reports/CONTROL_CHAIN_CONCLUSION.json'),
      'next':'Scope failure-stopped. No automatic archival retry, acceptance, B4, science or policy increase. Preserve server originals and all local receipts; deliver passed/failed/unverified conclusion.'}
    save(R/'FINAL_ACCEPTANCE.json',final)
    continuation={**final,'acceptance_sha256':sha(R/'FINAL_ACCEPTANCE.json'),'cost_file':str(R/'reports/FINAL_COST_LEDGER.json')}
    save(R/'reports/CURRENT_EXECUTION_CONTINUATION.json',continuation)
    (R.parents[1]/'LATEST_FRAMEWORK_CONTINUATION.json').write_text(json.dumps(continuation,indent=2,ensure_ascii=False),encoding='utf-8')
    print(json.dumps({'status':final['status'],'new_seconds':own,'CPU_unverified_reserve_seconds':reserve,'ordinary_remaining_seconds':remaining,'old_complete_files':37,'new_initial_census_files':len(census),'final_sha256':sha(R/'FINAL_ACCEPTANCE.json')}))
if __name__=='__main__':main()
