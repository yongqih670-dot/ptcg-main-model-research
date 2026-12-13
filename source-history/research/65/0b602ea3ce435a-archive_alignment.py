"""Align durable cadence with a real ACK after a long synchronous transfer.

Never changes an existing timestamp or checkpoint. Both measured variants
publish another genuine same-state generation and fully ACK its references.
"""
import math

class CompletionReserve:
 """Observed whole recovery-save duration, including its actual full ACK.

 Independent maxima from different operation paths must not be summed. The
 original conservative durable reserve remains a lower bound. No clock is
 changed by this estimator, and the independent800s watchdog remains final.
 """
 def __init__(self):self.high_water_seconds=0.
 def observe(self,seconds):
  if type(seconds) not in (float,int) or not math.isfinite(seconds) or seconds<0:raise ValueError('Finite actual complete-save duration required')
  self.high_water_seconds=max(self.high_water_seconds,seconds)
 def estimate(self,durable_reserve):
  if type(durable_reserve) not in (float,int) or not math.isfinite(durable_reserve) or durable_reserve<0:raise ValueError('Finite original durable reserve required')
  return max(durable_reserve,1.3*self.high_water_seconds+30.)

def after_drain(elapsed,publish,outbox,drain,keepalive,mark_reliable,threshold_seconds=120):
 if not math.isfinite(elapsed) or elapsed<0 or not math.isfinite(threshold_seconds) or threshold_seconds<0:raise ValueError('Invalid measured archive duration')
 if elapsed<threshold_seconds:return None
 point=publish()
 receipt=drain(outbox,keepalive)
 if outbox.pending()['pending_objects']:raise ValueError('Aligned durable generation lacks full ACK')
 mark_reliable()
 return {'new_generation':point['framework_v2']['generation'],'trigger_archive_seconds':elapsed,'threshold_seconds':threshold_seconds,'actual_full_ACK':receipt,'same_state_no_optimizer_or_RNG_operation':True}
