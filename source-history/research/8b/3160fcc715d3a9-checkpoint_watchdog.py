"""Independent owned-process watchdog for800s reliable full-ACK completion.

Preparation before the first new commit has the finite service deadline. No
optimizer is admitted before that first commit. This clock never resets on
cold-child creation or ordinary progress, only on completed reliable ACKs.
"""
import json,os,signal,subprocess,sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import runtime as r
r.live()
if sys.argv[1:]==['--negative-fixture']:
 if r.TICKET['kind']!='CPU' or r.TICKET['maximum_seconds']>300:raise ValueError('Only finite CPU negative fixture allowed')
 command=[sys.executable,'-I','-B','-c','import time;time.sleep(60)']
elif sys.argv[1:]==['--control-preaccept']:
 if r.TICKET.get('control_preaccept') is not True:raise ValueError('Bounded preaccept ticket required')
 command=[sys.executable,'-I','-B',str(r.ROOT/'control_preaccept_worker.py'),'B','candidate']
else:command=[sys.executable,'-I','-B',str(r.ROOT/'full_worker.py'),*sys.argv[1:]]
child=subprocess.Popen(command,start_new_session=True)
stamp=r.ROOT/r.TICKET['case']/'reliable-ACK.json';last=None;generation=-1
group=Path('/sys/fs/cgroup')/Path(Path('/proc/self/cgroup').read_text().strip().split('::')[-1]).relative_to('/')
peak_RSS=0;resource_samples=0;last_resource_publish=0.;exited_RSS_process_races=0
def sample_RSS():
 global peak_RSS,resource_samples,last_resource_publish,exited_RSS_process_races
 total=0
 for pid in (group/'cgroup.procs').read_text().split():
  try:
   proc=Path('/proc')/pid
   if r.TICKET['unit'] not in (proc/'cgroup').read_text():raise ValueError('RSS process outside owned unit')
   resident=int((proc/'statm').read_text().split()[1]);total+=resident*os.sysconf('SC_PAGE_SIZE')
  except (FileNotFoundError,ProcessLookupError):exited_RSS_process_races+=1
 peak_RSS=max(peak_RSS,total);resource_samples+=1
 if time.monotonic()-last_resource_publish>5:
  target=r.ROOT/'watchdog-resource-peak.json';temporary=target.with_suffix('.partial')
  temporary.write_text(json.dumps({'peak_owned_process_RSS_bytes':peak_RSS,'samples':resource_samples,'sample_interval_seconds':.5,'cgroup_memory_is_separate':True,'exited_process_races':exited_RSS_process_races}));os.replace(temporary,target);last_resource_publish=time.monotonic()
def stop_owned_child_group(child):
 if child.poll() is not None:return
 try:
  if os.getpgid(child.pid)!=child.pid:raise ValueError('Owned child process-group identity changed')
  os.killpg(child.pid,signal.SIGKILL)
 except ProcessLookupError:
  pass  # Kernel confirms that the owned task/group has already exited.

try:
 while child.poll() is None:
  sample_RSS()
  reason=None
  if time.time()>r.TICKET['deadline_unix']-5:reason='finite service deadline'
  if stamp.exists():
   value=json.loads(stamp.read_text())
   if value['run_id']!=r.TICKET['case'] or value['unit']!=r.TICKET['unit'] or value['invocation']!=os.environ['INVOCATION_ID']:raise ValueError('Reliable clock identity differs')
   if value['generation']<generation:raise ValueError('Reliable generation regressed')
   if last is not None and value['generation']==generation and value['completed_monotonic']!=last:raise ValueError('Clock changed without a new complete ACK')
   last=value['completed_monotonic'];generation=value['generation']
   if not 0<=time.monotonic()-last<=800:reason='800s reliable full-ACK completion bound'
  if reason:
   (r.ROOT/'watchdog-failure.json').write_text(json.dumps({'reason':reason,'last_completed_monotonic':last,'observed_monotonic':time.monotonic(),'owned_child_pid':child.pid,'science_credit':0},indent=2))
   stop_owned_child_group(child)
   child.wait(timeout=5);raise RuntimeError(reason)
  time.sleep(.5)
 code=child.wait(timeout=5)
 sample_RSS()
 (r.ROOT/'watchdog-terminal.json').write_text(json.dumps({'child_returncode':code,'reliable_maximum_seconds':800,'last_generation':generation,'same_unit':r.TICKET['unit'],'no_clock_reset_during_cold_restore':True,'peak_owned_process_RSS_bytes':peak_RSS,'RSS_samples':resource_samples,'exited_process_races':exited_RSS_process_races,'sample_interval_seconds':.5,'science_credit':0},indent=2))
 raise SystemExit(code)
finally:
 if child.poll() is None:
  stop_owned_child_group(child)
  child.wait(timeout=5)
