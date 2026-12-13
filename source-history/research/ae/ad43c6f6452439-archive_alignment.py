"""Align durable cadence with a real ACK after a long synchronous transfer.

Never changes an existing timestamp or checkpoint. Both measured variants
publish another genuine same-state generation and fully ACK its references.
"""
import math

def after_drain(elapsed,publish,outbox,drain,keepalive,mark_reliable,threshold_seconds=120):
 if not math.isfinite(elapsed) or elapsed<0 or not math.isfinite(threshold_seconds) or threshold_seconds<0:raise ValueError('Invalid measured archive duration')
 if elapsed<threshold_seconds:return None
 point=publish()
 receipt=drain(outbox,keepalive)
 if outbox.pending()['pending_objects']:raise ValueError('Aligned durable generation lacks full ACK')
 mark_reliable()
 return {'new_generation':point['framework_v2']['generation'],'trigger_archive_seconds':elapsed,'threshold_seconds':threshold_seconds,'actual_full_ACK':receipt,'same_state_no_optimizer_or_RNG_operation':True}
