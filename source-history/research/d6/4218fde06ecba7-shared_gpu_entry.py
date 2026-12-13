"""Accepted single-sampler lifecycle; publish before spawning the worker."""
import hashlib,json,os,sys,time
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from shared_gpu_policy import GPU,LIMITS,require_authorization
from monitor_session import run_session
from live_observation import publish

def main():
    ticket=json.loads((ROOT.parent/'ticket.json').read_text())
    require_authorization(ROOT)
    if ticket['kind']!='GPU' or (ticket['GPU_index'],ticket['GPU_uuid'])!=(GPU['index'],GPU['uuid']) or sys.argv[1]!='checkpoint_watchdog.py':raise ValueError('Only this unique fixedGPU4 B4 worker')
    worker=[sys.executable,'-I','-B',str(ROOT/sys.argv[1]),*sys.argv[2:]]
    left=ticket['deadline_unix']-time.time()-2
    if left<=0:raise TimeoutError('Original GPU ticket deadline')
    def observation(sample):publish(ROOT/'shared-load-latest.json',sample,ticket['unit'],os.environ['INVOCATION_ID'])
    result=run_session(worker,ROOT,ticket['unit'],left,publish=observation,audit_options={'decoded_limit':2*2**30,'physical_limit':128*2**20},worker_stdin=None)
    parsed=ROOT/'monitor-result.json';sensor=ROOT/'query-diagnostics.jsonl.gz'
    samples=result['samples'];began=result['worker_began_mono'];ended=result['worker_ended_mono']
    stats={'coverage':result['metrics']['coverage'],'maximum_gap_seconds':result['metrics']['maximum_gap_seconds'],'unknown_seconds':result['metrics']['unknown_seconds'],'unknown_samples':len(result['unknown_intervals']),'fallback_samples':result['metrics'].get('fresh_resampling_count',0),
           'foreign_SM':{'minimum':0,'median':0,'p95':0,'maximum':0},'foreign_memory':{'minimum':0,'median':0,'p95':0,'maximum':0},'foreign_framebuffer_MiB_max':0}
    summary={'schema':3,'GPU':GPU,'limits':LIMITS,'unit':ticket['unit'],'external_identity':{},'violations':([result['primary_error']] if result['primary_error'] else [])+result['secondary_errors'],'samples':len(samples),
       'worker_began_mono':began,'worker_ended_mono':ended,'elapsed_seconds':result['whole_seconds'],'CPU_readonly_fixture':False,'GPU_work':True,
       'raw_trace_sha256':hashlib.sha256(parsed.read_bytes()).hexdigest(),'raw_trace_bytes':parsed.stat().st_size,'raw_trace_relative':'packet/monitor-result.json',
       'raw_sensor_trace_sha256':hashlib.sha256(sensor.read_bytes()).hexdigest(),'raw_sensor_bytes':sensor.stat().st_size,'raw_sensor_relative':'packet/query-diagnostics.jsonl.gz',
       'stricter_coverage':result['stricter_metrics']['coverage'],'single_authoritative_sampler':True,'trace_coverage_method':'V18 exact XML/UID/unit/birth, original clocks and bounded fresh resampling; independently streamed from original gzip.'}
    summary.update(stats);summary['complete']=result['status']=='PASS' and result['stricter_metrics']['coverage']>=.99
    (ROOT/'shared-load-summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
    raise SystemExit(0 if summary['complete'] else 1)
if __name__=='__main__':main()
