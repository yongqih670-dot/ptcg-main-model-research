"""Independent lossless reconstruction of the real CPU fault-injection evidence."""
import datetime,hashlib,json,pathlib,sys,time
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT.parents[4]))
from archive_catalog import original_sources
from ptcg_lab.archive_compressed import verify_archive
from shared_gpu_policy import trace_metrics
from nvml_fallback import audit_recovery
def main():
    began=time.monotonic();p=ROOT/'reports';cert=json.loads((p/'TELEMETRY_REPAIR_ACTUAL_CPU_ACCEPTANCE.json').read_text(encoding='utf-8'));folder=p/('job-'+cert['case']);report=json.loads((folder/'stdout.json').read_text(encoding='utf-8'));declared=report['summary']['monitor']
    assert hashlib.sha256((folder/'stdout.json').read_bytes()).hexdigest()==cert['report_sha256']
    for name,digest in cert['source_sha256'].items():assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==digest
    sources=original_sources()
    def original(digest):
        source=sources[digest]
        if isinstance(source,dict):data=verify_archive(source['archive_root'],source['ack'],collect=True)
        else:data=pathlib.Path(source).read_bytes()
        assert hashlib.sha256(data).hexdigest()==digest
        return data
    raw=original(declared['raw_trace_sha256']);sensor=original(declared['raw_sensor_trace_sha256']);rows=[json.loads(x) for x in raw.decode('utf-8').splitlines()]
    count=0
    for row in rows:
        if row.get('fallback'):audit_recovery(row);count+=1
    actual=trace_metrics(rows,declared['worker_began_unix'],declared['worker_ended_unix'])
    for key,value in actual.items():assert value==declared[key],key
    assert count>=3 and actual['unknown_samples']==1 and actual['coverage']>=.99 and actual['maximum_gap_seconds']<=5
    assert declared['CPU_readonly_fixture'] and not declared['GPU_work'] and declared['CPU_fixture_faults_injected']==['SM','framebuffer','memory','unknown']
    record={'status':'PASS','at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'CPU_only_fixture':True,'GPU_work':False,'actual_original_trace_sha256':declared['raw_trace_sha256'],'actual_original_raw_sensor_sha256':declared['raw_sensor_trace_sha256'],'all_raw_source_bytes_reconstructed_and_SHA_verified':True,'recovered_missing_fields_independently_audited':count,'unknown_samples':actual['unknown_samples'],'unknown_seconds':actual['unknown_seconds'],'coverage':actual['coverage'],'maximum_valid_gap_seconds':actual['maximum_gap_seconds'],'zero_imputation':False,'new_GPU_round_authority':False,'actual_wall_seconds':time.monotonic()-began}
    with (p/'CPU_REPAIR_ORIGINALS_INDEPENDENT_VERIFICATION.json').open('x',encoding='utf-8') as f:json.dump(record,f,indent=2)
    with (p/'preparation-CPU-repair-original-verification.json').open('x',encoding='utf-8') as f:json.dump({'aggregation_id':'framework-v7-CPU-repair-original-verification','kind':'CPU','charged_seconds':time.monotonic()-began,'method':'Actual independent lossless original-byte reconstruction and same-window fallback/unknown-duration audit, no GPU work.','science_credit':0},f,indent=2)
    print(json.dumps(record))
if __name__=='__main__':main()
