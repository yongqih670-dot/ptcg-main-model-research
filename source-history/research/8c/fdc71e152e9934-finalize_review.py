"""Concrete source/capacity/cost review; never authorizes a replacement case."""
import datetime,json,pathlib,sys,time
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT.parents[4]))
from performance import read,sha,save_new,PROJECT
from accounting import snapshot,availability,global_availability
def main():
 assert not (PROJECT/'research/autonomy/job.lock').exists()
 from control_binding import verify
 verify(ROOT)
 census=read(ROOT/'reports/FRESH_REVIEW_CAPACITY_FORECAST.json');assert census['local240_server256_and20GiB_free_fit']
 assert read(ROOT/'reports/NEW_SCOPE_REGRESSIONS.json')['real_GPU_launch_refused_before_registration']
 old=ROOT.parent/'v10_20261108_GPU4_B4_tail_repair';support=ROOT.parent/'v11_20261108_process_exit_repair'
 failed_case='framework-v10-20261108T070512Z-e4140db510'
 archive=read(old/'reports/FINAL_ARCHIVE.json')['original_cases'][failed_case]
 folder=old/'reports'/('job-'+archive['archive_case']);summary=read(folder/'stdout.json')['summary'];ref=summary['catalog_reference']
 acks=[json.loads(line) for line in (folder/'actual-archive-ACKs.jsonl').read_text(encoding='utf-8').splitlines()];ack=next(x for x in acks if x['sha256']==ref['sha256'])
 from ptcg_lab.archive_compressed import verify_archive
 catalog=json.loads(verify_archive(folder/'full-archive',ack,collect=True));names={x['path'] for x in catalog['files']};prefix='packet/'+failed_case+'/'
 assert prefix+'TR17-real-input-parity.json' not in names and prefix+'full-update.json' not in names
 # Source order has mandatory completed full-input parity before any PPO
 # transaction. Its absence in the complete original catalog proves no step.
 save_new(ROOT/'reports/FAILED_V10_PREOPTIMIZER_GATE_PROOF.json',{'status':'PROVEN_ZERO_NEW_OPTIMIZER_UPDATES','failed_case':failed_case,'complete_original_catalog_sha256':ref['sha256'],'required_preoptimizer_parity_file_absent':True,'original_full_worker_requires_parity_before_any_PPO_step':True,'latest_original_durable_model_revision':171,'old_case_stays_invalid_and_charged':True,'science_credit':0})
 save_new(ROOT/'reports/preparation-final-review-allowance.json',{'aggregation_id':'framework-v12-final-review-allowance','kind':'CPU','charged_seconds':180,'method':'Conservative180second allowance for current source/fee/continuation review and subsequent adoption of only these already prepared configs after actual approval; census and controlled jobs separately billed.','science_credit':0})
 costs=snapshot(False);scope=availability(planning_api_version=4)
 assert scope['GPU']==0 and scope['CPU']>3 and costs['V10_V11_V12_cumulative_CPU_hours']+scope['CPU']<=4.5
 failed=read(old/'reports'/('job-'+failed_case)/'receipt.json')['charged_seconds']
 row={'status':'REVIEW_COMPLETE_FRESH_PRIMARY_GPU_AUTHORITY_REQUIRED','at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'source_draft_sha256':sha(ROOT/'FORWARD_BENCHMARK_AUTHORITY_DRAFT.json'),'shared_proposal_sha256':sha(ROOT/'GPU_SHARED_PROPOSAL.json'),'CPU_process_exit_acceptance_sha256':sha(support/'reports/ACTUAL_PROCESS_EXIT_REPAIR_ACCEPTANCE.json'),'new_scope_regressions_sha256':sha(ROOT/'reports/NEW_SCOPE_REGRESSIONS.json'),'full_source_control_proof_sha256':sha(ROOT/'reports/CONTROL_SOURCE_DIFFERENCE_ACCEPTANCE.json'),'fresh_capacity_forecast_sha256':sha(ROOT/'reports/FRESH_REVIEW_CAPACITY_FORECAST.json'),'failed_zero_update_proof_sha256':sha(ROOT/'reports/FAILED_V10_PREOPTIMIZER_GATE_PROOF.json'),'old_GPU_case_seconds_retained':failed,'new_GPU_cases_requested':4,'new_GPU_seconds_max':40800,'failed_V10_plus_new_GPU_seconds_max':failed+40800,'all_four_prior_GPU_failure_seconds_retained':9093.796+failed,'new_CPU_seconds_max':11700,'V10_V11_V12_cumulative_CPU_seconds_max_unchanged':16200,'scope_CPU_hours_currently_remaining':scope['CPU'],'ordinary_hours_remaining':global_availability(),'server_hard_GiB_unchanged':256,'local_hard_GiB_unchanged':240,'project_CPU_cap78_unchanged':True,'forecast_server_projected_GiB':census['server_projected_GiB'],'forecast_local_projected_GiB':census['local_projected_GiB'],'all_previous_results_and_fees_preserved':True,'all_input_PPO_and_frozen15pct_numeric800s_5s_99pct_gates_unchanged':True,'scientific_training_authorized':False,'formal_enablement':False,'user_objective_completed':False,'GPU_authority':False,'new_GPU_jobs':0,'why_new_confirmation_required':'V10 fixed protocol failed on its first RSS-monitor case and explicitly prohibits any replacement measurement. Additional complete4 cases are a fresh GPU scope; historical failure/time/cost is never reset.'}
 save_new(ROOT/'reports/FRESH_SCOPE_REVIEW.json',row)
 (ROOT/'reports/CURRENT_EXECUTION_CONTINUATION.json').write_text(json.dumps(row,indent=2),encoding='utf-8')
 latest=PROJECT/'research/framework_optimization/tr17_candidate_20261106/LATEST_FRAMEWORK_CONTINUATION.json'
 if latest.exists():(ROOT/'reports/PREVIOUS_FRAMEWORK_CONTINUATION.json').write_bytes(latest.read_bytes())
 latest.write_text(json.dumps({**row,'revision':str(ROOT),'live_continuation':str(ROOT/'reports/CURRENT_EXECUTION_CONTINUATION.json'),'no_active_job':True,'original_Goal_unchanged_paused':True},indent=2),encoding='utf-8')
 print(json.dumps(row))
if __name__=='__main__':main()
