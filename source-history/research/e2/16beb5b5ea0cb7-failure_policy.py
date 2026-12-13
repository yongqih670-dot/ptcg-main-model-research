"""Evidence classification only. Never retries a GPU or erases first error."""
def classify(e):
 required=['native0','full_numeric_restore_checkpoint_monitor_pass','complete_originals_and_ACKs','frozen_timer_complete','measurement_sources_unchanged']
 if any(e.get(k) is False for k in ['numerical_pass','restore_pass','checkpoint_pass','monitor_pass']):return 'C_INVALID_STOP_GPU'
 if e.get('requires_measurement_code_change') or e.get('hard_limit_exceeded'):return 'C_INVALID_STOP_GPU'
 if e.get('archive_or_transport_incomplete') is True:
  return 'B_SAME_TICKET_BOUNDED_COMPLETION_ONLY' if e.get('original_ticket_predeclared_completion') is True and e.get('within_original_hard_limits') is True else 'B_INVALID_STOP_GPU'
 if all(e.get(k) is True for k in required) and e.get('exception_outside_frozen_timer') is True and e.get('report_only') is True:return 'A_HOLD_REPORT_RECONSTRUCTION_ONLY'
 if e.get('admission_failed') is True:return 'D_NOT_ADMITTED'
 return 'UNPROVEN_STOP_GPU'
