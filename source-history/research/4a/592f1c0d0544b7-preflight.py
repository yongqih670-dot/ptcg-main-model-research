import json,pathlib,sys,time
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent))
from window_sensor import Audit,CaptureFailure,capture,metrics
R=pathlib.Path(__file__).resolve().parent
def main():
    out=R/'preflight';out.mkdir();audit=Audit(out/'query-diagnostics.jsonl')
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
    passed=not primary and not cleanup and len(samples)==300 and duration>=299 and m['coverage']>=.99 and m['maximum_gap_seconds']<=5
    result={'status':'PASS' if passed else 'ENVIRONMENT_NOT_READY','primary_error':primary,'secondary_errors':cleanup,'samples':samples,'metrics':m,'sample_count':len(samples),'observed_duration_seconds':duration,'wall_seconds':time.monotonic()-started,'CUDA_work':False,'science_credit':0}
    (out/'result.json').write_text(json.dumps(result,indent=2),encoding='utf-8');print(json.dumps({k:v for k,v in result.items() if k!='samples'}),flush=True)
    sys.exit(not passed)
if __name__=='__main__':main()
