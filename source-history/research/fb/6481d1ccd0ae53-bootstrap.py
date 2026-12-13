from common import *
import ast
def main():
    (R/'reports').mkdir(exist_ok=True)
    parent=read(OLD/'reports/FINAL_COST_LEDGER.json');policy=read(P/'research/autonomy/policy.json')['budget'];state=read(P/'research/autonomy/state.json')
    available=(policy['cpu_job_wall_hours_max']-policy['cpu_job_wall_hours_reserved_final']-state['budget_used']['cpu_job_wall_hours']-parent['cumulative_pending_hours']['CPU'])*3600
    assert available>=1800 and state['active_job'] is None and state['active_run_id'] is None
    paths=[P/'research/autonomy/policy.json',P/'research/autonomy/state.json',OLD/'FINAL_ACCEPTANCE.json',OLD/'reports/FINAL_COST_LEDGER.json',OLD/'reports/new-archive/rpc-3/result.json',OLD/'reports/new-archive/rpc-4/request.json',OLD/'VALIDATION_PROTOCOL.json']
    save(R/'SCOPE.json',{'status':'NEW_BOUNDED_CPU_ONLY_COMPLETION','source_kind':'app_delegated_user_instruction','source_chat':'00000000-0000-0000-0000-71defd97d195',
      'relayed_direct_human_text':'指导主对话推进','authorized_context':'V18 SSH diagnosis, missing original transfer and independent audit only; no GPU/B4/science rerun. Preserve closed failures/fees.',
      'source_readback':'ephemeral threads do not support thread/turns/list; relay is recorded as relay, not fabricated primary numeric approval',
      'CPU_seconds_max':1800,'number_is_tightened_design_not_verbatim_human_limit':True,'ordinary_CPU_available_at_registration_seconds':available,
      'CPU_job_whole_seconds_max':600,'connections_max':10,'one_recovery_per_incomplete_request':1,'additional_connection_recoveries_phase_max':2,
      'identity_hash_or_terminal_ambiguity_not_retryable':True,'new_GPU_jobs':0,'new_sampler_or_PPO_jobs':0,'no_new_service_system_sshd_or_shared_environment_changes':True,
      'source':read(OLD/'reports/NEW_SOURCE.json'),'expected_files':62,'expected_raw_bytes':20658023,
      'original_unverified_RPC180s_charge_not_refunded':True,'final_reserves_unchanged':True,'old_GPU_terminal_evidence_reused_no_GPU_query':True,
      'bindings':{str(p.relative_to(P)):sha(p) for p in paths}})
    charge('registration',60,'Conservative initial authority/source/ledger/transport review and bounded CPU scope registration')
    # Exact bounded child runner already exercised with actual local children.
    source=(OLD/'window_sensor.py').read_text(encoding='utf-8');tree=ast.parse(source);node=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='run_query')
    runner='import hashlib,subprocess,threading,time\nREAP_RESERVE=.25\nFINISH_RESERVE=.35\nOUT_LIMIT=256*1024\nERR_LIMIT=8192\n'+ast.get_source_segment(source,node)+'\n'
    (R/'bounded_capture.py').write_text(runner,encoding='utf-8')
    for name in ['accepted_client.py','archive_protocol.py']:(R/name).write_bytes((OLD/name).read_bytes())
    latest=R.parents[1]/'LATEST_FRAMEWORK_CONTINUATION.json';(R/'reports/PREVIOUS_LATEST.json').write_bytes(latest.read_bytes())
    latest.write_text(json.dumps({'status':'BOUNDED_CPU_TERMINAL_AND_ARCHIVE_COMPLETION_ACTIVE','revision':str(R),'CPU_seconds_max':1800,'source_case':read(R/'SCOPE.json')['source']['case'],'new_GPU_jobs':0,'no_new_B4_science_Goal_chat_agent_heartbeat':True,'parent_cost_sha256':sha(OLD/'reports/FINAL_COST_LEDGER.json')},indent=2),encoding='utf-8')
    print(json.dumps({'ordinary_CPU_seconds':available,'new_CPU_cap_seconds':1800,'scope_sha256':sha(R/'SCOPE.json')}))
if __name__=='__main__':main()
