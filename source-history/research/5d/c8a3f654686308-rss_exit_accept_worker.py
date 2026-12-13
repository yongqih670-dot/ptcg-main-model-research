"""Real Linux proc exit/ESRCH, exact sampler and group-cleanup CPU acceptance."""
import ast,contextlib,errno,io,json,os,signal,subprocess,sys,time,types
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import runtime as r
torch=r.bind('baseline');live=r.live();r.guard(90)
if r.TICKET['kind']!='CPU' or r.TICKET['GPU_index'] is not None or torch.cuda.is_available() or r.TICKET['maximum_seconds']!=300:raise ValueError('Exact CPU-only process-exit difference role')
from ptcg_lab.io import atomic_json
work=r.ROOT/r.TICKET['case'];work.mkdir();group=Path(live['cgroup'])
PAGE=os.sysconf('SC_PAGE_SIZE');checks=[];events=[];children=[];began=time.monotonic()

def namespace(path):
 tree=ast.parse(path.read_bytes());names={'sample_RSS','stop_owned_child_group'}
 nodes=[x for x in tree.body if isinstance(x,ast.FunctionDef) and x.name in names]
 ns={'Path':Path,'os':os,'time':time,'json':json,'signal':signal,'r':r,'group':group,'peak_RSS':0,'resource_samples':0,'last_resource_publish':0.,'exited_RSS_process_races':0}
 exec(compile(ast.Module(body=nodes,type_ignores=[]),str(path),'exec'),ns)
 return ns
old=namespace(r.ROOT/'original_checkpoint_watchdog.py');new=namespace(r.ROOT/'checkpoint_watchdog.py')

def spawn():
 child=subprocess.Popen([sys.executable,'-I','-B','-c',"import os,sys,time; payload=bytearray(8*1024*1024); print('READY',flush=True); sys.stdin.read()"],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,start_new_session=True)
 children.append(child)
 if child.stdout.readline().strip()!='READY':raise ValueError('Owned child startup')
 proc=Path('/proc')/str(child.pid)
 if proc.stat().st_uid!=os.getuid() or r.TICKET['unit'] not in (proc/'cgroup').read_text():raise ValueError('Child ownership/cgroup')
 return child

class ReadProof:
 def __init__(self,stream,record):self.stream=stream;self.record=record
 def __enter__(self):return self
 def __exit__(self,*args):self.stream.close()
 def read(self,*args,**kwargs):
  try:return self.stream.read(*args,**kwargs)
  except OSError as error:
   self.record.update(actual_kernel_errno=error.errno,actual_kernel_exception=type(error).__name__)
   raise

def proc_read_exit(ns,field):
 child=spawn();proc=Path('/proc')/str(child.pid);ticks=(proc/'stat').read_text().rsplit(')',1)[1].split()[19]
 ns['sample_RSS']();peak_before=ns['peak_RSS'];counter_before=ns['exited_RSS_process_races']
 real_open=io.open;record={'pid':child.pid,'start_ticks':ticks,'field':field,'actual_owned_unit':r.TICKET['unit'],'coordinated_real_exit':True};fired=False
 def hook(path,*args,**kwargs):
  nonlocal fired
  opened=real_open(path,*args,**kwargs)
  if str(path)==str(proc/field) and not fired:
   fired=True
   assert (proc/'stat').read_text().rsplit(')',1)[1].split()[19]==ticks
   assert r.TICKET['unit'] in (proc/'cgroup').read_text()
   child.terminate();child.wait(timeout=3)
   return ReadProof(opened,record)
  return opened
 error=None
 try:
  io.open=hook
  try:ns['sample_RSS']()
  except BaseException as caught:error=caught
 finally:io.open=real_open
 assert fired and child.returncode is not None and not proc.exists()
 record.update(sampler_exception=None if error is None else type(error).__name__,prior_RSS_peak_bytes=peak_before,retained_RSS_peak_bytes=ns['peak_RSS'],new_exited_races=ns['exited_RSS_process_races']-counter_before)
 events.append(record);return error,record

try:
 # Hold a genuine proc fd across reaping an actually owned child. Linux's
 # real read(2) produces ESRCH; no fabricated exception is supplied here.
 error,record=proc_read_exit(old,'statm')
 assert isinstance(error,ProcessLookupError) and record['actual_kernel_errno']==errno.ESRCH
 checks.append('Original frozen sampler reproduces actual Linux ESRCH from statm fd after owned child reaping')
 for i in range(20):
  error,record=proc_read_exit(new,'statm')
  assert error is None and record['actual_kernel_errno']==errno.ESRCH and record['new_exited_races']>=1
  assert record['retained_RSS_peak_bytes']>=record['prior_RSS_peak_bytes']
 checks.append('20 genuine Linux statm ESRCH exits handled; diagnostic counter increases and prior peak never falls')
 error,record=proc_read_exit(new,'cgroup')
 assert error is None and record['new_exited_races']>=1
 checks.append('Actual exit during cgroup read is handled with no foreign-identity bypass')
 # Permission denial, malformed statm and foreign membership remain failures.
 # These negative API fault injections are explicitly synthetic; they do not
 # chmod proc files, touch another process or weaken any source guard.
 target=Path('/proc')/str(os.getpid());real_open=io.open
 for label,field,exception,text in [('permission','statm',PermissionError(errno.EACCES,'synthetic denied'),None),('malformed_RSS','statm',None,'invalid'),('foreign_cgroup','cgroup',None,'0::/synthetic/foreign.service\n')]:
  def inject(path,*args,**kwargs):
   if str(path)==str(target/field):
    if exception is not None:raise exception
    return io.StringIO(text)
   return real_open(path,*args,**kwargs)
  caught=None
  try:
   io.open=inject
   try:new['sample_RSS']()
   except BaseException as error:caught=error
  finally:io.open=real_open
  assert caught is not None and not isinstance(caught,(FileNotFoundError,ProcessLookupError))
  checks.append('Synthetic '+label+' still fails closed: '+type(caught).__name__)
 # Both cleanup call sites use an identical, separately importable helper.
 import process_exit_guard
 helper_ast=next(x for x in ast.parse((r.ROOT/'process_exit_guard.py').read_bytes()).body if isinstance(x,ast.FunctionDef))
 watchdog_ast=next(x for x in ast.parse((r.ROOT/'checkpoint_watchdog.py').read_bytes()).body if isinstance(x,ast.FunctionDef) and x.name=='stop_owned_child_group')
 assert ast.dump(helper_ast)==ast.dump(watchdog_ast)
 child=spawn();assert os.getpgid(child.pid)==child.pid
 process_exit_guard.stop_owned_child_group(child);assert child.wait(timeout=3)==-signal.SIGKILL
 checks.append('Actual own child process group is killed; no other service is signaled')
 child=spawn();original_poll=child.poll
 def poll_exit():
  child.poll=original_poll
  child.terminate();child.wait(timeout=3);return None
 child.poll=poll_exit
 process_exit_guard.stop_owned_child_group(child);child.poll=original_poll
 assert child.returncode is not None
 checks.append('Actual getpgid ESRCH after poll/exit race is harmless')
 child=spawn();real_getpgid=os.getpgid;real_killpg=os.killpg;called=[]
 try:
  os.getpgid=lambda pid:child.pid+1000000
  os.killpg=lambda pid,sig:called.append((pid,sig))
  try:process_exit_guard.stop_owned_child_group(child)
  except ValueError:pass
  else:raise AssertionError('Foreign group accepted')
  assert not called
 finally:os.getpgid=real_getpgid;os.killpg=real_killpg;child.terminate();child.wait(timeout=3)
 checks.append('Synthetic changed group identity rejects before any signal')
 # A GPU identity read failure is still fatal; retain its original XML rather
 # than losing that frame. This is explicitly a synthetic GPU XML fixture
 # with a real CPU child; it performs no CUDA allocation or measurement.
 import idle_gpu_sensor as sensor
 child=spawn();proc=Path('/proc')/str(child.pid);real_run=sensor.subprocess.run
 xml="<nvidia_smi_log><driver_version>615.71.09</driver_version><gpu><uuid>GPU-00000000-0000-0000-0000-12b9377cbe7e</uuid><product_name>NVIDIA GeForce RTX 4090 D</product_name><fb_memory_usage><total>49140 MiB</total><free>48000 MiB</free></fb_memory_usage><processes><process_info><pid>"+str(child.pid)+"</pid><type>C</type><used_memory>1 MiB</used_memory></process_info></processes></gpu></nvidia_smi_log>"
 fired=False
 def identity_exit(path,*args,**kwargs):
  global fired
  opened=real_open(path,*args,**kwargs)
  if str(path)==str(proc/'stat') and not fired:
   fired=True;child.terminate();child.wait(timeout=3)
  return opened
 try:
  sensor.subprocess.run=lambda *args,**kwargs:types.SimpleNamespace(returncode=0,stdout=xml,stderr='')
  io.open=identity_exit;raw=sensor.capture()
 finally:sensor.subprocess.run=real_run;io.open=real_open
 assert raw['xml']==xml and raw['identity_errors'][str(child.pid)]=='ProcessLookupError'
 try:sensor.interpret(raw,r.TICKET['unit'])
 except RuntimeError:pass
 else:raise AssertionError('Unknown GPU identity imputed as no foreign process')
 atomic_json(work/'synthetic_GPU_identity_ESRCH_raw_retention.json',{'scope':'SYNTHETIC_XML_WITH_REAL_CPU_PROCESS_EXIT_NOT_GPU_MEASUREMENT','raw':raw,'interpret_rejected':True})
 checks.append('Actual proc-stat ESRCH retains synthetic raw XML and still rejects unknown GPU identity; no imputation')
 # Real sustained owned-process churn, sampled at the exact production .5s
 # interval, under this unit's CPU/memory/cgroup limits.
 pending=[];deadline=time.monotonic()+45;next_sample=0.;spawned=0;stress_samples=0;peak_before=new['peak_RSS']
 with (work/'actual_owned_process_churn_RSS.jsonl').open('x') as stream:
  while time.monotonic()<deadline:
   r.guard(20)
   for c in pending[:]:
    if c.poll() is not None:c.wait();pending.remove(c)
   while len(pending)<8 and time.monotonic()<deadline:
    c=subprocess.Popen([sys.executable,'-I','-B','-c','x=bytearray(1024*1024)'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True);pending.append(c);children.append(c);spawned+=1
   if time.monotonic()>=next_sample:
    new['sample_RSS']();stress_samples+=1;next_sample=time.monotonic()+.5
    stream.write(json.dumps({'at_monotonic':time.monotonic(),'peak_RSS_bytes':new['peak_RSS'],'exited_process_races':new['exited_RSS_process_races'],'sample':stress_samples})+'\n');stream.flush()
   time.sleep(.005)
 for c in pending:c.wait(timeout=3)
 assert stress_samples>=75 and spawned>=100 and new['peak_RSS']>=peak_before
 checks.append('Actual45s Linux owned-process churn passes exact .5s RSS sampler with monotone peak')
 atomic_json(work/'real_proc_exit_events.json',{'events':events,'kernel':os.uname().release,'coordinated_faults_are_actual_kernel_reads':True,'all_signaled_children_created_by_this_fixture':True})
 r.write_summary({'status':'PASS','scope':'ACTUAL_CPU_PROCESS_EXIT_RSS_AND_GROUP_DIFFERENCE','checks':checks,'old_real_kernel_ESRCH_reproduced':True,'new_real_ESRCH_statm_cases':20,'actual_cgroup_exit_case_passed':True,'actual45s_churn_spawned':spawned,'actual45s_churn_samples':stress_samples,'RSS_peak_bytes':new['peak_RSS'],'exited_RSS_process_races_recorded':new['exited_RSS_process_races'],'real_proc_exit_events_sha256':r.sha(work/'real_proc_exit_events.json'),'actual_churn_trace_sha256':r.sha(work/'actual_owned_process_churn_RSS.jsonl'),'candidate_watchdog_sha256':r.sha(r.ROOT/'checkpoint_watchdog.py'),'candidate_process_guard_sha256':r.sha(r.ROOT/'process_exit_guard.py'),'candidate_sensor_sha256':r.sha(r.ROOT/'idle_gpu_sensor.py'),'full_model_PPO_native_and_RNG_code_not_executed':True,'GPU_work':False,'new_optimizer_steps':0,'actual_wall_seconds':time.monotonic()-began,'science_credit':0})
finally:
 for c in children:
  if c.poll() is None:c.terminate()
  c.wait(timeout=3)
