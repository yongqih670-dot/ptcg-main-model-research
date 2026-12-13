"""Full original-byte/fee closeout of the invalid, never replaced B sample."""
import datetime,json,pathlib,subprocess,sys,time
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from performance import read,sha,save_new,check_sources,PROJECT
from accounting import availability,snapshot
def main():
    assert not (PROJECT/'research/autonomy/job.lock').exists()
    check_sources(read(ROOT/'PERFORMANCE_PROTOCOL.json'))
    if availability(planning_api_version=4)['CPU']*3600<2*1850+1800+120:raise RuntimeError('Protect bounded archival/metadata/local-reconstruction capacity before closure')
    regs=sorted((ROOT/'reports').glob('benchmark-registration-*.json'));assert len(regs)==1
    case=read(regs[0])['run_case'];folder=ROOT/'reports'/('job-'+case);report=read(folder/'stdout.json')
    assert report['returncode']==1 and report['terminal']['MainPID']=='0' and not report['terminal']['ControlGroup']
    invalid={'status':'INVALID_FIVE_SECOND_FRESH_TELEMETRY_GAP','at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'original_case':case,'original_returncode':1,'original_GPU_fee_sha256':sha(folder/'receipt.json'),'original_GPU_seconds':read(folder/'receipt.json')['charged_seconds'],'original_trace_summary':report['shared_GPU_load'],'bad_raw_row_retained':True,'exact_missing_metric_or_raw_token_unconfirmed':False,'observed_missing_fields':['SM','memory'],'missing_tokens':['-','-'],'unrecovered_samples':7,'last_durable_model_revision':171,'durable_positive_optimizer_steps':0,'raw_rows_show_owned_GPU_activity_while_foreign_utilization_missing':True,'idle_omission_versus_driver_failure_cause_not_yet_proven':True,'new_B_registered':1,'unissued_B_indices':[1,2,3],'replacement_cases_issued':0,'scientific_credit':0,'performance_15pct_conclusion_available':False,'all_source_flags_default_OFF':True,'no_production_activation':True}
    save_new(ROOT/'reports/FROZEN_PROTOCOL_INVALIDATION.json',invalid)
    for name,script,args,bound,bill in [('source-originals','run_source_archival_queue.py',['--label','1'],4*3600+30,False),('metadata','seal_archive_metadata.py',[],1850,True),('independent-originals','finalize_archives.py',[],1850,True)]:
        if bill and availability(planning_api_version=4)['CPU']*3600<bound+60:raise RuntimeError('Protect full bounded CPU stage and final reserves')
        began=time.monotonic();print(json.dumps({'closeout_stage':name,'CPU_only':True}),flush=True)
        try:
            with (ROOT/'reports'/('invalid-close-'+name+'.stdout')).open('x',encoding='utf-8') as out,(ROOT/'reports'/('invalid-close-'+name+'.stderr')).open('x',encoding='utf-8') as err:
                result=subprocess.run([sys.executable,'-B',str(ROOT/script),*args],stdout=out,stderr=err,timeout=bound)
        finally:
            if bill:save_new(ROOT/'reports'/('preparation-invalid-close-'+name+'.json'),{'aggregation_id':'framework-v7-invalid-close-'+name,'kind':'CPU','charged_seconds':time.monotonic()-began,'method':'Actual bounded read-only invalid-round originals/metadata closure; no GPU or new measurement.','science_credit':0})
        if result.returncode:raise RuntimeError('Original closeout failed; preserve and diagnose: '+name)
    archive=read(ROOT/'reports/FINAL_ARCHIVE.json');assert archive['complete'] and archive['server_case_census_exactly_covered']
    save_new(ROOT/'reports/preparation-invalid-close-final-audit.json',{'aggregation_id':'framework-v7-invalid-close-final-audit','kind':'CPU','charged_seconds':60,'method':'Conservative60second final fee/source/terminal audit allowance for this CPU-only closeout; includes wrapper administration. No new work after seal.','science_credit':0})
    costs=snapshot(True)
    row={'status':'INVALID_SHARED_TELEMETRY_ROUND_FULLY_ARCHIVED_NOT_QUALIFIED','completed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'user_objective_completed':False,'protocol_sha256':sha(ROOT/'PERFORMANCE_PROTOCOL.json'),'invalidation_sha256':sha(ROOT/'reports/FROZEN_PROTOCOL_INVALIDATION.json'),'all_originals_retained_both_sides':True,'archive_sha256':sha(ROOT/'reports/FINAL_ARCHIVE.json'),'cost_ledger_sha256':sha(ROOT/'reports/FINAL_COST_LEDGER.json'),'this_revision_hours':costs['this_revision_hours'],'cumulative_pending_hours':costs['cumulative_unaggregated_prior_and_v7_hours'],'ordinary_hours_remaining':costs['ordinary_hours_remaining'],'registered_failed_B':1,'unissued_B':3,'new_GPU_retries_or_replacement_measurements':0,'old_V4_invalid_V5_unissued_and_V6_invalid_closed_unchanged':True,'all_nine_source_flags_default_OFF':True,'production_activated':False,'scientific_training_started':False,'science_credit':0,'next':'Diagnose exact native all-process sampling frames in an inactive revision, verify idle omission with independent timestamp/identity proof without guessing zero and preserve5second/99pct/20pct/15pct/800second gates. A new complete measurement scope needs explicit authority because this frozen round forbids replacements.'}
    save_new(ROOT/'reports/INVALID_ROUND_CLOSEOUT.json',row);save_new(ROOT/'FINAL_ACCEPTANCE.json',row)
    (ROOT/'reports/CURRENT_EXECUTION_CONTINUATION.json').write_text(json.dumps(row,indent=2),encoding='utf-8');print(json.dumps(row),flush=True)
if __name__=='__main__':main()
