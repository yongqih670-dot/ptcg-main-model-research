"""Seal the original failed round; never manufacture performance evidence."""
import datetime, json, pathlib, subprocess, sys, time
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from performance import read, read_job_report, sha, save_new, check_sources, PROJECT
from accounting import availability, snapshot

def main():
    assert not (PROJECT/'research/autonomy/job.lock').exists()
    check_sources(read(ROOT/'PERFORMANCE_PROTOCOL.json'))
    queue=read(ROOT/'reports/VERIFIED_FRAMEWORK_PROGRESS-source-archive-1.json')
    assert queue['phase']=='CURRENT_ORIGINAL_SOURCE_ARCHIVAL_QUEUE_COMPLETE'
    assert availability(planning_api_version=4)['CPU']*3600>1900
    metadata=read(ROOT/'reports/ARCHIVE_METADATA_CLOSURE.json')
    save_new(ROOT/'reports/preparation-invalid-metadata-closure.json',{
        'aggregation_id':'framework-v8-invalid-metadata-closure','kind':'CPU',
        'charged_seconds':metadata['whole_support_wall_seconds'],
        'method':'Actual metadata closure including SSH and independent local hashes; no wait exemption.', 'science_credit':0})
    began=time.monotonic()
    try:
        with (ROOT/'reports/invalid-final-originals.stdout').open('x',encoding='utf-8') as out,(ROOT/'reports/invalid-final-originals.stderr').open('x',encoding='utf-8') as err:
            result=subprocess.run([sys.executable,'-B',str(ROOT/'finalize_archives.py')],stdout=out,stderr=err,timeout=1850)
    finally:
        save_new(ROOT/'reports/preparation-invalid-final-originals.json',{
            'aggregation_id':'framework-v8-invalid-final-originals','kind':'CPU',
            'charged_seconds':time.monotonic()-began,'science_credit':0})
    assert result.returncode==0
    archive=read(ROOT/'reports/FINAL_ARCHIVE.json')
    assert archive['complete'] and archive['server_case_census_exactly_covered']
    began=time.monotonic()
    try:
        from shared_trace_check import verify_one
        case='framework-v8-20261108T030742Z-83125c5af8'
        original=read_job_report(ROOT/'reports'/('job-'+case))
        declared=original['shared_GPU_load']
        actual=verify_one(declared,read(ROOT/'reports/VERIFIED_LOCAL_ORIGINAL_HASHES.json'))
        assert actual['coverage']==1 and actual['maximum_gap_seconds']<=5 and not actual['violations']
        save_new(ROOT/'reports/FAILED_B0_RAW_TRACE_INDEPENDENT_VERIFICATION.json',{
            'status':'PASS_ORIGINAL_TRACE_RECONSTRUCTION_ONLY','failed_performance_case_remains_invalid':True,
            'all_5740_complete_XML_frames_independently_reparsed':actual['samples']==5740,
            'full_original_parsed_and_XML_gzip_SHA_verified':True,
            'coverage':actual['coverage'],'maximum_gap_seconds':actual['maximum_gap_seconds'],
            'external_identity':actual['external_identity'],'raw_trace_sha256':declared['raw_trace_sha256'],
            'raw_sensor_trace_sha256':declared['raw_sensor_trace_sha256'],'science_credit':0})
    finally:
        save_new(ROOT/'reports/preparation-invalid-trace-reconstruction.json',{
            'aggregation_id':'framework-v8-invalid-trace-reconstruction','kind':'CPU',
            'charged_seconds':time.monotonic()-began,'science_credit':0})
    # Includes the bounded local administration, inactive patch review and
    # final audit surrounding this closure. No further V8 billed work follows.
    save_new(ROOT/'reports/preparation-invalid-close-final-audit.json',{
        'aggregation_id':'framework-v8-invalid-close-final-audit','kind':'CPU','charged_seconds':90,
        'method':'Conservative90second final source/fee/terminal and wrapper audit allowance; no new measurement.', 'science_credit':0})
    costs=snapshot(True)
    row={
        'status':'INVALID_RESERVE_ADMISSION_ROUND_FULLY_ARCHIVED_NOT_QUALIFIED',
        'completed_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),
        'protocol_sha256':sha(ROOT/'PERFORMANCE_PROTOCOL.json'),
        'invalidation_sha256':sha(ROOT/'reports/FROZEN_PROTOCOL_INVALIDATION.json'),
        'archive_sha256':sha(ROOT/'reports/FINAL_ARCHIVE.json'),
        'cost_ledger_sha256':sha(ROOT/'reports/FINAL_COST_LEDGER.json'),
        'original_GPU_case_seconds':6646.0,
        'this_revision_hours':costs['this_revision_hours'],
        'cumulative_pending_hours':costs['cumulative_unaggregated_prior_and_v8_hours'],
        'ordinary_hours_remaining':costs['ordinary_hours_remaining'],
        'registered_failed_B':1,'unissued_B':3,'replacement_measurements':0,
        'all_originals_retained_local_and_server':True,'all_old_results_failures_fees_preserved':True,
        'full_input_numeric_and_two_cold_restore_passes_retained_as_correctness_only':True,
        'telemetry_reconstruction_passed':True,'performance_15pct_assessable':False,
        'all_source_flags_default_OFF':True,'production_activated':False,'scientific_training_started':False,
        'user_objective_completed':False,'science_credit':0,
        'next':'Inactive control-only repair and actual CPU full-size zero-update archive-tail acceptance before any fresh GPU scope request. Frozen invalid B0 cannot be replaced.'}
    save_new(ROOT/'reports/INVALID_ROUND_CLOSEOUT.json',row)
    save_new(ROOT/'FINAL_ACCEPTANCE.json',row)
    (ROOT/'reports/CURRENT_EXECUTION_CONTINUATION.json').write_text(json.dumps(row,indent=2),encoding='utf-8')
    print(json.dumps(row))

if __name__=='__main__':main()
