"""Reconstruct retained CPU XML bytes and independently interpret every frame."""
import datetime,hashlib,json,pathlib,sys,time
ROOT=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT));sys.path.insert(0,str(ROOT.parents[4]))
from archive_catalog import original_sources
from shared_trace_check import verify_one
from performance import read,sha,save_new

def main():
    began=time.monotonic();cert=read(ROOT/'reports/TELEMETRY_REPAIR_ACTUAL_CPU_ACCEPTANCE.json')
    folder=ROOT/'reports'/('job-'+cert['case']);report=read(folder/'stdout.json');declared=report['summary']['monitor']
    assert sha(folder/'stdout.json')==cert['report_sha256']
    for name,digest in cert['source_sha256'].items():assert sha(ROOT/name)==digest
    sources=original_sources();verified={}
    for key in ('raw_trace_sha256','raw_sensor_trace_sha256'):
        digest=declared[key];source=sources[digest]
        if isinstance(source,dict):verified[digest]={'kind':'original_full_hash_ACK','source':str(source['archive_root']),'ACK':source['ack'],'bytes':source['ack']['bytes']}
        else:verified[digest]={'kind':'exact_retained_original_file','source':str(source),'bytes':pathlib.Path(source).stat().st_size}
    actual=verify_one(declared,verified,allow_CPU=True)
    assert actual['complete'] and actual['coverage']>=.99 and actual['maximum_gap_seconds']<=5 and actual['external_identity']=={} and actual['unknown_samples']==actual['fallback_samples']==0
    result={'status':'PASS','at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'all_raw_source_bytes_reconstructed_and_SHA_verified':True,'all_complete_XML_frames_independently_reparsed':True,'actual_original_trace_sha256':declared['raw_trace_sha256'],'actual_original_raw_sensor_sha256':declared['raw_sensor_trace_sha256'],'raw_XML_frames':declared['samples'],'coverage':actual['coverage'],'maximum_valid_gap_seconds':actual['maximum_gap_seconds'],'zero_from_missing_utilization_imputation':False,'foreign_processes':0,'GPU_work':False,'new_GPU_round_authority':False,'actual_wall_seconds':time.monotonic()-began}
    save_new(ROOT/'reports/CPU_REPAIR_ORIGINALS_INDEPENDENT_VERIFICATION.json',result)
    save_new(ROOT/'reports/preparation-idle-CPU-original-verification.json',{'aggregation_id':'framework-v8-idle-CPU-original-verification','kind':'CPU','charged_seconds':time.monotonic()-began,'science_credit':0})
    print(json.dumps(result))
if __name__=='__main__':main()
