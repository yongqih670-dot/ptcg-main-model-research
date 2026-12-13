"""CPU-only independent original census and a final, non-restarting verdict."""
import datetime,json,pathlib,subprocess,sys,time
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT.parents[4]))
from performance import read,read_job_report,save_new,sha,PROJECT
from accounting import snapshot,availability
def main():
 assert (ROOT/'reports/STOP_LOSS.json').exists() and not (PROJECT/'research/autonomy/job.lock').exists()
 assert not list((ROOT/'reports').glob('benchmark-registration-*')) and not (ROOT/'PERFORMANCE_PROTOCOL.json').exists()
 assert availability(planning_api_version=4)['CPU']*3600>3800
 for label,script in [('metadata','seal_archive_metadata.py'),('independent-originals','finalize_archives.py')]:
  started=time.monotonic();print(json.dumps({'phase':'CPU_ONLY_STOPPED_SCOPE_CLOSURE','stage':label,'GPU_retry':False}),flush=True)
  try:
   with (ROOT/'reports'/('stop-close-'+label+'.stdout')).open('x',encoding='utf-8') as out,(ROOT/'reports'/('stop-close-'+label+'.stderr')).open('x',encoding='utf-8') as err:
    result=subprocess.run([sys.executable,'-B',str(ROOT/script)],stdout=out,stderr=err,timeout=1800)
  finally:save_new(ROOT/'reports'/('preparation-stop-close-'+label+'.json'),{'aggregation_id':'framework-v12-stop-close-'+label,'kind':'CPU','charged_seconds':time.monotonic()-started,'science_credit':0})
  if result.returncode:raise RuntimeError('CPU-only closure incomplete; preserve exact failed stage: '+label)
 archive=read(ROOT/'reports/FINAL_ARCHIVE.json');assert archive['complete'] and archive['server_case_census_exactly_covered']
 case=read(ROOT/'reports/PREACCEPT_REGISTRATION.json')['run_case'];q=ROOT/'reports'/('job-'+case);raw=read_job_report(q)
 from archive_index import existing_sources
 from ptcg_lab.archive_compressed import verify_archive
 archivecase=next(row['archive_case'] for c,row in archive['original_cases'].items() if c==case)
 summary=read_job_report(ROOT/'reports'/('job-'+archivecase))['summary'];ref=summary['catalog_reference'];entry=existing_sources()[ref['sha256']]
 catalog=json.loads(verify_archive(entry['archive_root'],entry['ack'],collect=True));names={x['path'] for x in catalog['files']}
 prefix='packet/'+case+'/'
 missing={n:prefix+n not in names for n in ['TR17-real-input-parity.json','recovery-v2.json','reliable-ACK.json','full-update.json','cold-0.json','cold-1.json','TR17-selfplay-snapshot-audit.json']}
 # This worker cannot reach the first optimizer until initial full save/ACK
 # and subset parity. Only complete original catalog absence proves that no
 # new optimizer step had been entered before this deliberate stop.
 no_optimizer=missing['recovery-v2.json'] and missing['TR17-real-input-parity.json']
 proof={'status':'COMPLETE_CATALOG_GATES_AUDITED','source_case':case,'catalog_sha256':ref['sha256'],'all_original_files':len(names),'missing_artifacts_from_complete_catalog':missing,'no_optimizer_entered_proven_by_required_prior_save_and_parity_gates':no_optimizer,'original_systemd_wait_returncode_preserved':raw['returncode'],'original_native_ExecMainStatus_preserved':raw['terminal']['ExecMainStatus'],'wrapper_success_without_summary_correctly_rejected':not raw.get('summary'),'deliberate_source_contract_stop_not_observed_native_missingfile_exception':True,'science_credit':0}
 save_new(ROOT/'reports/STOPPED_SOURCE_COMPLETE_CATALOG_AUDIT.json',proof)
 current=read(ROOT/'reports/INTEGRATED_CONTROL_CHAIN_ACCEPTANCE.json');proposal=read(ROOT/'reports/INACTIVE_CLOSEOUT_CONTRACT_REPAIR_ACCEPTANCE.json')
 matrix={
 'process_exit_ESRCH_RSS':{'status':'PASS_REUSED_REAL_LINUX','evidence':'reports/reused/V11_ACTUAL_PROCESS_EXIT_REPAIR.json'},
 'monitor_missing_values_and_stale_data':{'status':'PASS_CURRENT_CPU_NEGATIVE_CHECKS','evidence':'reports/INTEGRATED_CONTROL_CHAIN_ACCEPTANCE.json'},
 'disconnect_before_after_packet_delivery':{'status':'PASS_CURRENT_REAL_SUBPROCESS_IO','evidence':'reports/INTEGRATED_CONTROL_CHAIN_ACCEPTANCE.json'},
 'native_failure_during_archive_RPC_preserved':{'status':'PASS_CURRENT_REAL_SUBPROCESS_IO','evidence':'reports/INTEGRATED_CONTROL_CHAIN_ACCEPTANCE.json'},
 'full_size_checkpoint_archive_and800s':{'status':'PASS_REUSED_ACTUAL_CPU_CUT','evidence':'reports/reused/V9_CPU_TAIL_ACCEPTANCE.json'},
 'identity_bound_stop_and_empty_cgroup':{'status':'PASS_ACTUAL_CURRENT_STOP','evidence':'reports/STOP_LOSS_OWNED_TERMINAL_PROOF.json'},
 'source_contract_partial_phase_to_full_update_closeout':{'status':'FAIL_REPRODUCED_LOCALLY','evidence':'reports/PREACCEPT_CONTRACT_DEFECT.json'},
 'proposed_phase_contract_repair':{'status':'PASS_CPU_ONLY_NOT_ACTIVATED','missing_required_file_negative_cases':proposal['missing_each_negative_cases'],'evidence':'reports/INACTIVE_CLOSEOUT_CONTRACT_REPAIR_ACCEPTANCE.json'},
 'fresh_real_GPU_compute_save_cold_restore_normal_exit':{'status':'NOT_PASSED_DELIBERATELY_STOPPED','evidence':'reports/STOPPED_SOURCE_COMPLETE_CATALOG_AUDIT.json'},
 'current_normal_monitor_terminal_and_whole_case_coverage':{'status':'NOT_PASSED_STOPPED_BEFORE_NORMAL_TERMINAL'},
 'new_B_four_case_15pct_performance':{'status':'NOT_MEASURED_NO_CASES_STARTED','threshold_unchanged':.15},
 'all_original_bytes_and_historical_costs':{'status':'PASS_SEALED','evidence':'reports/FINAL_ARCHIVE.json'},
 'formal_enablement':{'status':'HELD'}}
 review={'status':'OVERALL_CONTROL_CHAIN_NOT_ACCEPTED_STOP_LOSS_FINAL','at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'matrix':matrix,'individual_CPU_gates_previously_passed':current['gates'],'why_initial_concentrated_checks_did_not_block':'They compared operations and exercised transport/exit failures but omitted the required artifact producer/consumer contract across partial-PPO and full-update phases. Reusing full-update evidence did not validate this newly shortened phase path.','causal_defect':'The partial-only preaccept skips complete-update league publication but still requires its snapshot audit in the full closeout list. The defect was found by source review before reaching that native exception; the actual job was deliberately identity-fenced and stopped.','repair_direction':'Declare phase-specific mandatory artifacts before launch; validate every producer/consumer and missing-artifact rejection. Preserve full-update defaults. Inactive CPU-tested proposal is retained separately; never synthesize a completed update or audit to satisfy a wrong phase contract.','actual_new_GPU_seconds':read(q/'receipt.json')['charged_seconds'],'new_B_measurements':0,'new_performance_protocol_created':False,'automatic_GPU_retry_or_new_round':False,'new_GPU_jobs_after_stop':0,'new_scientific_training':False,'formal_enablement':False,'all_old_failures_results_and_fees_retained':True,'science_credit':0}
 save_new(ROOT/'reports/CONSOLIDATED_CONTROL_REVIEW.json',review)
 save_new(ROOT/'reports/preparation-final-stopped-audit-allowance.json',{'aggregation_id':'framework-v12-final-stopped-audit-allowance','kind':'CPU','charged_seconds':90,'method':'Conservative final local catalog/source/negative-gate/cost/continuation verification and parent administrative allowance; excludes already billed child jobs/closure and earlier parent30s allowance.','science_credit':0})
 cost=snapshot(True)
 result={'status':'STOP_LOSS_FINAL_NOT_ACCEPTED_ALL_ORIGINALS_AND_FEES_SEALED','completed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'review_sha256':sha(ROOT/'reports/CONSOLIDATED_CONTROL_REVIEW.json'),'archive_sha256':sha(ROOT/'reports/FINAL_ARCHIVE.json'),'cost_ledger_sha256':sha(ROOT/'reports/FINAL_COST_LEDGER.json'),'matrix':matrix,'GPU_preaccept_case':case,'actual_new_GPU_seconds':read(q/'receipt.json')['charged_seconds'],'this_revision_hours':cost['this_revision_hours'],'cumulative_pending_hours':cost['cumulative_unaggregated_prior_and_v12_hours'],'ordinary_hours_remaining':cost['ordinary_hours_remaining'],'remaining_numeric_budget_is_not_new_execution_authority':True,'no_active_job':True,'new_B_measurements':0,'performance15pct_assessable':False,'no_optimizer_entered_proven':no_optimizer,'new_scientific_training':False,'formal_enablement':False,'all_originals_retained_both_sides':True,'all_old_results_failures_and_costs_preserved':True,'original_Goal_unchanged_paused':True,'automatic_GPU_retry_or_new_round':False,'original_framework_optimization_objective_achieved':False,'latest_user_stop_loss_and_consolidated_delivery_complete':True,'next':'No further GPU or complete B4 automatically. Deliver the consolidated passed/failed/unverified verdict and the inactive CPU-tested repair proposal; wait for a new direct user instruction.','science_credit':0}
 save_new(ROOT/'FINAL_ACCEPTANCE.json',result)
 p=ROOT/'reports/CURRENT_EXECUTION_CONTINUATION.json';p.write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding='utf-8')
 (ROOT.parents[1]/'LATEST_FRAMEWORK_CONTINUATION.json').write_text(json.dumps({**result,'revision':str(ROOT),'live_continuation':str(p)},indent=2,ensure_ascii=False),encoding='utf-8')
 print(json.dumps({k:v for k,v in result.items() if k!='matrix'}),flush=True)
if __name__=='__main__':main()
