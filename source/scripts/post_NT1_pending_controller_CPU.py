"""Post the pre-executor controller gap once, only at a reconciled idle boundary."""
from pathlib import Path
import sys
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote

def post(ordinal='002'):
 state_path=R/'research/autonomy/state.json';state=read_json(state_path)
 if state.get('active_job') or state.get('active_run_id'):raise ValueError('Accounting adjustment requires a reconciled idle boundary')
 validate_no_unreconciled_remote(R,state)
 phase=state['forward_phases']['NT1']
 if state['controller_thread_id']!='00000000-0000-0000-0000-fcbc2c63864c':raise ValueError('Sole controller differs')
 folder=R/'research/autonomy/activations/NT1-TR17B-tactical-20261109'
 if not isinstance(ordinal,str) or len(ordinal)!=3 or not ordinal.isdigit() or not 2<=int(ordinal)<=99:raise ValueError('Unknown controller gap receipt')
 pending=folder/f'PENDING_CONTROLLER_CPU_{ordinal}.json';row=read_json(pending)
 source=R/row['start_evidence']['path']
 if sha256(source)!=row['start_evidence']['sha256']:raise ValueError('Original gap boundary receipt changed')
 key='pre_finite_executor_gap_'+ordinal;ledger=phase.setdefault('controller_CPU_adjustments',{})
 receipt=folder/f'POSTED_CONTROLLER_CPU_{ordinal}.json'
 if key not in ledger:
  seconds=row['conservative_CPU_seconds_to_post']
  if abs(seconds-(row['window_end_unix']-row['window_start_unix']))>1e-6:raise ValueError('Gap duration differs')
  before=state['budget_used']['cpu_job_wall_hours'];after=before+seconds/3600
  charged={'at':utcnow(),'charge_id':key,'measured_conservative_CPU_seconds':seconds,
   'pending_receipt':{'path':pending.relative_to(R).as_posix(),'sha256':sha256(pending)},
   'cpu_job_wall_hours_before':before,'cpu_job_wall_hours_after':after,
   'original_pending_receipt_preserved':True,'charged_exactly_once':True,'new_raw_or_scientific_credit':0}
  # The state marker and charge commit atomically. If interrupted before the
  # external receipt is written, another invocation only materializes it.
  ledger[key]=charged;state['budget_used']['cpu_job_wall_hours']=after;state['updated_at']=utcnow()
  atomic_json(state_path,state)
 charged=ledger[key]
 if receipt.exists() and read_json(receipt)!=charged:raise ValueError('Immutable posted receipt differs')
 if not receipt.exists():atomic_json(receipt,charged)
 return {'posted':True,'seconds':charged['measured_conservative_CPU_seconds'],
  'receipt':{'path':receipt.relative_to(R).as_posix(),'sha256':sha256(receipt)}}

if __name__=='__main__':print(post())
