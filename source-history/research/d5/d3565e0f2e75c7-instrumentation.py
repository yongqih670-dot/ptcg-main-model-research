"""Common baseline/candidate host instrumentation; no import-time side effects.

Pure function wrappers use the existing exclusive Timer. Counts and nested
host spans do not assert CUDA kernel time or attribute driver residual to I/O.
Call install on isolated imported modules, never live production modules.
"""
from functools import wraps
from contextlib import contextmanager
import time

TARGETS={
 'server_workspace':{'logical_bytes':'capacity_tree_enumeration','owned_root':'capacity_ownership_metadata','admit':'capacity_gate_total'},
 'training_control':{},
 'archive_state':{'advance_state':'archive_state_validation_and_assembly'},
 'framework_v2_training':{'advance_native_state':'save_journal_and_ACK_preparation','pending_digests':'save_pending_reference_plan','semantic_digest':'save_full_semantic_hash'},
 'tr17_rl_core':{'merged_scores':'action_mapping_and_live_gather'},
}
@contextmanager
def install(modules,timer):
    restored=[]
    def wrap(owner,name,label):
        original=getattr(owner,name)
        @wraps(original)
        def measured(*a,**k):
            with timer.span(label):return original(*a,**k)
        setattr(owner,name,measured);restored.append((owner,name,original,measured))
    try:
        for name,functions in TARGETS.items():
            module=modules.get(name)
            if module:
                for fn,label in functions.items():wrap(module,fn,label)
        if 'training_control' in modules:
            c=modules['training_control'].TrainingControl
            wrap(c,'event','control_event_enumeration_publication');wrap(c,'request','control_request_identity_validation')
        if 'tr17_outbox' in modules:
            wrap(modules['tr17_outbox'].TR17Outbox,'queue_recovery','outbox_reference_graph_queue')
        yield
    finally:
        for owner,name,original,measured in reversed(restored):
            if getattr(owner,name) is not measured:raise RuntimeError('Instrumentation owner replaced while active')
            setattr(owner,name,original)
def calibrate(timer,iterations=1000):
    if not 1<=iterations<=10000:raise ValueError('Bounded calibration required')
    started=time.monotonic()
    for _ in range(iterations):
        with timer.span('instrumentation_calibration'):pass
    return {'iterations':iterations,'wall_seconds':time.monotonic()-started,'not_a_performance_result':True}
