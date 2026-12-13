"""Local-only closure of this bounded CPU task; no network, refund or GPU work."""
from common import *
def main():
    assert (R/'reports/STOP.json').exists()
    original=read(R/'reports/ORIGINAL_RPC_TERMINAL.json');assert original['status']=='OLD_REQUEST_CODE_NOT_RUNNING'
    transports=list((R/'reports').glob('conn-*/TRANSPORT.json'));assert len(transports)==1
    t=read(transports[0]);assert t['returncode']==255 and 'Exceeded MaxStartups' in t['stderr']
    assert t['request_pipe_bytes_written']==0 and t['HELLO'] is None and not t['SSH_debug_stage']['authenticated'] and not t['SSH_debug_stage']['command_sent']
    guards=list((R/'reports').glob('conn-*/TERMINAL_CHECK.json'));assert len(guards)==1 and read(guards[0])['returncode']==255
    # Keep both actual support wall and its unverified full30s safety ceiling.
    local=sum(read(p)['seconds'] for p in (R/'reports').glob('CPU-recovery-identity-*.json'));extra=max(0,30-local)
    assert paid()+extra+90<=1800
    charge('unverified-recovery-bound',extra,'Conservative balance to30s for the connection-failed read-only recovery identity check; no refund to old180s or this scope receipts',actual_local_recovery_wall_seconds=local)
    charge('final-local-seal',90,'Conservative final local missing-object hashes, evidence/cost/continuation review and sealing; no further server connection')
    from client import index_sources,reference
    index=index_sources();rows=reference();available=[];missing=[]
    for row in rows:
        if row['sha256'] in index:
            proof=index[row['sha256']];assert sha(proof['source'])==row['sha256'] and pathlib.Path(proof['source']).stat().st_size==row['bytes']
            available.append({**row,'verified_local_original':proof['source']})
        else:missing.append(row)
    assert len(rows)==62 and sum(r['bytes'] for r in rows)==20658023
    save(R/'reports/MISSING_ORIGINALS.json',{'status':'INCOMPLETE_ORIGINAL_MANIFEST_BASED_LOCAL_INVENTORY','source':read(R/'SCOPE.json')['source'],
      'frozen_manifest_files':len(rows),'frozen_manifest_raw_bytes':sum(r['bytes'] for r in rows),'available_files':len(available),'available_raw_bytes':sum(r['bytes'] for r in available),
      'missing_files':len(missing),'missing_raw_bytes':sum(r['bytes'] for r in missing),'available':available,'missing':missing,
      'new_original_bytes_transferred_in_this_scope':0,'current_server_full_census_not_repeated':True,'server_originals_not_modified_or_deleted':True,
      'partial_objects_not_adopted':True})
    tests=sorted((R/'reports').glob('LOCAL_TRANSPORT_TESTS-*.json'));assert read(tests[-1])['status']=='PASS'
    save(R/'reports/SSH_STAGE_DIAGNOSIS.json',{'status':'BLOCKED_SSH_PRE_AUTH_MAXSTARTUPS','confirmed_facts':{
      'TCP_connection_established':t['SSH_debug_stage']['connection_established'],'server_banner':'Exceeded MaxStartups','authentication_completed':False,
      'remote_command_sent':False,'protocol_HELLO_received':False,'stdin_request_pipe_bytes_sent':0,'native_SSH_exitcode':255,
      'recovery_identity_check_SSH_exitcode':255,'original_unknown_CPU_request_currently_running':False},
      'interpretation':'The actual attempt was refused during SSH identification/key exchange before authentication/command startup. The archive request was not sent. This does not implicate CUDA, original bytes or archive decompression.',
      'not_claimed':['No attribution to another user or driver.','No claim that new server HELLO/archive path was validated live.','No original180s fee refund.'],
      'local_fix':'Wait for exact nonce/UID/source-hash HELLO before sending any request; validate full request byte count/SHA ACK; preserve writeBrokenPipe before generic EOF and retain cleanup failures. Ten actual-child checks passed; initial two fixture failures and costs retained.',
      'why_stopped':'The required recovery identity check itself was connection-closed. The frozen gate cannot be reported as passed or bypassed. No further reconnect/archive/GPU attempt.',
      'transport_evidence_sha256':sha(transports[0]),'original_request_proc_evidence_sha256':sha(R/'reports/ORIGINAL_RPC_TERMINAL.json')})
    components=[]
    for p in sorted((R/'reports').glob('CPU-*.json')):
        v=read(p)
        if 'seconds' in v:components.append({'receipt':str(p.relative_to(R)),'seconds':v['seconds'],'sha256':sha(p)})
    own=sum(v['seconds'] for v in components);assert own<=1800
    parent=read(OLD/'reports/FINAL_COST_LEDGER.json');pending={'CPU':parent['cumulative_pending_hours']['CPU']+own/3600,'GPU':parent['cumulative_pending_hours']['GPU']}
    policy=read(P/'research/autonomy/policy.json')['budget'];science=read(P/'research/autonomy/state.json')['budget_used']
    remaining={k:(policy[k.lower()+'_job_wall_hours_max']-policy[k.lower()+'_job_wall_hours_reserved_final']-science[k.lower()+'_job_wall_hours']-pending[k])*3600 for k in ['CPU','GPU']};assert min(remaining.values())>=0
    cost={'status':'SEALED_BOUNDED_CPU_CONNECTION_BLOCK','parent_cost_sha256':sha(OLD/'reports/FINAL_COST_LEDGER.json'),'this_revision_seconds':{'CPU':own,'GPU':0},'components':components,
      'cumulative_pending_hours':pending,'ordinary_remaining_seconds':remaining,'old180second_unverified_support_charge_preserved':True,'original_GPU909_563s_not_recharged':True,
      'this_scope_contains60second_failed_probe_upper_reserve_and30second_failed_identity_upper_reserve':True,
      'global_policy_and_final8GPU12CPU_reserves_unchanged':True,'no_budget_expansion_or_counter_reset':True,'all_old_and_new_failures_and_fees_retained_once':True}
    save(R/'reports/FINAL_COST_LEDGER.json',cost)
    for n,h in read(R/'SCOPE.json')['bindings'].items():assert sha(P/n)==h
    for n,h in read(R/'reports/SOURCE_FREEZE.json').items():assert sha(R/n)==h
    final={'status':'BLOCKED_SSH_PRE_AUTH_MAXSTARTUPS_CPU_SCOPE_STOPPED','completed_UTC':datetime.datetime.now(datetime.timezone.utc).isoformat(),'revision':str(R),
      'original_CPU_request_status':original['status'],'original_exitcode_remains_unknown':True,'original180second_fee_not_returned':True,
      'local_transport_checks_passed':10,'new_GPU_jobs_or_queries':0,'new_sampler_PPO_or_science_jobs':0,'new_services_or_system_changes':0,
      'real_small_request_status':'REFUSED_PREAUTH_REQUEST_BYTES0','real_small_original_transfer':'NOT_STARTED','independent898frame_replay':'NOT_COMPLETED',
      'source_original_V18_GPU_native0_MainPID0_emptycgroup_evidence_reused':True,
      'available_original_files':len(available),'missing_original_files':len(missing),'missing_original_bytes':sum(r['bytes'] for r in missing),
      'original_source_files':62,'full_archive_complete':False,'server_originals_retained':True,
      'registered_connections':len(list((R/'reports').glob('connection-*.json'))),'extra_recovery_connections_used':sum(read(p).get('extra_connection',False) for p in (R/'reports').glob('connection-*.json')),
      'this_revision_seconds':{'CPU':own,'GPU':0},'cumulative_pending_hours':pending,'ordinary_remaining_seconds':remaining,
      'failure_reason':'Service returned Exceeded MaxStartups at identification/key exchange before authentication; no remote archive command/request sent. Recovery gate connection also closed.',
      'next':'Stop this bounded scope. Requires restored SSH admission to perform only missing original transfer and independent replay. Do not rerun GPU/CPU300sampling/B4/science, change sshd, enlarge budgets or automatically reconnect.',
      'formal_enablement':False,'B4_15pct_gate':'UNMEASURED','original_policy_science_state_Goal_unchanged':True,
      'cost_ledger_sha256':sha(R/'reports/FINAL_COST_LEDGER.json'),'missing_inventory_sha256':sha(R/'reports/MISSING_ORIGINALS.json'),'SSH_diagnosis_sha256':sha(R/'reports/SSH_STAGE_DIAGNOSIS.json')}
    save(R/'FINAL_ACCEPTANCE.json',final);continuation={**final,'acceptance_sha256':sha(R/'FINAL_ACCEPTANCE.json'),'cost_file':str(R/'reports/FINAL_COST_LEDGER.json')}
    save(R/'reports/CURRENT_EXECUTION_CONTINUATION.json',continuation)
    (R.parents[1]/'LATEST_FRAMEWORK_CONTINUATION.json').write_text(json.dumps(continuation,indent=2,ensure_ascii=False),encoding='utf-8')
    print(json.dumps({'status':final['status'],'CPU_seconds':own,'new_GPU_seconds':0,'available_files':len(available),'missing_files':len(missing),'missing_bytes':final['missing_original_bytes'],'ordinary_remaining_seconds':remaining,'final_sha256':sha(R/'FINAL_ACCEPTANCE.json')}))
if __name__=='__main__':main()
