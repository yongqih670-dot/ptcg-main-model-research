"""One load reader contained in the same finite owned engineering unit."""
import hashlib,json,os,signal,subprocess,sys,threading,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from shared_gpu_policy import GPU,LIMITS,parse_pmon,statistics,validate_foreign_sample,require_authorization,trace_metrics
ROOT=Path(__file__).resolve().parent

def process_identity(pid):
    path=Path('/proc')/str(pid);text=(path/'stat').read_text()
    return {'uid':path.stat().st_uid,'start_ticks':int(text.rsplit(')',1)[1].split()[19]),'cgroup':(path/'cgroup').read_text()}

def main():
    ticket=json.loads((ROOT.parent/'ticket.json').read_text());fixture=sys.argv[1:]==['--cpu-monitor-fixture']
    if fixture:
        if ticket['kind']!='CPU' or ticket['GPU_index'] is not None or ticket['maximum_seconds']>450 or os.environ.get('CUDA_VISIBLE_DEVICES')!='':
            raise ValueError('CPU monitor fixture must hide CUDA and remain finite')
        proposal=json.loads((ROOT/'GPU_SHARED_PROPOSAL.json').read_text())
        (ROOT/'fixture-start.json').write_text(json.dumps({'pid':os.getpid(),'uid':os.getuid(),'GPU_work':False,'optimizer_steps':0,'CUDA_visible':os.environ.get('CUDA_VISIBLE_DEVICES'),'at_unix':time.time()}))
        worker=[sys.executable,'-I','-B','-c','import time;time.sleep(320)']
    else:
        proposal=require_authorization(ROOT)
        if ticket['kind']!='GPU' or ticket['GPU_index']!=5 or ticket['GPU_uuid']!=GPU['uuid'] or sys.argv[1]!='checkpoint_watchdog.py':
            raise ValueError('Only exact GPU5 frozen engineering worker')
        worker=[sys.executable,'-I','-B',str(ROOT/sys.argv[1]),*sys.argv[2:]]
    allowed=proposal['observed_basis']['external_processes']
    if len(allowed)!=1:raise ValueError('One fully bound external process required')
    state_path=ROOT/'shared-load-latest.json';trace_path=ROOT/'shared-load-trace.jsonl'
    samples=[];violations=[];state={};lock=threading.Lock();done=threading.Event();started=time.monotonic();backend=None;injected=set()
    from nvml_fallback import NVMLReadOnly,recover_row,Unobserved
    pmon=subprocess.Popen(['nvidia-smi','pmon','-i','5','-s','um','-d','1'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,bufsize=1)
    trace=trace_path.open('x',encoding='utf-8');raw_trace=(ROOT/'shared-load-raw.jsonl').open('x',encoding='utf-8')
    def pump():
        nonlocal backend
        consecutive=0
        try:
            for line in pmon.stdout:
                if done.is_set():break
                if line.startswith('#') or not line.strip():continue
                if raw_trace.tell()>16*2**20:raise ValueError('Bounded raw telemetry exceeded16MiB')
                raw_trace.write(json.dumps({'observed_unix':time.time(),'raw':line.rstrip()})+'\n');raw_trace.flush()
                fields=line.split()
                if len(fields)<12 or fields[0]!='5' or not fields[1].isdigit():raise ValueError('Unsupported pmon row')
                pid=fields[1]
                try:identity=process_identity(pid)
                except FileNotFoundError:
                    if pid in allowed:raise RuntimeError('Frozen external process disappeared')
                    continue
                if ticket['unit'] in identity['cgroup'].strip().split('/'):continue
                if pid not in allowed or {k:identity[k] for k in ('uid','start_ticks')}!=allowed[pid]:raise RuntimeError('External process identity changed')
                now=time.time();original_line=line
                force_missing=False
                if fixture:
                    targets=[('SM',10,3),('memory',110,4),('framebuffer',210,9),('unknown',260,3)]
                    for label,at,index in targets:
                        if len(samples)>=at and label not in injected and fields[3].isdigit() and int(fields[3])>0:
                            fields[index]='-';line=' '.join(fields);injected.add(label);force_missing=label=='unknown';break
                recovered=None
                try:row=parse_pmon(line)
                except ValueError:
                    if backend is None:backend=NVMLReadOnly()
                    lower=samples[-1]['observed_unix'] if samples else now-1.2
                    try:
                        if force_missing:raise Unobserved('Controlled CPU fixture: one missing numeric interval')
                        row=recover_row(line,lower,now,backend);recovered=row.get('fallback')
                    except Unobserved as missing:
                        # Only utilization may be briefly unknown. Numeric memory,
                        # PID/birth,5second freshness and99pct coverage stay mandatory.
                        if not fields[9].isdigit():raise RuntimeError('GPU memory unavailable; fail closed')
                        sample={'observed_unix':now,'supported':False,'SM':None,'memory':None,'framebuffer_MiB':int(fields[9]),'pid':int(pid),'raw':line.rstrip(),'missing_reason':str(missing),'fixture_fault_injected':fixture and line!=original_line}
                        if sample['framebuffer_MiB']>3072:raise MemoryError('External GPU memory exceeded3GiB')
                        trace.write(json.dumps(sample,separators=(',',':'))+'\n');trace.flush();samples.append(sample)
                        continue
                after=process_identity(pid)
                if {k:after[k] for k in ('uid','start_ticks')}!=allowed[pid]:raise RuntimeError('External PID birth changed during fallback')
                sample={'observed_unix':now,'supported':True,'SM':row['SM'],'memory':row['memory'],'framebuffer_MiB':row['framebuffer_MiB'],'pid':row['pid'],'raw':line.rstrip(),'identity':allowed[pid]}
                if recovered:sample['fallback']=recovered
                if fixture and line!=original_line:sample['fixture_fault_injected']=True;sample['original_sensor_raw']=original_line.rstrip()
                consecutive=validate_foreign_sample(sample,time.time(),consecutive)
                if sample['framebuffer_MiB']>3072:raise MemoryError('External GPU memory exceeded3GiB')
                if state and now-state['observed_unix']>5:raise RuntimeError('Load monitoring gap exceeded5seconds')
                if trace.tell()>8*2**20:raise ValueError('Bounded raw telemetry exceeded8MiB')
                trace.write(json.dumps(sample,separators=(',',':'))+'\n');trace.flush();samples.append(sample)
                temporary=state_path.with_suffix('.partial');temporary.write_text(json.dumps(sample),encoding='utf-8');os.replace(temporary,state_path)
                with lock:state.update(sample)
        except BaseException as error:
            with lock:violations.append({'type':type(error).__name__,'error':str(error),'at':time.time()})
    reader=threading.Thread(target=pump,name='owned-unit-pmon-reader',daemon=True);reader.start();child=None;worker_began=None;worker_ended=None;returncode=1
    try:
        ready=time.monotonic()
        while not state:
            if violations or pmon.poll() is not None or time.monotonic()-ready>5:raise RuntimeError('No valid initial external-load observation')
            time.sleep(.05)
        worker_began=time.time();child=subprocess.Popen(worker)
        while child.poll() is None:
            with lock:current=dict(state);errors=list(violations)
            if errors or time.time()-current.get('observed_unix',0)>5 or time.time()>ticket['deadline_unix']-5:
                raise RuntimeError('Shared monitor or finite deadline failed; exit only owned unit')
            time.sleep(.1)
        worker_ended=time.time();returncode=child.returncode
        # A final reported interval must cover the worker's actual exit.
        until=time.monotonic()+4
        while state.get('observed_unix',0)<worker_ended and time.monotonic()<until and not violations:time.sleep(.05)
        if state.get('observed_unix',0)<worker_ended:raise RuntimeError('Final external-load interval missing')
    except BaseException as error:
        violations.append({'type':type(error).__name__,'error':str(error),'at':time.time()});returncode=1
        if child is not None and child.poll() is None:
            child.terminate()
            try:child.wait(timeout=2)
            except subprocess.TimeoutExpired:child.kill();child.wait(timeout=2)
    finally:
        done.set()
        if pmon.poll() is None:pmon.terminate()
        pmon.wait(timeout=3);reader.join(timeout=3);trace.flush();os.fsync(trace.fileno());trace.close()
        raw_trace.flush();os.fsync(raw_trace.fileno());raw_trace.close()
        if backend is not None:backend.close()
        covered=bool(samples and worker_began is not None and worker_ended is not None and samples[0]['observed_unix']<=worker_began and samples[-1]['observed_unix']>=worker_ended)
        gaps=[b['observed_unix']-a['observed_unix'] for a,b in zip(samples,samples[1:])]
        result={'schema':1,'GPU':GPU,'limits':LIMITS,'external_identity':allowed,'complete':returncode==0 and not violations and covered,'coverage':1. if covered and not violations else 0.,'maximum_gap_seconds':max(gaps,default=0),'violations':violations,'samples':len(samples),'worker_began_unix':worker_began,'worker_ended_unix':worker_ended,'elapsed_seconds':time.monotonic()-started,'CPU_readonly_fixture':fixture,'GPU_work':not fixture,'raw_trace_sha256':hashlib.sha256(trace_path.read_bytes()).hexdigest(),'raw_trace_bytes':trace_path.stat().st_size,'raw_trace_relative':'packet/shared-load-trace.jsonl','trace_coverage_method':'Every valid pmon interval since the previous observation covers the worker from before launch through after exit; any interval gap>5seconds fails closed. Sample frequency is not substituted for coverage.'}
        result.update(trace_metrics(samples,worker_began,worker_ended))
        result['complete']=returncode==0 and not violations and result['coverage']>=.99 and result['maximum_gap_seconds']<=5
        result['raw_sensor_trace_sha256']=hashlib.sha256((ROOT/'shared-load-raw.jsonl').read_bytes()).hexdigest()
        result['CPU_fixture_faults_injected']=sorted(injected) if fixture else []
        result['trace_coverage_method']='Supported intervals cover the worker; unrecovered utilization intervals subtract actual duration and enter median/p95 with100pct upper bounds, never zero. Typed fallbacks carry original raw token, exact PID and same-window NVML timestamps. Valid-sample gap remains<=5seconds; coverage remains>=99pct.'
        (ROOT/'shared-load-summary.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
        if violations:print(json.dumps({'shared_monitor_failure':violations}),file=sys.stderr,flush=True)
    if fixture and result['complete']:
        # Keep only the CPU fixture MainPID alive for the exact fenced-stop test.
        time.sleep(40)
    raise SystemExit(returncode)
if __name__=='__main__':main()
