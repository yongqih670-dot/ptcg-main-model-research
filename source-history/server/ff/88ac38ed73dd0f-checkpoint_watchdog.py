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
else:command=[sys.executable,'-I','-B',str(r.ROOT/'full_worker.py'),*sys.argv[1:]]
child=subprocess.Popen(command,start_new_session=True)
stamp=r.ROOT/r.TICKET['case']/'reliable-ACK.json';last=None;generation=-1
try:
 while child.poll() is None:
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
   if child.poll() is None and os.getpgid(child.pid)==child.pid:os.killpg(child.pid,signal.SIGKILL)
   child.wait(timeout=5);raise RuntimeError(reason)
  time.sleep(.5)
 code=child.wait(timeout=5)
 (r.ROOT/'watchdog-terminal.json').write_text(json.dumps({'child_returncode':code,'reliable_maximum_seconds':800,'last_generation':generation,'same_unit':r.TICKET['unit'],'no_clock_reset_during_cold_restore':True,'science_credit':0},indent=2))
 raise SystemExit(code)
finally:
 if child.poll() is None:
  if os.getpgid(child.pid)==child.pid:os.killpg(child.pid,signal.SIGKILL)
  child.wait(timeout=5)
