"""Finite same-unit complete GPU4 compute/graphics inventory monitor."""
import gzip,hashlib,json,os,subprocess,sys,threading,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from shared_gpu_policy import GPU,LIMITS,require_authorization,validate_foreign_sample,trace_metrics
from idle_gpu_sensor import capture,interpret,process_identity
ROOT=Path(__file__).resolve().parent

def main():
 ticket=json.loads((ROOT.parent/'ticket.json').read_text());fixture=sys.argv[1:]==['--cpu-monitor-fixture']
 if fixture:
  if ticket['kind']!='CPU' or ticket['GPU_index'] is not None or ticket['maximum_seconds']>450 or os.environ.get('CUDA_VISIBLE_DEVICES')!='':raise ValueError('Finite CUDA-hidden CPU fixture required')
  proposal=json.loads((ROOT/'GPU_SHARED_PROPOSAL.json').read_text())
  (ROOT/'fixture-start.json').write_text(json.dumps({'pid':os.getpid(),'uid':os.getuid(),'GPU_work':False,'optimizer_steps':0,'CUDA_visible':'','at_unix':time.time()}))
  worker=[sys.executable,'-I','-B','-c','import time;time.sleep(320)']
 else:
  proposal=require_authorization(ROOT)
  if ticket['kind']!='GPU' or (ticket['GPU_index'],ticket['GPU_uuid'])!=(GPU['index'],GPU['uuid']) or sys.argv[1]!='checkpoint_watchdog.py':raise ValueError('Only exact fixed idle GPU4 frozen worker')
  worker=[sys.executable,'-I','-B',str(ROOT/sys.argv[1]),*sys.argv[2:]]
 if proposal['observed_basis']['external_processes']!={}:raise ValueError('Zero foreign processes required')
 trace_path=ROOT/'shared-load-trace.jsonl';sensor_path=ROOT/'idle-gpu-raw.jsonl.gz';state_path=ROOT/'shared-load-latest.json'
 trace=trace_path.open('x',encoding='utf-8');raw_stream=gzip.open(sensor_path,'xb',compresslevel=6)
 samples=[];state={};violations=[];lock=threading.Lock();done=threading.Event();started=time.monotonic()
 def pump():
  try:
   while not done.is_set():
    raw=capture();raw['sample_index']=len(samples)
    raw_stream.write((json.dumps(raw,separators=(',',':'))+'\n').encode());raw_stream.flush()
    if raw_stream.fileobj.tell()>128*2**20:raise ValueError('Bounded lossless XML sensor trace exceeded128MiB')
    sample=interpret(raw,ticket['unit']);sample['sample_index']=raw['sample_index']
    validate_foreign_sample(sample,time.time())
    if state and sample['observed_unix']-state['observed_unix']>5:raise RuntimeError('Monitoring gap exceeded5seconds')
    trace.write(json.dumps(sample,separators=(',',':'))+'\n');trace.flush()
    if trace.tell()>8*2**20:raise ValueError('Parsed trace exceeded8MiB')
    samples.append(sample);temporary=state_path.with_suffix('.partial');temporary.write_text(json.dumps(sample));os.replace(temporary,state_path)
    with lock:state.update(sample)
    done.wait(1)
  except BaseException as error:
   with lock:violations.append({'type':type(error).__name__,'error':str(error),'at':time.time()})
 reader=threading.Thread(target=pump,name='same-unit-idle-GPU4-reader',daemon=True);reader.start()
 child=None;worker_began=None;worker_ended=None;returncode=1
 try:
  ready=time.monotonic()
  while not state:
   if violations or time.monotonic()-ready>5:raise RuntimeError('Complete initial no-foreign GPU4 inventory unavailable')
   time.sleep(.05)
  worker_began=time.time();child=subprocess.Popen(worker)
  while child.poll() is None:
   with lock:current=dict(state);errors=list(violations)
   if errors or time.time()-current.get('observed_unix',0)>5 or time.time()>ticket['deadline_unix']-5:raise RuntimeError('Inventory monitor or finite deadline failed; stop only owned unit')
   time.sleep(.1)
  worker_ended=time.time();returncode=child.returncode;until=time.monotonic()+4
  while state.get('observed_unix',0)<worker_ended and time.monotonic()<until and not violations:time.sleep(.05)
  if state.get('observed_unix',0)<worker_ended:raise RuntimeError('Final complete resource inventory missing')
 except BaseException as error:
  violations.append({'type':type(error).__name__,'error':str(error),'at':time.time()});returncode=1
  if child is not None and child.poll() is None:
   child.terminate()
   try:child.wait(timeout=2)
   except subprocess.TimeoutExpired:child.kill();child.wait(timeout=2)
  if child is not None:worker_ended=time.time()
 finally:
  done.set();reader.join(timeout=4)
  if reader.is_alive():raise RuntimeError('Bounded resource reader did not stop; service cgroup cleanup required')
  trace.flush();os.fsync(trace.fileno());trace.close();raw_stream.close()
  result={'schema':2,'GPU':GPU,'limits':LIMITS,'unit':ticket['unit'],'external_identity':{},'violations':violations,'samples':len(samples),'worker_began_unix':worker_began,'worker_ended_unix':worker_ended,'elapsed_seconds':time.monotonic()-started,'CPU_readonly_fixture':fixture,'GPU_work':not fixture,'CPU_fixture_faults_injected':[],
   'raw_trace_sha256':hashlib.sha256(trace_path.read_bytes()).hexdigest(),'raw_trace_bytes':trace_path.stat().st_size,'raw_trace_relative':'packet/shared-load-trace.jsonl','raw_sensor_trace_sha256':hashlib.sha256(sensor_path.read_bytes()).hexdigest(),'raw_sensor_relative':'packet/idle-gpu-raw.jsonl.gz','raw_sensor_bytes':sensor_path.stat().st_size,
   'trace_coverage_method':'Complete GPU4 XML compute/graphics inventories from before launch through after exit; every process must belong to the exact owned cgroup/UID/birth. Foreign count0 produces empty-set sums; missing utilization is never read or imputed. Freshness5s and actual-duration coverage99pct remain mandatory.'}
  result.update(trace_metrics(samples,worker_began,worker_ended));result['complete']=returncode==0 and not violations and result['coverage']>=.99 and result['maximum_gap_seconds']<=5
  (ROOT/'shared-load-summary.json').write_text(json.dumps(result,indent=2))
  if violations:print(json.dumps({'inventory_monitor_failure':violations}),file=sys.stderr,flush=True)
 if fixture and result['complete']:time.sleep(40)
 raise SystemExit(returncode)
if __name__=='__main__':main()
