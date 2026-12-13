"""Common required-archive timing gate and primary-preserving cleanup."""
import math,time
from cpu_scope import save
def cleanup_call(errors,label,call):
 try:return call()
 except BaseException as error:errors.append({'stage':label,'type':type(error).__name__,'error':str(error)})
def required_clock(start_ns,prerequisites):
 required=('originals_verified','archive_durable','application_terminal','session_closed','terminal_proven','cleanup_complete')
 if any(prerequisites.get(k) is not True for k in required) or prerequisites.get('native_exit')!=0:raise ValueError('Mandatory archive/terminal/cleanup incomplete; timer cannot close')
 end_ns=time.monotonic_ns();seconds=(end_ns-start_ns)/1e9
 if not math.isfinite(seconds) or seconds<=0:raise ValueError('Same-controller monotonic timer missing')
 return end_ns,seconds
def record_required_end(path,start_ns,prerequisites,fields):
 end_ns,seconds=required_clock(start_ns,prerequisites)
 marker={**fields,'start_monotonic_ns':start_ns,'end_monotonic_ns':end_ns,'primary_end_to_end_seconds':seconds}
 save(path,marker);return marker
