"""Bounded reconnect to one existing PB1 invocation; never initialize/start."""
import time,uuid
from pathlib import Path

SPEC={'schema':1,'maximum_reconnects':3,'disconnect_grace_seconds':180}
SAFE={'status','clock_status','read_file','archive_pending','archive_chunk','archive_ack','archive_final'}

def admitted(manifest):
    if manifest.get('PB1_transport_reconnect')!=SPEC or manifest.get('new_diagnostic_identity')!='PB1':
        return False
    from .pb1_scope import validate_remote
    validate_remote(manifest['TR13_runtime_scope'],manifest['mode'],'PB1')
    scope=manifest['active_clock_scope']
    return (0<scope['execution_limit_seconds']<=28800 and 0<scope['hard_window_seconds']<=86400
            and scope['hard_deadline_unix']<=scope['job_started_unix']+86400)

class ReconnectingStream:
    """Retry only immutable reads and the identical durable ACK on a NEW channel.

    The old channel remains poisoned. No wait credits, job deadlines, lease,
    initialize/start or input mutations can be replayed through this adapter.
    """
    def __init__(self,stream,connect,lease,manifest_sha256,checker_hashes,token,deadline,record):
        self.stream=stream;self.connect=connect;self.lease=lease;self.manifest=manifest_sha256
        self.checkers=checker_hashes;self.token=token;self.deadline=deadline;self.record=record;self.reconnects=0
    def __getattr__(self,name):return getattr(self.stream,name)
    def request(self,operation,body=None,**kwargs):
        try:return self.stream.request(operation,body,**kwargs)
        except (EOFError,OSError,TimeoutError) as failure:
            if operation not in SAFE or kwargs.get('data') is not None:raise
            previous_tokens=[self.token];old=self.stream
            try:old.close()
            except OSError:pass
            last=failure
            while self.reconnects<SPEC['maximum_reconnects'] and time.time()<self.deadline-60:
                self.reconnects+=1;new=None
                candidate=uuid.uuid4().hex
                self.record({'event':'new_channel_attempt','attempt':self.reconnects,'failed_operation':operation,
                             'error':type(last).__name__,'same_run_id':self.lease['run_id']})
                try:
                    new=self.connect()
                    result=new.request('attach_live',{'lease':self.lease,'manifest_sha256':self.manifest,
                        'source_checker_hashes':self.checkers,'previous_tokens':list(previous_tokens),'next_token':candidate})
                    if result.get('identity')!=self.lease['identity'] or result.get('transport_connection_token')!=candidate:
                        raise ValueError('Reconnected invocation/session differs')
                    self.stream=new;self.token=candidate
                    self.record({'event':'same_invocation_attached','attempt':self.reconnects,
                                 'identity':result['identity'],'terminal':result['terminal']})
                    # ACK retry is exactly the pre-existing full-hash local ACK.
                    return new.request(operation,body,**kwargs)
                except (EOFError,OSError,TimeoutError) as error:
                    last=error
                    # Attachment may have committed before its response was lost.
                    # A fresh token on every subsequent endpoint prevents an old
                    # grace waiter from stopping the newly attached controller.
                    previous_tokens.append(candidate)
                    if new is not None:new.close()
                    if self.reconnects<SPEC['maximum_reconnects']:time.sleep(2)
                except BaseException:
                    if new is not None:new.close()
                    raise
            raise RuntimeError('Bounded same-invocation reconnect exhausted; reconcile original lease') from last
    def close(self):return self.stream.close()
