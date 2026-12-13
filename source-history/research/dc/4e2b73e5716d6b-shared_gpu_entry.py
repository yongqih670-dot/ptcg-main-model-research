"""One load reader contained in the same finite owned engineering unit."""
import hashlib,json,os,signal,subprocess,sys,threading,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from shared_gpu_policy import GPU,LIMITS,parse_pmon,statistics,validate_foreign_sample,require_authorization
ROOT=Path(__file__).resolve().parent

def process_identity(pid):
    path=Path('/proc')/str(pid);text=(path/'stat').read_text()
    return {'uid':path.stat().st_uid,'start_ticks':int(text.rsplit(')',1)[1].split()[19]),'cgroup':(path/'cgroup').read_text()}

def main():
    ticket=json.loads((ROOT.parent/'ticket.json').read_text());fixture=sys.argv[1:]==['--cpu-monitor-fixture']
    if fixture:
        if ticket['kind']!='CPU' or ticket['GPU_index'] is not None or ticket['maximum_seconds']>45 or os.environ.get('CUDA_VISIBLE_DEVICES')!='':
            raise ValueError('CPU monitor fixture must hide CUDA and remain finite')
        proposal=json.loads((ROOT/'GPU_SHARED_PROPOSAL.json').read_text())
        (ROOT/'fixture-start.json').write_text(json.dumps({'pid':os.getpid(),'uid':os.getuid(),'GPU_work':False,'optimizer_steps':0,'CUDA_visible':os.environ.get('CUDA_VISIBLE_DEVICES'),'at_unix':time.time()}))
        worker=[sys.executable,'-I','-B','-c','import time;time.sleep(12)']
    else:
        proposal=require_authorization(ROOT)
        if ticket['kind']!='GPU' or ticket['GPU_index']!=5 or ticket['GPU_uuid']!=GPU['uuid'] or sys.argv[1]!='checkpoint_watchdog.py':
            raise ValueError('Only exact GPU5 frozen engineering worker')
        worker=[sys.executable,'-I','-B',str(ROOT/sys.argv[1]),*sys.argv[2:]]
    allowed=proposal['observed_basis']['external_processes']
    if len(allowed)!=1:raise ValueError('One fully bound external process required')
    state_path=ROOT/'shared-load-latest.json';trace_path=ROOT/'shared-load-trace.jsonl'
    samples=[];violations=[];state={};lock=threading.Lock();done=threading.Event();started=time.monotonic()
    pmon=subprocess.Popen(['nvidia-smi','pmon','-i','5','-s','um','-d','1'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,bufsize=1)
    trace=trace_path.open('x',encoding='utf-8')
    def pump():
        consecutive=0
        try:
            for line in pmon.stdout:
                if done.is_set():break
                if line.startswith('#') or not line.strip():continue
                fields=line.split()
                if len(fields)<12 or fields[0]!='5' or not fields[1].isdigit():raise ValueError('Unsupported pmon row')
                pid=fields[1]
                try:identity=process_identity(pid)
                except FileNotFoundError:
                    if pid in allowed:raise RuntimeError('Frozen external process disappeared')
                    continue
                if ticket['unit'] in identity['cgroup'].strip().split('/'):continue
                if pid not in allowed or {k:identity[k] for k in ('uid','start_ticks')}!=allowed[pid]:raise RuntimeError('External process identity changed')
                row=parse_pmon(line);now=time.time()
                sample={'observed_unix':now,'supported':True,'SM':row['SM'],'memory':row['memory'],'framebuffer_MiB':row['framebuffer_MiB'],'pid':row['pid'],'raw':line.rstrip()}
                consecutive=validate_foreign_sample(sample,now,consecutive)
                if sample['framebuffer_MiB']>3072:raise MemoryError('External GPU memory exceeded3GiB')
                if samples and now-samples[-1]['observed_unix']>5:raise RuntimeError('Load monitoring gap exceeded5seconds')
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
        covered=bool(samples and worker_began is not None and worker_ended is not None and samples[0]['observed_unix']<=worker_began and samples[-1]['observed_unix']>=worker_ended)
        gaps=[b['observed_unix']-a['observed_unix'] for a,b in zip(samples,samples[1:])]
        result={'schema':1,'GPU':GPU,'limits':LIMITS,'external_identity':allowed,'complete':returncode==0 and not violations and covered,'coverage':1. if covered and not violations else 0.,'maximum_gap_seconds':max(gaps,default=0),'violations':violations,'samples':len(samples),'worker_began_unix':worker_began,'worker_ended_unix':worker_ended,'elapsed_seconds':time.monotonic()-started,'CPU_readonly_fixture':fixture,'GPU_work':not fixture,'raw_trace_sha256':hashlib.sha256(trace_path.read_bytes()).hexdigest(),'raw_trace_bytes':trace_path.stat().st_size,'raw_trace_relative':'packet/shared-load-trace.jsonl','trace_coverage_method':'Every valid pmon interval since the previous observation covers the worker from before launch through after exit; any interval gap>5seconds fails closed. Sample frequency is not substituted for coverage.'}
        if samples:result.update(foreign_SM=statistics([x['SM'] for x in samples]),foreign_memory=statistics([x['memory'] for x in samples]),foreign_framebuffer_MiB_max=max(x['framebuffer_MiB'] for x in samples))
        (ROOT/'shared-load-summary.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
        if violations:print(json.dumps({'shared_monitor_failure':violations}),file=sys.stderr,flush=True)
    raise SystemExit(returncode)
if __name__=='__main__':main()
