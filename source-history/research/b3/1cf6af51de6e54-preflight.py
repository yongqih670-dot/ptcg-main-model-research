import json,pathlib,sys,time
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent))
from window_sensor import Audit,CaptureFailure,capture,metrics
from admission import admit
from coverage_guard import strict_metrics
R=pathlib.Path(__file__).resolve().parent
def main():
    out=R/'preflight';out.mkdir();audit=Audit(out/'query-diagnostics.jsonl.gz')
    samples=[];unknown=[];primary=None;cleanup=[];started=time.monotonic()
    try:
        for i in range(300):
            if samples:
                while time.monotonic()<samples[-1]['observed_mono']+1:
                    audit.health();time.sleep(.01)
            deadline=samples[-1]['observed_mono']+5 if samples else time.monotonic()+5
            try:s=capture(deadline,None,audit)
            except CaptureFailure as e:unknown.extend(e.unknown);cleanup.extend(e.secondary);raise
            samples.append(s);unknown.extend(s['unknown_intervals'])
    except BaseException as e:primary=type(e).__name__+': '+str(e)
    finally:
        try:audit.close()
        except BaseException as e:cleanup.append(type(e).__name__+': '+str(e))
    m=metrics(samples,unknown,samples[0]['observed_mono'] if samples else None,samples[-1]['observed_mono'] if samples else None)
    duration=samples[-1]['observed_mono']-samples[0]['observed_mono'] if len(samples)>1 else 0
    strict=strict_metrics(samples,unknown,samples[0]['observed_mono'] if samples else None,samples[-1]['observed_mono'] if samples else None)
    passed=strict['coverage']>=.99 and not primary and not cleanup and len(samples)==300 and duration>=299 and m['coverage']>=.99 and m['maximum_gap_seconds']<=5
    result={'status':'PASS' if passed else 'ENVIRONMENT_NOT_READY','primary_error':primary,'secondary_errors':cleanup,'samples':samples,'metrics':m,'stricter_metrics':strict,'sample_count':len(samples),'observed_duration_seconds':duration,'wall_seconds':time.monotonic()-started,'CUDA_work':False,'science_credit':0}
    if passed:
        import math
        measured=audit.maximum_query_record_bytes+audit.maximum_inventory_record_bytes+4096
        volume=admit(measured,900)
        observed_ratio=audit.physical_bytes/max(1,audit.bytes)
        physical_forecast=math.ceil(volume['GPU_decoded_forecast_with30pct_bytes']*min(1.05,observed_ratio*1.3))
        if physical_forecast>audit.physical_limit:passed=False;result['status']='ENVIRONMENT_NOT_READY';result['primary_error']='Measured gzip physical forecast plus30pct exceeds quota; no GPU start'
        result['volume_admission']={**volume,'status':'PASS' if passed else 'FAIL','measured_query_plus_inventory_bytes_with_GPU_birth_allowance':measured,'measured_preflight_decoded_bytes':audit.bytes,'measured_preflight_physical_bytes':audit.physical_bytes,'observed_gzip_ratio':observed_ratio,'GPU_physical_forecast_bytes_with_margin':physical_forecast}
    (out/'result.json').write_text(json.dumps(result,indent=2),encoding='utf-8');print(json.dumps({k:v for k,v in result.items() if k!='samples'}),flush=True)
    sys.exit(not passed)
if __name__=='__main__':main()
