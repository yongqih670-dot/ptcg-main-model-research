"""Reviewable forward draft and budget, never launches or activates anything."""
from review_facts import R,P,BASE,LAST,read,sha,save
import ast,datetime,math
def record(path):return {'path':str(path),'sha256':sha(path)}
def main():
    facts=read(R/'reports/REVIEW_FACTS.json');v13=BASE/'v13_20261108_full_B_lifecycle';v15=BASE/'v15_20261108_remaining_cpu_archive';v16=BASE/'v16_20261108_B4_forward';v18=BASE/'v18_20261109_log_archive_acceptance'
    old=read(v15/'reports/MINIMUM_B4_CPU_REVISION_PROPOSAL.json');basis=facts['V16_old_CPU_basis'];v18load=read(v18/'reports/GPU_SERVICE_RESULT.json')['load'];monitor=facts['V18_real_GPU_monitor']
    parent=read(LAST/'reports/FINAL_COST_LEDGER.json');policy=read(P/'research/autonomy/policy.json');state=read(P/'research/autonomy/state.json')
    after=facts['ordinary_CPU_after_review_seconds'];gpu_available=parent['ordinary_remaining_seconds']['GPU']
    # Retain measured full-source archival workload and give NO unmeasured
    # multiGiB speed credit for a successful20MiB serial transfer.
    archived=basis['normalized_CPU_archival_seconds'];density=monitor['diagnostic_volume']['physical_gzip_bytes']/v18load['actual_load_seconds']
    log_bytes_per_case=math.ceil(density*10200);wire_floor=128*2**10
    normalized_old_logs={}
    for case,source in facts['V15_sources'].items():
        variant=source['variant'];scale=old['real_acceptance']['sources'][variant]['volume_normalization_factor']
        normalized_old_logs[variant]=sum(r['bytes'] for r in source['monitor_files'])*scale
    components=[{'name':'four_full_B_original_archives_old_measured_normalized','seconds':2*archived['baseline']+2*archived['candidate'],'basis':'V15 complete baseline/candidate full-source native0 read/hash/census times, normalized to largest retained B source; no connection speed credit.'}]
    extra_read=sum(2*max(0,2*log_bytes_per_case-normalized_old_logs[v])/(4*2**20) for v in ['baseline','candidate'])
    extra_wire=4*log_bytes_per_case*1.02*4/3/wire_floor
    audit_seconds=read(next((LAST/'reports').glob('CPU-independent-audit-*.json')))['seconds'];trace_each=math.ceil(audit_seconds*10200/v18load['actual_load_seconds'])
    components.extend([
      {'name':'new_log_hash_and_export_read_delta','seconds':extra_read,'basis':'New log full hash plus export read; subtract the old normalized log hash already in V15. Old monitor logs were cached, so their old wire export was0.'},
      {'name':'new_monitor_log_wire_export','seconds':extra_wire,'basis':'V18 measured physical log density scaled to full170min ceiling; gzip wire expansion bound1.02 and base64x4/3 at planning128KiB/s. Counted fully in CPU and primary E2E.'},
      {'name':'necessary_CPU_integration_difference_checks_upper_allowance','seconds':300,'basis':'Forward bounded allowance, NOT claimed as a measured pass. No new standalone GPU qualification or repeat900s run.'},
      {'name':'two_capacity_checks','seconds':2*basis['actual_capacity_seconds'],'basis':'Retain measured larger full capacity review; fresh resource admission only after authorization.'},
      {'name':'one_fresh_idle_card_admission','seconds':basis['once_future_idle_inventory_seconds'],'basis':'Future round resource admission only, not repeat current qualification or scientific sampling. No execution in this local review.'},
      {'name':'four_long_trace_streaming_reconstructions','seconds':4*trace_each,'basis':'Scale actual V20 independent full replay+hash wall by maximum case duration. Stream to preserve memory reserve; no whole2GiB JSON array.'},
      {'name':'four_full_final_state_comparisons','seconds':basis['four_B_full_state_comparison_seconds'],'basis':'Original measured fixed state comparison retained.'},
      {'name':'forward_registration_and_controller_allowance','seconds':60,'basis':'Explicit bounded future overhead, separate from already charged local review60s.'},
      {'name':'final_seal_allowance','seconds':120,'basis':'Preserve original finite final audit/seal allowance.'},
      {'name':'at_most_two_preauth_failed_attempts','seconds':40,'basis':'Two global extra archive connection attempts,20s each, before any job payload. Not per shard.'},
      {'name':'fixed_backoff_total','seconds':90,'basis':'Exactly30s+60s, conservatively charged once in round and case E2E when applicable.'}])
    raw=sum(c['seconds'] for c in components);with_margin=raw*1.3;round_seconds=math.ceil(with_margin/60)*60
    current_cap=policy['budget']['cpu_job_wall_hours_max']*3600;exact_increment=max(0,round_seconds-after)
    next_cap_seconds=math.ceil((current_cap+exact_increment)/60)*60;increment=next_cap_seconds-current_cap
    post=after+increment-round_seconds;assert post>=0 and gpu_available>=40800
    archive_case={v:math.ceil((archived[v]+max(0,2*log_bytes_per_case-normalized_old_logs[v])/(4*2**20)+log_bytes_per_case*1.02*4/3/wire_floor)*1.3) for v in archived}
    budget={'status':'PROPOSAL_ONLY_NOT_APPLIED','components_raw_seconds':components,'raw_total_seconds':raw,'margin_multiplier':1.3,'forecast_seconds_with30pct':with_margin,
      'new_round_CPU_seconds_rounded_up':round_seconds,'new_round_CPU_minutes':round_seconds/60,'maximum_CPU_integration_checks_seconds_included':300,
      'per_case_archive_forecast_seconds_with30pct':archive_case,'per_case_archive_total_hard_seconds':2100,'each_authenticated_CPU_session_hard_seconds':1800,'sessions_per_case_max':2,'each_internal_request_hard_seconds':600,
      'new_monitor_log_volume':{'physical_bytes_per_case_at170min_from_actual_density':log_bytes_per_case,'old_normalized_monitor_bytes':normalized_old_logs,
        'decoded_hard_limit_bytes':2*2**30,'physical_hard_limit_bytes':128*2**20,'RAM_recent_bytes_limit':2*2**20,'queue_records_limit':16,'individual_record_limit_bytes':2**20,
        'physical_forecast_with30pct_bytes':math.ceil(log_bytes_per_case*1.3),'logical_decoded_hard_bound_does_not_allocate_whole_buffer_or_disk':True},
      'wire_capacity_basis':facts['historical_failed_wire_capacity_observation'],'no_V20_small_transfer_throughput_extrapolated_to_PPO_full_case':True,'connection_savings_credit_seconds':0,
      'CPU_ordinary_before_local_review_seconds':facts['ordinary_CPU_before_review_seconds'],'local_review_already_charged_seconds':60,'CPU_ordinary_after_local_review_seconds':after,
      'project_CPU_current_hours':policy['budget']['cpu_job_wall_hours_max'],'project_CPU_proposed_hours':next_cap_seconds/3600,
      'project_CPU_proposed_display':str(next_cap_seconds//3600)+'h'+str(next_cap_seconds%3600//60)+'m','project_CPU_increment_seconds':increment,
      'exact_minimum_increment_before_minute_rounding_seconds':exact_increment,'ordinary_CPU_after_full_proposed_round_seconds':post,
      'new_GPU_cases':4,'GPU_each_whole_seconds_max':10200,'GPU_each_runtime_seconds_max':9960,'GPU_all_four_whole_seconds_max':40800,
      'GPU_project_cap184_final8_unchanged':True,'CPU_final12_and_final_raw6_unchanged':True,'GPU_ordinary_available_seconds':gpu_available,
      'all_CPU_preparation_monitoring_failure_backoff_hash_transfer_archive_and_finalization_included':True,'not_a_completion_guarantee_or_authority_for_replacement':True}
    save(R/'reports/RECOMPUTED_B4_BUDGET.json',budget)
    # Trace exact already passed scopes; do not rerun completed validation.
    evidence=[
      {'stage':'V13','receipt':record(v13/'FINAL_ACCEPTANCE.json'),'contract':record(v13/'reports/FULL_ARTIFACT_CONTRACT.json'),
       'covers':'Full8335-input genuine B candidate PPO54positive steps, exact two fresh cold points, full parity/native/snapshot/ACK/normal-exit semantics.',
       'does_not_cover':'B4 speed outcome or new monitor/transport integration.'},
      {'stage':'V15','receipt':record(v15/'FINAL_ACCEPTANCE.json'),'source_reader':record(v15/'server_readonly.py'),'source_sink':record(v15/'client.py'),
       'covers':'Both complete multiGiB source archival, metadata initial/final census, bounded full-SHA shards, exact durable missing-original bytes; measured cost basis.',
       'does_not_cover':'New B4 controller or assuming closed-source cached dynamic logs will be cached in a new case.'},
      {'stage':'V18','original_receipt':record(v18/'reports/GPU_SERVICE_RESULT.json'),'original_final_failure':record(v18/'FINAL_ACCEPTANCE.json'),'frozen_sources':record(v18/'reports/FROZEN_SOURCES.json'),
       'covers':'Actual900s GPU monitored calculation/save/native0 and emptycgroup; no new GPU validation needed.',
       'historical_failure_preserved':'Original archive transport failure stays failed; new evidence is appended, never relabeled.'},
      {'stage':'V20','supplement':record(LAST/'reports/V18_COMPLETION_SUPPLEMENT.json'),'independent':record(LAST/'reports/INDEPENDENT_ACCEPTANCE.json'),'cost':record(LAST/'reports/FINAL_COST_LEDGER.json'),
       'validated_sources':{n:record(LAST/n) for n in ['session.py','session_server.py','run_serial.py','archive_server.py','sink.py']},
       'covers':'62originals full SHA/final census;898raw XML/identity/monotonic5s/99%/brackets; one authenticated connection5serial requests/native0; bounded preauth3/30/60 design and actual-child checks.',
       'does_not_cover':'170min physical/decoded log quota, runtime.guard latest-observation bridge, multiGiB metadata-census adaptation,8MiB-range lifecycle or B4 timing adapter. One success does not guarantee no future MaxStartups.'}]
    save(R/'reports/EVIDENCE_REUSE_CHAIN.json',{'status':'EXISTING_ACCEPTANCES_REUSED_NO_RERUN','evidence':evidence,'failed_V16_V17_V18_V19_results_and_fees_unchanged':True})
    # Read-only code compatibility: numerical input/environment/worker bodies.
    code_pairs={}
    for n in ['full_worker.py','real_inputs.py','full_parity.py','cold_points.py','native_replay.py','INPUT_SOURCES.json','NATIVE_INPUTS.json']:
        if (v13/n).exists() and (v16/n).exists():code_pairs[n]={'V13':sha(v13/n),'V16':sha(v16/n),'byte_equal':sha(v13/n)==sha(v16/n)}
    def functions(path):return {n.name:ast.dump(n,include_attributes=False) for n in ast.parse(path.read_text(encoding='utf-8')).body if isinstance(n,ast.FunctionDef)}
    a,b=functions(v13/'runtime.py'),functions(v16/'runtime.py');math_bodies={n:a[n]==b[n] for n in ['input_source','environment']}
    integrations=[
      {'id':'M1','files':['shared_gpu_entry.py','runtime.py:guard','remote_job.py'],'finding':'V16 runtime.guard independently calls old2s capture and requires shared-load-latest. V18 monitor does not publish that file. Blind wrapper replacement leaves an old fatal capture path or startup race.',
       'minimal_change':'Reuse V18 sensor/Audit/strict metrics; one authoritative sampler. Add bounded atomic latest-observation publication/first-publication ACK; runtime.guard consumes exact same-source fresh<=5s record, no duplicate query. Adapt summary field names/manifest without touching numerical functions.',
       'required_check':'initial publication race, missing/stale/malformed record, publisher stall, parent/worker exit and compound cleanup, sameUID/unit/birth, preserved2s/5s/99%.'},
      {'id':'M2','files':['bounded_diagnostics.py','preflight.py','independent trace adapter'],'finding':'900s256MiB decoded/32MiB physical limits do not cover170min. V20 full replay loads complete decoded events and is unsuitable for a2GiB ceiling.',
       'minimal_change':'Only forward-configure existing bounded sink to decoded2GiB/physical128MiB, retain2MiB ring/16queue. Forecast from full case duration and measured density+30%. Stream the same accepted XML/identity/clock/coverage rules.',
       'required_check':'long synthetic storage/clock fixture, quota rejection before launch, byte/CRC equivalence and streaming bounded memory; no GPU900s rerun.'},
      {'id':'A1','files':['b4_archive.py','V15 server_readonly.py','V20 session_server.py/session.py'],'finding':'V20 census hashes/compresses all files twice; at>=3GiB one census exceeds600s and destroys the V15 cost/timer basis. V20 source is also hard-bound to old monitor-v18 case.',
       'minimal_change':'Compose V15 exact metadata-only census and existing full-SHA shards with V20 same-authenticated-session transport and gzip-chunk Sink. Bind new case/manifest/authority/terminal receipt. Do not replace accepted read/hash/durable-original logic.',
       'required_check':'metadata and inode/SHA mutation fail; EOF/BrokenPipe primary+cleanup; source case identity; whole-session native0; unchanged final census; bounded seriality.'},
      {'id':'A2','files':['serial archive adapter','GzipSink persistent range state'],'finding':'Long compressed log can exceed a600s whole-file transfer at conservative wire goodput. Naive per-request newSSH or pretending a finished-range is a finished-original is invalid.',
       'minimal_change':'Reuse existing1MiB DATA raw-offset/SHA checks and durable Sink across fixed<=8MiB ranges, keep partial object unpromoted until whole SHA/size passes. At most2planned serial authenticated sessions/case,1800s each, combined archive2100s. Keep max32requests/case inclclose,128total; no total-budget reset.',
       'required_check':'range offset gap/duplicate/corruption, partial retained notcomplete, whole-file hash, planned session handover, quota/terminal ambiguities stop. Authenticated disconnect does not auto resume.'},
      {'id':'T1','files':['case_evidence.py','round_controller.py','shared_trace_check.py','accounting.py'],'finding':'V16 timer currently covers required CPU archive and has source/cache/format assumptions. Adapter must preserve this boundary and raw-proof references.',
       'minimal_change':'Same-controller monotonic start before GPU wrapper, end only after complete originals/hash/final census/session close and proof durability. Both variants same boundaries; all preauth delay/retries/requests/CPU transfer inside primary E2E and separately booked once. Independent report-only replay stays after immutable end.',
       'required_check':'synthetic delayed archive affects primary by exact delay; no elapsed reset on session/range; source/timer/hash binding, A originalperiod unchanged, full final-state and batch schedule unchanged.'},
      {'id':'R1','files':['round_scope.py','admission.py','ticket_scope.py','budget activation'],'finding':'V16 round/authority/tickets are closed. CPU cap insufficient and globalserver240GiB insufficient for conservatively retained new four cases.',
       'minimal_change':'New forward-only scoped registration after exact human reply; globalCPU-only patch proposed, server256GiB scope overlay, local240/free20/reserves unchanged. Fresh actual resource admission after approval; CPU integration difference check<=300s then freeze exact source; no new standalone GPU qualification.',
       'required_check':'closed case cannot reopen, budget/timer source mismatches fail, capacity/CPU/GPU identity/pid unavailable=>notadmitted, no fifthcase or replacement.'}]
    save(R/'reports/INTEGRATION_DIFFERENCE_REVIEW.json',{'status':'LOCAL_SOURCE_REVIEW_ONLY_IMPLEMENTATION_NOT_YET_ADMITTED','critical_unchanged_pairs':code_pairs,'numerical_input_environment_AST_unchanged':math_bodies,
      'items':integrations,'integration_CPU_check_limit_included_seconds':300,'no_new_monitor_or_archive_alternative_architecture':True,'no_checks_executed_as_new_acceptance_jobs':True})
    cap=read(v18/'reports/CAPACITY_READY.json');oldgrowth=read(v16/'reports/FRESH_ROUND_CAPACITY.json')['growth_bytes'];growth=oldgrowth+4*128*2**20
    capacity={'basis':'Last accepted measurements only, NOT fresh admission','basis_at_unix':cap['at_unix'],'growth_bytes':growth,
      'last_server_logical_bytes':cap['total_logical_bytes'],'projected_server_GiB':(cap['total_logical_bytes']+growth)/2**30,
      'projected_server_free_GiB':(cap['physical_free_bytes']-growth)/2**30,'proposed_scope_server_hard_GiB':256,'global_server240_unchanged_for_other_scopes':True,
      'proposed_local_hard_GiB':240,'free_GiB':20,'originals_not_evicted':True,'fresh_owner_realpath_mount_capacity_GPU4_idle_RAM_checks_required_after_approval':True}
    save(R/'reports/CAPACITY_FORECAST.json',capacity)
    protocol={'status':'DRAFT_REVIEWABLE_NOT_AUTHORIZED_NOT_FROZEN_FOR_EXECUTION','scope':'One new complete B4 only, science0','order':['baseline','candidate','candidate','baseline'],'reuse_A_four':True,
      'historical_A_rows':facts['V16_nonfile_protocol']['historical_A_rows'],'historical_A_metric_GPU6_period_retained_no_pooling':True,
      'same_original_B_inputs':record(v16/'INPUT_SOURCES.json'),'same_native_inputs':record(v16/'NATIVE_INPUTS.json'),'full_PPO_worker_reference':record(v16/'full_worker.py'),
      'expected_full_decisions':8335,'expected_engineering_version':111,'expected_optimizer_steps':facts['V16_nonfile_protocol']['expected_positive_optimizer_steps'],
      'expected_actual_batch_sizes':facts['V16_nonfile_protocol']['expected_actual_batch_sizes'],'same_environment':facts['V16_nonfile_protocol']['environment'],
      'gates':facts['V16_nonfile_protocol']['gates'],'GPU_index':4,'GPU_uuid':'GPU-00000000-0000-0000-0000-12b9377cbe7e','idle_start_no_foreign_processes':True,
      'GPU_each_whole_seconds':10200,'GPU_each_runtime_seconds':9960,'GPU_all_four_seconds':40800,'case_primary_whole_upper_seconds':12300,
      'CPU_round_seconds':round_seconds,'CPU_prelaunch_integration_check_seconds_max':300,'CPU_case_archive_total_seconds_max':2100,'CPU_each_authenticated_session_seconds_max':1800,'CPU_each_request_seconds_max':600,
      'archive_sessions_per_case_max':2,'archive_normal_auth_connections_round_max':8,'global_extra_archive_preauth_attempts_max':2,'extra_preauth_backoff_seconds':[30,60],
      'pure_preauth_recovery_only_before_job_payload_no_GPU_attempt_reset':True,'authenticated_disconnect_integrity_or_identity_fail_stop':True,
      'CPU_archive_logical_requests_case_max_including_close':32,'CPU_archive_logical_requests_round_max':128,'raw_object_transfer_range_max_bytes':8*2**20,
      'case_cache_policy':'Identical frozen original inputs plus THIS case genuine complete ACK objects only. No previous measured-case outputs in initial cache.',
      'primary_start':'Same controller monotonic before GPU wrapper admission','primary_end':'Complete required full GPU/numerics/colds/snapshot/native0 plus every original ACK/full SHA/missing exactbyte/finalcensus/normal archive-session close/proof durability.',
      'all_auth_delay_and_required_CPU_transfer_retransmission_in_primary':True,'separate_CPU_fee_does_not_remove_wall_from_primary':True,
      'report_only_after_immutable_primary':['independent raw XML replay','full-state comparison','formatting/reconstruction'],'same_A_B_timing_disclosure_as_original':True,
      'failure_classes':read(v16/'FAILURE_RULES.json'),'failure_stop_no_automatic_fifth_case_or_new_round':True,
      'pure_report_error_only_after_complete_native_originals_and_immutable_timer':'At most one local independent reconstruction, no measurement/source/timer change and no GPU rerun.',
      'new_source_hash_freeze_required_after_authorized_CPU_integration_check':True,'capacity':capacity,'new_GPU900_or_CPU300frame_qualification_repeats':0,
      'future_one_fresh_idle_admission_is_resource_gate_not_old_acceptance_rerun':True,'no_scientific_training_production_activation_or_newGoal_chat_agent_heartbeat':True}
    save(R/'B4_PROTOCOL_DRAFT.json',protocol)
    save(R/'reports/FORWARD_POLICY_PATCH_PROPOSAL.json',{'status':'NOT_APPLIED','target':str(P/'research/autonomy/policy.json'),'target_before_sha256':sha(P/'research/autonomy/policy.json'),
      'json_patch':[{'op':'test','path':'/budget/cpu_job_wall_hours_max','value':policy['budget']['cpu_job_wall_hours_max']},{'op':'test','path':'/budget/cpu_job_wall_hours_reserved_final','value':12},{'op':'replace','path':'/budget/cpu_job_wall_hours_max','value':next_cap_seconds/3600}],
      'server_capacity_is_new_scope256_overlay_only_requires_same_confirmation':True,'all_other_global_fields_unchanged':True,'old_scopes_tickets_deadlines_attempts_fees_unchanged':True})
    save(R/'reports/AUTHORITY_AUDIT.json',{'status':'NEW_EXACT_PRIMARY_CONFIRMATION_REQUIRED','current_user_authority_covers':'Local evidence reuse, source review, complete draft/budget only; completed V20 remains closed and is not rerun.',
      'does_not_cover':'New B4 GPU cases, projectCPU cap increase or new256GiB scoped storage authorization. Old V16/V17/etc closed confirmations do not reopen.',
      'why_confirmation_required':'Future CPU plan exceeds current ordinary balance, and new round is not authorized by continuing local preparation. Present one combined precise forward scope after reviewable preparation.',
      'no_policy_activation_GPU_B4_or_new_acceptance_performed':True})
    save(R/'REVIEWABLE_NEXT_ACTION.json',{'status':'ONE_COMBINED_FORWARD_SCOPE_AWAITING_CONFIRMATION','current_stage':'V20 monitor/archive completion and independent898frames are passed and closed. Performance15pct unmeasured.',
      'single_next_option':'Authorize necessary CPU-only control integration checks then, only if they pass, ONE new complete fixedGPU4 B4 ABBA using existingA4. Failstop, no replacement or extra qualification/science.',
      'round_CPU_minutes':round_seconds/60,'project_CPU_from':'77h5m','project_CPU_to':budget['project_CPU_proposed_display'],'project_CPU_increase_minutes':increment/60,
      'GPU_cases':4,'GPU_each_minutes':170,'GPU_total_hours':40800/3600,'server_new_scope_hard_GiB':256,'local_hard_GiB':240,'free_GiB':20,
      'CPU_check_limit_seconds':300,'original_final_reserves_unchanged':True,'exact_original_inputs_PPO_batch_schedule_thresholds_and_order_unchanged':True,
      'no_launch_until_direct_confirmation_and_integration_check_source_freeze':True,'budget_report_sha256':sha(R/'reports/RECOMPUTED_B4_BUDGET.json'),'protocol_draft_sha256':sha(R/'B4_PROTOCOL_DRAFT.json'),
      'integration_review_sha256':sha(R/'reports/INTEGRATION_DIFFERENCE_REVIEW.json'),'evidence_chain_sha256':sha(R/'reports/EVIDENCE_REUSE_CHAIN.json')})
    print(json.dumps({'raw_CPU_forecast':raw,'with30pct':with_margin,'round_CPU_minutes':round_seconds/60,'project_CPU_proposed':budget['project_CPU_proposed_display'],
      'increment_minutes':increment/60,'ordinary_after_review_seconds':after,'ordinary_after_full_round_seconds':post,'archive_each_with30pct':archive_case,
      'new_log_bytes_per_case':log_bytes_per_case,'new_log_wire_seconds_four':extra_wire,'projected_server_GiB':capacity['projected_server_GiB'],'critical_source_equalities':code_pairs}))
if __name__=='__main__':main()
