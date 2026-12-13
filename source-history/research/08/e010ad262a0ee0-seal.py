"""Final bounded local sealing; honest partial results, inherited fees once."""
import ast,hashlib,json,pathlib,time,datetime
R=pathlib.Path(__file__).resolve().parent;P=R.parents[4];V=R.parent/'v16_20261108_B4_forward';C=R/'forward_candidate'
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,v):
    with p.open('x',encoding='utf-8') as f:json.dump(v,f,indent=2,ensure_ascii=False)
def main():
    scope=read(R/'SCOPE.json')
    for name,h in scope['bindings'].items():assert sha(P/name)==h
    frozen=read(R/'reports/FROZEN_SOURCES.json')
    for n,h in frozen.items():assert sha(R/n)==h
    audit=read(R/'reports/INDEPENDENT_ACCEPTANCE.json');assert audit['no_active_job'] and audit['all_GPU_attempts']==1
    assert audit['original_GPU_terminal']['final']['MainPID']=='0' and audit['original_GPU_terminal']['independently_empty_original_cgroup']
    assert audit['status']=='FAIL_REAL_DIAGNOSTIC_CAPACITY_STOP_AND_LOCAL_ARCHIVE_INCOMPLETE'
    # Both error handling and numerical/identity/query/clock logic are unchanged
    # in the unactivated storage candidate; verify the claimed AST equality anew.
    def bodies(p):return {n.name:ast.dump(n,include_attributes=False) for n in ast.parse(p.read_text(encoding='utf-8')).body if isinstance(n,(ast.FunctionDef,ast.ClassDef))}
    before=bodies(R/'window_sensor.py');after=bodies(C/'window_sensor.py')
    for name in ['run_query','capture','metrics','CaptureFailure']:assert before[name]==after[name]
    tests=read(next((C/'reports').glob('CPU-fault-injection-*.json')));storage=read(next((C/'reports').glob('CPU-storage-tests-*.json')))
    assert tests['status']==storage['status']=='PASS' and tests['tests']==20 and storage['tests']==7
    save(R/'reports/CPU-final-sealing.json',{'kind':'CPU','seconds':90,'method':'Conservative allowance covers final local hashes, incomplete early audit invocation0.21s, AST/source/fee/continuation checks and review; no further network or task execution','science_credit':0})
    components=[]
    for folder in [R/'reports',C/'reports']:
        for path in sorted(folder.glob('CPU-*.json')):
            value=read(path)
            if 'seconds' not in value:continue
            assert value.get('kind','CPU')=='CPU'
            components.append({'id':str(path.relative_to(R)),'kind':'CPU','seconds':value['seconds'],'sha256':sha(path)})
    for path in (R/'reports').glob('GPU-GPU-*.json'):
        value=read(path);components.append({'id':str(path.relative_to(R)),'kind':'GPU','seconds':value['seconds'],'sha256':sha(path)})
    assert len({r['id'] for r in components})==len(components)
    new={k:sum(r['seconds'] for r in components if r['kind']==k) for k in ['CPU','GPU']}
    assert new['CPU']<=1800 and new['GPU']<=1200
    parent=read(V/'reports/FINAL_COST_LEDGER.json');pending={k:parent['cumulative_pending_hours'][k]+new[k]/3600 for k in new}
    policy=read(P/'research/autonomy/policy.json');state=read(P/'research/autonomy/state.json')
    ordinary={k:(policy['budget'][k.lower()+'_job_wall_hours_max']-policy['budget'][k.lower()+'_job_wall_hours_reserved_final']-state['budget_used'][k.lower()+'_job_wall_hours']-pending[k])*3600 for k in new}
    assert min(ordinary.values())>=0
    ledger={'status':'SEALED','parent_cost_sha256':sha(V/'reports/FINAL_COST_LEDGER.json'),'this_revision_seconds':new,'components':components,
      'cumulative_pending_hours':pending,'ordinary_remaining_seconds':ordinary,
      'global_CPU_cap_hours':policy['budget']['cpu_job_wall_hours_max'],'global_GPU_cap_hours':policy['budget']['gpu_job_wall_hours_max'],
      'final_reserves_hours':{'CPU':12,'GPU':8},'all_historical_fees_retained_once':True,'science_state_unchanged':True,
      'GPU_fee_includes_SSH_startup_and_exit':True,'CPU_fee_includes_failed_Windows_probe_failed_test_failed_archive_and_all_support':True,'wait_exemption_seconds':0}
    save(R/'reports/FINAL_COST_LEDGER.json',ledger)
    save(R/'reports/STOP_LOSS.json',{'status':'PERMANENT_SCOPE_CLOSED_REAL_GPU_FAILED_NO_RETRY','no_second_GPU_or_B4_or_science':True,'original_GPU_attempts':1,
      'native_GPU_service_exit':1,'owned_service_MainPID':0,'owned_cgroup_empty':True,
      'archive':'Partial complete objects only; full raw originals retained on server. One forensic compressed attempt connection-closed. No further automatic network/archive attempt.',
      'allowable_further_work':'No execution in this closed component scope. A later explicit decision is required for any new real validation or B4; do not reuse unused limits.'})
    save(R/'reports/CONTROL_REVIEW.json',{'primary_V16_failure':'Required2second query timeout with missing failure diagnostics; host/driver/scheduler cause unknown.',
      'fixed_component_behavior':'Every successful/timeout/nonzero query records bounded output, monotonic clocks, native child kill/reap and parse/birth results. At most one fresh resampling inside previous measurement original5second deadline; unknown durations charged; malformed/identity/nonzero/insufficient-window failures close.',
      'actual_V17_stop':'Preemptively stopped exact owned load due measured byte forecast67405582.52>frozen67108864byte audit limit and whole-case aggregate archive limit. The diagnostic size forecast should have been checked from CPU preflight before GPU launch.',
      'actual_network_failures':'First uncompressed archiveSSH returned4294967295 after129.547s/29982720received bytes; compressed forensic supportSSH returned255 Connection closed by host, before data. Underlying SSH/server reason unconfirmed.',
      'local_preparation_failures_preserved':['Initial Windows test mocked close without stopping writer, causing temporary fixture WinError32; fixture corrected, original test fee retained.','Windows long-path scan failed before SSH/GPU; native extended-length path applied, original7.844CPU seconds retained.','Early independent audit invoked before archive result existed;0.21s covered in final sealing allowance.'],
      'all_chain_evidence':['Actual20Linux fault injections cover live failure, kill/reap, normal worker and save, primary+cleanup failures; source hash bound.','Actual GPU native1 and independently empty cgroup; complete received GPU trace replayed from raw bytes.','Storage and network failure are part of this negative conclusion; no B performance timing is accepted.'],
      'forward_candidate':'Separate losslessgzip+boundedRAM+decoded/physical volume and startup+30pct admission;27CPU checks and1200actual-frame storage replay pass; not realGPU-accepted or installed.',
      'remaining':['Full original preflight/raw directory/census local return blocked by SSH connection closure.','Forward storage candidate actual Linux/GPU lifecycle validation unperformed.','No valid B4 speed comparison or formal activation.'],
      'no_tolerance_relaxation_or_old_result_reclassification':True})
    # Old86minute CPU estimate is preserved only as a comparison reference.
    # This is NOT a new minimum/frozen budget proposal and grants no execution.
    readiness={'status':'NOT_READY_FOR_B4_OR_FORMAL_ENABLEMENT','component_CPU_tests_pass':27,'new_real_GPU_acceptance':'FAIL','full_local_archive':'INCOMPLETE',
      'GPU_diagnostics_observed':audit['GPU_raw_original_diagnostics_independently_replayed'],
      'reused_evidence':{'A_four_preserved':True,'V13_full8335_PPO_two_cold_and_numeric_gates':'PASS_REUSED_UNCHANGED','V15_bounded_original_archival':'PASS_REUSED_UNCHANGED'},
      'remaining_ordinary_seconds':ordinary,'old_B4_CPU_cap_reference_seconds':5160,'reference_shortfall_seconds':max(0,5160-ordinary['CPU']),
      'future_cost_requirement':'Only after complete forensic archive and forward monitor real acceptance: recompute measured remaining CPU/GPU+30pct from mandatory complete chain, retain15pct/numeric/800s/5s/99pct gates and reserves. Old86minutes is a reference, not a new validated minimum. No activation, budget amendment, B4 or extra attempt here.',
      'readiness_blocks':['Complete local originals/final census','Real acceptance of separated storage candidate','New frozen same-input B4 registration and cost sufficiency'],
      'no_automatic_extra_round':True}
    save(R/'reports/B4_READINESS_AND_COST.json',readiness)
    final={'status':'CLOSED_NEGATIVE_REAL_VALIDATION_AND_PARTIAL_ARCHIVE_NO_RETRY','completed_UTC':datetime.datetime.now(datetime.timezone.utc).isoformat(),
      'revision':str(R),'no_active_job':True,'GPU_attempts':1,'CPU_forward_candidate_checks_passed':27,'Linux_original_real_process_checks_passed':20,
      'passed':['Original V16 full516 retained frames independently diagnosed; no unsupported cause assigned.','Bounded query fresh-resampling/kill/reap/parse/identity/clock and compound-failure checks pass locally and original Linux20.','Actual CPU300inventory admission service completed native0; full raw trace remains on server.','Original GPU241successful queries full-hash/clock/XML/identity replayed,0timeouts,maxgap1.026235s; exact-owned stop and terminal emptycgroup verified.','Separate forward storage candidate27CPU checks,1200actual-record lossless replay and bounded memory/counters pass.'],
      'failed_or_incomplete':['Frozen900second actual GPU validation preempted for diagnostic-size forecast; not accepted.','Full-case final bracket absent, coverage0; never label partial trace99pct accepted.','Full local originals/final server census incomplete dueSSH closures.','Forward compressed candidate real GPU acceptance, B4 15pct threshold, formal activation unperformed.'],
      'partial_originals':{'verified_complete_objects':15,'raw_bytes':22452792,'full_local_namespace_complete':False,'server_originals_retained':True},
      'this_revision_seconds':new,'cumulative_pending_hours':pending,'policy_state_science_unchanged':True,'TR12_TR17_TR18_not_started_or_changed':True,
      'formal_enablement':False,'no_new_round_or_GPU_retry_or_science':True,
      'scope_sha256':sha(R/'SCOPE.json'),'independent_acceptance_sha256':sha(R/'reports/INDEPENDENT_ACCEPTANCE.json'),
      'cost_ledger_sha256':sha(R/'reports/FINAL_COST_LEDGER.json'),'control_review_sha256':sha(R/'reports/CONTROL_REVIEW.json'),
      'forward_candidate_code_sha256':{str(p.relative_to(C)):sha(p) for p in C.glob('*.py')},
      'next':'Scope closed. Preserve all failed attempts/fees and server originals. Deliver pass/fail/incomplete conclusion; no automatic retry or additional budget/round.'}
    save(R/'FINAL_ACCEPTANCE.json',final)
    continuation={**final,'acceptance_sha256':sha(R/'FINAL_ACCEPTANCE.json'),'cost_file':str(R/'reports/FINAL_COST_LEDGER.json')}
    save(R/'reports/CURRENT_EXECUTION_CONTINUATION.json',continuation)
    latest=R.parents[1]/'LATEST_FRAMEWORK_CONTINUATION.json'
    # Retain the previous pointer bytes before the sole engineering pointer moves.
    (R/'reports/previous-LATEST_FRAMEWORK_CONTINUATION.json').write_bytes(latest.read_bytes())
    latest.write_text(json.dumps(continuation,indent=2,ensure_ascii=False),encoding='utf-8')
    for name,h in scope['bindings'].items():assert sha(P/name)==h
    print(json.dumps({'status':final['status'],'new_seconds':new,'cumulative_pending_hours':pending,'ordinary_remaining_seconds':ordinary,'final_sha256':sha(R/'FINAL_ACCEPTANCE.json'),'B4_old86min_reference_shortfall_seconds':readiness['reference_shortfall_seconds']}))
if __name__=='__main__':main()
