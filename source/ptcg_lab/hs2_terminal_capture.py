"""Preserve latest state before the ORIGINAL recovery timeout exits the raw."""
from .io import atomic_json,utcnow


def install(cls):
    original_check=cls.check;original_publish=cls.publish;original_progress=cls.progress

    def progress(self,state,extra=None):
        self._terminal_state_reference=state
        return original_progress(self,state,extra)

    def check(self):
        # Only a single full-state serialization may finish inside the original
        # 740..800s reserve. The original SIGALRM remains armed, no ACK clock is
        # refreshed and this exception always exits before another optimizer.
        if getattr(self,'_terminal_serialization_in_progress',False):return
        try:return original_check(self)
        except TimeoutError:
            state=getattr(self,'_terminal_state_reference',None)
            if state is not None and not getattr(self,'_terminal_capture_attempted',False):
                self._terminal_capture_attempted=True;self._terminal_serialization_in_progress=True
                try:
                    original_publish(self,state,self.model,self.opt,force=True)
                    atomic_json(self.job/'TERMINAL_UNACKED_COMPLETE_STATE.json',{'at':utcnow(),
                        'checkpoint_bundle':self.latest,'original_recovery_timeout_retained':True,
                        'original800s_hard_alarm_not_reset_or_disabled':True,'new_optimizer_steps_during_capture':0,
                        'not_a_reliable_ACK_or_successful_raw':True})
                finally:self._terminal_serialization_in_progress=False
            raise

    cls.progress=progress;cls.check=check
