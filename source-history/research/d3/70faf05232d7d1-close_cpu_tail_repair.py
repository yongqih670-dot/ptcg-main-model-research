"""Complete originals/accounting for actual CPU repair acceptance only."""
import datetime,json,pathlib,subprocess,sys,time
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from performance import read,read_job_report,sha,save_new,PROJECT
from accounting import availability,snapshot

def main():
    began=time.monotonic()
    assert not (PROJECT/'research/autonomy/job.lock').exists()
    jobs=[x for x in (ROOT/'reports').glob('job-*') if (x/'REQUEST.json').exists() and read(x/'REQUEST.json')['worker']=='archive_tail_worker.py']
    stopped=ROOT/'reports/job-framework-v9-20261108T054706Z-ebd9330d4e'
    assert read(stopped/'ORIGINAL_TERMINAL_REPORT_RECOVERY.json')['acceptance_PASS'] is False
    passed=[]
    for folder in jobs:
        raw=read_job_report(folder)
        if raw.get('summary',{}).get('status')=='PASS':passed.append((folder,raw))
    assert len(passed)==1 and len(jobs)==2
    folder,raw=passed[0];s=raw['summary']
    assert raw['returncode']==0 and raw['terminal']['MainPID']=='0' and not raw['terminal']['ControlGroup']
    assert s['status']=='PASS' and s['scope']=='CPU_FULL_SIZE_ZERO_UPDATE_ARCHIVE_TAIL_ONLY'
    assert not s['GPU_work'] and s['new_optimizer_steps']==0 and s['full_saved_model_Adam_all_RNG_tail_semantics_exact']
    assert raw['watchdog']['child_returncode']==0 and raw['watchdog']['reliable_maximum_seconds']==800
    assert max(s['completed_full_ACK_gaps_seconds'],default=0)<=800
    protocol=read(ROOT/'reports/CPU_TAIL_ACCEPTANCE_PROTOCOL-v2.json')
    for item in protocol['all_source_files']:
        assert sha(ROOT/item['path'])==item['sha256']
    # Unwrapped preparation before the registered CPU job is conservatively
    # charged as a whole wall interval; script receipts already included are
    # subtracted once. The running CPU case is excluded from this interval.
    prep_start=(ROOT/'reports/bootstrap_v9.py').stat().st_ctime
    prep_end=stopped.stat().st_ctime
    prior_preps=sum(read(x)['charged_seconds'] for x in (ROOT/'reports').glob('preparation-*.json') if x.name in ['preparation-bootstrap.json','preparation-control-regressions.json'])
    save_new(ROOT/'reports/preparation-unwrapped-controls.json',{
        'aggregation_id':'framework-v9-unwrapped-controls','kind':'CPU','charged_seconds':max(0,prep_end-prep_start-prior_preps),
        'method':'Conservative full preparation wall from new builder creation to job registration, less separately billed bootstrap/regressions. Active CPU job excluded.',
        'evidence_start_unix':prep_start,'evidence_end_unix':prep_end,'separately_billed_seconds_excluded':prior_preps,'science_credit':0})
    proof={'status':'PASS_CPU_CONTROL_REPAIR_ONLY','case':raw['ticket']['case'],'report_sha256':sha(folder/'stdout.json'),
           'CPU_protocol_sha256':sha(ROOT/'reports/CPU_TAIL_ACCEPTANCE_PROTOCOL-v2.json'),
           'stopped_uncached_stress_case_preserved':stopped.name.removeprefix('job-'),
           'CPU_initial_cache_policy':read(folder/'archive-receipt.json')['initial_cache_policy'],
           'CPU_general_original_cache_is_not_a_GPU_performance_measurement':True,
           'source_generation':s['source_generation'],'source_model_revision':s['source_model_revision'],
           'full_state_semantic_sha256':s['original_full_state_semantic_sha256'],
           'full_state_model_Adam_saved_all_RNG_tail_exact':True,'new_optimizer_steps':0,'GPU_work':False,
           'actual_independent_watchdog_child_exit':0,'maximum_full_graph_ACK_gap_seconds':max(s['completed_full_ACK_gaps_seconds'],default=0),
           'maximum_gap_metric_is_between_completed_ACK_events':True,
           'terminal_tail_original_worker_gate_passed_within800_exact_terminal_tail_not_persisted':True,
           'full_size_archived_evidence_bytes':s['full_size_evidence_bytes'],
           'adversarial_original_complete_save_reserve_seed_seconds':575,
           'new_computation_conservative_reserve_gate_retained':s['original_complete_reserve_gate_still_rejects_new_computation'],
           'actual_worker_wall_seconds':s['actual_wall_seconds'],'original_V8_failure_and_fees_unchanged':True,
           'candidate_full_worker_sha256':sha(ROOT/'full_worker.py'),'GPU_performance_qualification':False,
           'formal_enablement':False,'science_credit':0}
    save_new(ROOT/'reports/ACTUAL_CPU_ARCHIVE_TAIL_ACCEPTANCE.json',proof)
    if availability(planning_api_version=4)['CPU']*3600<4*1850+600:raise RuntimeError('Protect complete bounded CPU closure and final reserve')
    for name,script,args,bound,bill in [
        ('source-originals','run_source_archival_queue.py',['--label','0'],4300,False),
        ('metadata','seal_archive_metadata.py',[],1850,True),
        ('independent-originals','reports/finalize_v9_scope.py',[],1850,True),
        ('planning-census','reports/planning_census.py',[],400,False),
        ('acceptance-matrix','reports/update_acceptance_matrix.py',[],30,False),
        ('reviewable-forward-scope','reports/prepare_reviewable_forward_scope.py',[],30,False)]:
        stage=time.monotonic();print(json.dumps({'stage':name,'CPU_only':True}),flush=True)
        try:
            with (ROOT/'reports'/('cpu-close-'+name+'.stdout')).open('x',encoding='utf-8') as out,(ROOT/'reports'/('cpu-close-'+name+'.stderr')).open('x',encoding='utf-8') as err:
                result=subprocess.run([sys.executable,'-B',str(ROOT/script),*args],stdout=out,stderr=err,timeout=bound)
        finally:
            if bill:save_new(ROOT/'reports'/('preparation-close-'+name+'.json'),{'aggregation_id':'framework-v9-close-'+name,'kind':'CPU','charged_seconds':time.monotonic()-stage,'science_credit':0})
        if result.returncode:raise RuntimeError('Preserve failed closure stage and diagnose: '+name)
    archive=read(ROOT/'reports/FINAL_ARCHIVE.json');assert archive['complete'] and archive['server_case_census_exactly_covered']
    save_new(ROOT/'reports/preparation-final-CPU-audit.json',{'aggregation_id':'framework-v9-final-CPU-audit','kind':'CPU','charged_seconds':90,'method':'Conservative final control/source/fee/support audit allowance; excludes already billed remote job/stages.','science_credit':0})
    costs=snapshot(True)
    row={'status':'CPU_ARCHIVE_TAIL_REPAIR_ACCEPTED_GPU_PERFORMANCE_STILL_HELD',
         'completed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),
         'CPU_acceptance_sha256':sha(ROOT/'reports/ACTUAL_CPU_ARCHIVE_TAIL_ACCEPTANCE.json'),
         'archive_sha256':sha(ROOT/'reports/FINAL_ARCHIVE.json'),'cost_ledger_sha256':sha(ROOT/'reports/FINAL_COST_LEDGER.json'),
         'independent_verifier_sha256':sha(ROOT/'finalize_archives.py'),'descriptive_scope_adapter_sha256':sha(ROOT/'reports/finalize_v9_scope.py'),
         'parent_V8_original_failure_preserved':True,'all_originals_retained_both_sides':True,
         'this_revision_hours':costs['this_revision_hours'],'cumulative_pending_hours':costs['cumulative_unaggregated_prior_and_v9_hours'],
         'ordinary_hours_remaining':costs['ordinary_hours_remaining'],'new_GPU_jobs':0,'new_optimizer_steps':0,
         'performance_15pct_assessable':False,'production_activated':False,'all_source_flags_default_OFF':True,
         'science_credit':0,'user_objective_completed':False,
         'next':'Fresh complete B4 needs new directly authorized protocol, after measured cost/capacity forecast. Old failed B is never substituted. No GPU admission exists in this CPU-only namespace.'}
    save_new(ROOT/'FINAL_ACCEPTANCE.json',row)
    save_new(ROOT/'reports/CPU_REPAIR_CLOSEOUT.json',row)
    (ROOT/'reports/CURRENT_EXECUTION_CONTINUATION.json').write_text(json.dumps(row,indent=2),encoding='utf-8')
    print(json.dumps(row),flush=True)
if __name__=='__main__':main()
