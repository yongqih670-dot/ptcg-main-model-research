"""One owned worker, one monotonic monitor window, primary-error preserving exit."""
import json,subprocess,time
from pathlib import Path
from window_sensor import Audit,CaptureFailure,capture,metrics
from coverage_guard import strict_metrics

def run_session(worker,out,unit,whole_seconds,command_factory=None,identity=None,publish=None,audit_options=None,worker_stdin=subprocess.DEVNULL):
    out=Path(out);out.mkdir(exist_ok=True)
    started=time.monotonic();hard=started+whole_seconds
    audit=Audit(out/'query-diagnostics.jsonl.gz',**(audit_options or {}));samples=[];unknown=[];child=None
    primary=None;secondary=[];began=ended=None;returncode=None
    def take():
        deadline=min(hard-.6,(samples[-1]['observed_mono']+5) if samples else time.monotonic()+5)
        kw={} if identity is None else {'identity':identity}
        try:sample=capture(deadline,unit,audit,command_factory=command_factory,**kw)
        except CaptureFailure as e:
            unknown.extend(e.unknown);secondary.extend(e.secondary);raise
        samples.append(sample);unknown.extend(sample['unknown_intervals'])
        if publish:publish(sample)
    try:
        take()
        began=time.monotonic()
        child=subprocess.Popen(worker,stdin=worker_stdin)
        while child.poll() is None:
            audit.health()
            if time.monotonic()>hard-.6:raise RuntimeError('Whole diagnostic workload deadline reached')
            if time.monotonic()-samples[-1]['observed_mono']>=1:take()
            else:time.sleep(.025)
        ended=time.monotonic();returncode=child.returncode
        if returncode!=0:raise RuntimeError('Owned worker nonzero exit: '+str(returncode))
        # A genuinely NEW query starts after worker end; no timestamp refresh.
        take()
    except BaseException as e:
        primary={'type':type(e).__name__,'error':str(e),'at_mono':time.monotonic()}
    finally:
        if child is not None and child.poll() is None:
            try:
                child.terminate()
                try:child.wait(timeout=.2)
                except subprocess.TimeoutExpired:child.kill();child.wait(timeout=.2)
            except BaseException as e:secondary.append('Owned worker cleanup: '+type(e).__name__+': '+str(e))
        if child is not None:
            returncode=child.poll()
            if ended is None:ended=time.monotonic()
        try:audit.close()
        except BaseException as e:
            error='Diagnostic close: '+type(e).__name__+': '+str(e)
            if primary:secondary.append(error)
            else:primary={'type':type(e).__name__,'error':error,'at_mono':time.monotonic()}
    stats=metrics(samples,unknown,began,ended)
    strict=strict_metrics(samples,unknown,began,ended)
    passed=strict['coverage']>=.99 and not primary and not secondary and returncode==0 and stats['coverage']>=.99 and stats['maximum_gap_seconds']<=5
    result={'status':'PASS' if passed else 'FAIL','primary_error':primary,'secondary_errors':secondary,
            'worker_began_mono':began,'worker_ended_mono':ended,'worker_returncode':returncode,
            'whole_seconds':time.monotonic()-started,'samples':samples,'unknown_intervals':unknown,
            'metrics':stats,'stricter_metrics':strict,'query_count':audit.query_count,
            'all_query_children_reaped':audit.all_query_children_reaped,
            'diagnostic_volume':{'decoded_bytes':audit.bytes,'physical_gzip_bytes':audit.physical_bytes,'retained_RAM_bytes':audit.retained_bytes,'queue_high_watermark':audit.queue_high_watermark,'maximum_query_record_bytes':audit.maximum_query_record_bytes,'maximum_inventory_record_bytes':audit.maximum_inventory_record_bytes},'engineering_only_no_scientific_credit':True}
    with (out/'monitor-result.json').open('x',encoding='utf-8') as f:json.dump(result,f,indent=2)
    return result
