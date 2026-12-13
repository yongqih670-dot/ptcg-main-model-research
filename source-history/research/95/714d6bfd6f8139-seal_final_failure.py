"""Seal failed-round evidence, complete original retention and all actual fees."""
import copy,datetime,hashlib,json,os,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];PROJECT=ROOT.parents[4];sys.path.insert(0,str(ROOT))
from round_scope import read,sha,save,sources
from accounting import snapshot
import psutil

def main():
    case=ROOT/'reports/case-0';job=ROOT/'reports/job-framework-v23-20261109T032620Z-789fae3ffc'
    original=read(case/'FAILED_CASE_ORIGINALS_SEALED.json');catalog=read(case/'COMPLETE_ORIGINAL_CATALOG.json');cost=read(case/'CPU_ARCHIVE_COST.json')
    assert original['status']=='PASS_ORIGINAL_RETENTION_ONLY_CASE_REMAINS_INVALID'
    assert catalog['census_exact'] and catalog['all_original_server_bytes_freshly_hashed'] and catalog['all_exact_local_original_bytes_verified']
    assert cost['status']=='PASS' and cost['terminal_proven'] and cost['charged_seconds']<=2100
    assert (ROOT/'reports/STOP_LOSS.json').exists() and not (PROJECT/'research/autonomy/job.lock').exists()
    assert len(list((ROOT/'reports').glob('benchmark-registration-*.json')))==1
    assert not list((ROOT/'reports').glob('case-*/CASE_ACCEPTED.json'))
    assert not (case/'CASE_REQUIRED_COMPLETE.json').exists()
    p=read(ROOT/'PERFORMANCE_PROTOCOL.json');assert p['source_files']==sources()
    accepted=read(ROOT/'reports/CPU_DIFFERENCE_ACCEPTANCE.json')
    for name,digest in accepted['source_hashes'].items():assert sha(ROOT/name)==digest
    prior=read(ROOT/'reports/before-activation/policy.json');policy=read(PROJECT/'research/autonomy/policy.json');expected=copy.deepcopy(prior);expected['budget']['cpu_job_wall_hours_max']=79+14/60
    assert policy==expected
    assert sha(ROOT/'reports/before-activation/state.json')==sha(PROJECT/'research/autonomy/state.json')
    stop=read(ROOT/'reports/BOUNDED_OWNED_STOP_COMPLETE.json');assert stop['stop_requested'] and stop['terminal_proven'] and stop['empty_owned_cgroup']
    current=psutil.Process();excluded={current.pid}|{x.pid for x in current.parents()};active=[]
    for process in psutil.process_iter(['pid','name','cmdline']):
        try:
            if process.pid not in excluded and (process.info['name'] or '').lower().startswith(('python','ssh')) and any('v23_20261109_local_repair_continuation' in arg for arg in process.info['cmdline'] or []):active.append(process.pid)
        except (psutil.NoSuchProcess,psutil.AccessDenied):pass
    assert not active,active
    save(ROOT/'reports/preparation-readonly-import-diagnosis.json',{'aggregation_id':'framework-v23-readonly-import-diagnosis','kind':'CPU','charged_seconds':max(.3,read(ROOT/'reports/READONLY_CONTROLLER_IMPORT_DIAGNOSIS.json')['seconds']),'method':'Actual fresh-process read-only controller dependency diagnosis plus conservative startup allowance','science_credit':0})
    save(ROOT/'reports/preparation-final-audit.json',{'aggregation_id':'framework-v23-final-audit','kind':'CPU','charged_seconds':120,'method':'Once-only conservative stopped-case metadata/ACK inventory, postmortem and unexecuted preview, original-byte/source/fee and final-state sealing allowance; no new controlled acceptance','science_credit':0})
    ledger=snapshot(True)
    scope=read(ROOT/'B4_SCOPE.json');total=scope['CPU_prior_same_authorized_round_seconds']+ledger['this_revision_seconds']['CPU']
    assert total<=9480 and ledger['this_revision_seconds']['GPU']<=40800
    graph=read(ROOT/'reports/STOPPED_CASE_ACK_GRAPH_INVENTORY.json')
    summary={
      'status':'FAILED_STOP_LOSS_COMPLETE_ORIGINALS_SEALED_NO_RETRY',
      'completed_UTC':datetime.datetime.now(datetime.timezone.utc).isoformat(),'revision':str(ROOT),
      'original_two_V22_harness_defects_fixed':True,'final_CPU_integration_checks':accepted['checks'],'final_CPU_integration_status':accepted['status'],
      'new_production_entry_dependency_gate':'FAILED_REAL_SCRIPT_CONTEXT_NOT_COVERED_BY_PROJECT_INJECTING_HARNESS',
      'controlled_GPU_cases_started':1,'accepted_B_cases':0,'remaining_three_not_started':True,'historical_A_four_preserved':True,
      'GPU_stop':'Identity rechecked exact owned unit, stop requested, emptycgroup verified; not a normal complete native lifecycle and not asserted as numerical failure',
      'all_actual_failed_case_original_files':len(catalog['files']),'all_actual_failed_case_original_bytes':sum(r['bytes'] for r in catalog['files']),
      'all_full_SHA_exact_retained_bytes_and_initial_final_census_verified':True,'all_original_data_retained_local_and_server':True,
      'archive_authenticated_sessions':cost['sessions'],'archive_logical_requests_including_close':cost['requests'],'CPU_original_archive_seconds':cost['charged_seconds'],
      'new_revision_seconds':ledger['this_revision_seconds'],'prior_V22_CPU_seconds_retained':198.75,'same_approved_round_CPU_consumed_seconds':total,'same_approved_round_CPU_max_seconds':9480,
      'cumulative_pending_hours':ledger['cumulative_pending_hours'],'scoped_available_seconds':ledger['available_seconds'],
      'project_CPU_cap_hours':policy['budget']['cpu_job_wall_hours_max'],'project_GPU_cap_hours':policy['budget']['gpu_job_wall_hours_max'],'final_CPU12_GPU8_raw6_unchanged':True,
      'originals_seal_only_does_not_make_benchmark_valid':True,'scientific_training_or_credit':0,'no_active_owned_job':True,'no_active_owned_process_PIDs':active,
      'source_freeze_unchanged':True,'science_state_original_bytes_unchanged':True,'all_V22_and_older_failures_attempts_and_fees_retained':True,
      'full_ACK_graph_generations':[x['generation'] for x in graph['points'] if x['full_graph_ACK_complete']],
      'formal_enablement':False,'B4_15pct_gate':'UNMEASURED_NO_VALID_COMPLETE_B_COHORT',
      'postmortem':str(ROOT/'reports/CONCENTRATED_POSTMORTEM.json'),'postmortem_sha256':sha(ROOT/'reports/CONCENTRATED_POSTMORTEM.json'),
      'cost_file':str(ROOT/'reports/FINAL_COST_LEDGER.json'),'cost_ledger_sha256':sha(ROOT/'reports/FINAL_COST_LEDGER.json'),
      'original_retention_proof':str(case/'FAILED_CASE_ORIGINALS_SEALED.json'),'original_retention_proof_sha256':sha(case/'FAILED_CASE_ORIGINALS_SEALED.json'),
      'next':'This single approved cohort is stopped and closed. No automatic remaining B cases, replacement, acceptance, science, Goal/chat/agent/heartbeat. Review the retained concentrated postmortem and unexecuted entry-bootstrap patch before a separate explicit decision.'}
    save(ROOT/'FINAL_ACCEPTANCE.json',summary);save(ROOT/'reports/CURRENT_EXECUTION_CONTINUATION.json',summary)
    latest=ROOT.parents[1]/'LATEST_FRAMEWORK_CONTINUATION.json'
    save(ROOT/'reports/LATEST_BEFORE_FINAL_SEAL.json',read(latest));latest.write_text(json.dumps(summary,indent=2,ensure_ascii=False),encoding='utf-8')
    print(json.dumps({'status':summary['status'],'source_files':summary['all_actual_failed_case_original_files'],'source_bytes':summary['all_actual_failed_case_original_bytes'],'CPU_seconds':ledger['this_revision_seconds']['CPU'],'GPU_seconds':ledger['this_revision_seconds']['GPU'],'same_round_CPU_used':total,'no_active_job':True}))
if __name__=='__main__':main()
