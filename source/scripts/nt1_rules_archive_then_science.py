"""Finish the shortened-path CPU audit, admit existing GPU proof, fixed science."""
from pathlib import Path
from datetime import datetime
import argparse,os,sys,subprocess,traceback
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R));sys.path.insert(0,str(R/'scripts'))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.nt1_scope import AUTH
from nt1_science_pipeline import execute,support,main as science
from nt1_control_support import archive_batch,reference
from freeze_NT1_finite_delivery import freeze
from post_NT1_pending_controller_CPU import post
from admit_NT1_public_rule_delta import admit
from forecast_NT1_cost import forecast
B=R/'research/autonomy/activations/NT1-TR17B-tactical-20261109'
F=B/'public-prize-difference-20261109'

def workflow(args):
 post('003');post('004');post(args.gap)
 with support('prepare_short_path_original_byte_delta_audit'):
  freeze(R)
  cfg=archive_batch(R,['20261109T103548Z_nt1-d1-public-rules-cut-001_767de0'],args.archive_sequence)
 run=execute(cfg,args.case_label,1800,False,'NT1 controlled-identity short-path full byte semantic audit; original failed CPU raws retained')
 with support('admit_existing_actual_GPU_delta_and_measure_remaining_fixed_work'):
  admit('20261109T103443Z_nt1-cpu-public-rules-001_44ab77','20261109T103548Z_nt1-d1-public-rules-cut-001_767de0',run)
  forecast(R,read_json(B/'ENGINEERING_RUN_MAP.json'))
 subprocess.run([sys.executable,'-B','-X','utf8',str(R/'scripts/refresh_NT1_continuation.py')],cwd=R,check=True)
 return run

def controlled():
 import msvcrt,psutil
 parser=argparse.ArgumentParser();parser.add_argument('--archive-sequence',default='004');parser.add_argument('--case-label',default='nt1-rules-archive-003');parser.add_argument('--gap',default='005');args=parser.parse_args()
 state=read_json(R/'research/autonomy/state.json');status_path=B/'FINITE_EXECUTION_STATUS.json';old=read_json(status_path)
 if state.get('active_job') or state.get('active_run_id') or old['status']!='needs_diagnosis':raise ValueError('Previous failed audit must be fully closed')
 try:
  proc=psutil.Process(old['pid'])
  if proc.is_running() and abs(proc.create_time()-old['create_time'])<.01:raise ValueError('Previous finite executor remains live')
 except psutil.NoSuchProcess:pass
 prior=F/f'ORIGINAL_RULE_ARCHIVE_FINITE_STOP_{args.gap}.json'
 if prior.exists() and prior.read_bytes()!=status_path.read_bytes():raise ValueError('Original rule-archive stop receipt differs')
 if not prior.exists():prior.write_bytes(status_path.read_bytes())
 with (B/'finite-execution.lock').open('a+b') as lock:
  lock.seek(0);msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
  identity={'pid':os.getpid(),'create_time':psutil.Process().create_time(),'started_at':utcnow(),
   'script_sha256':sha256(Path(__file__)),'authority':AUTH,'sole_controller_thread_id':state['controller_thread_id'],
   'finite_scope':'Short-path CPU archive, existing corrected GPU admission, original D0/D1+100000 each and frozen24150BO3/report/stop'}
  start=datetime.fromisoformat(old['at']).timestamp();end=datetime.fromisoformat(identity['started_at']).timestamp()
  gap={'at':utcnow(),'window_start_unix':start,'window_end_unix':end,'conservative_CPU_seconds_to_post':end-start,
   'already_counted_in_state':False,'no_new_raw_or_scientific_credit':True,
   'basis':'Conservative local diagnosis/repair preparation gap between closed archive executor and new managed finite startup; outside child jobs/support timers.',
   'start_evidence':reference(R,prior),'finite_executor_started_at':identity['started_at'],'post_only_at_idle_boundary_and_once':True}
  pending=B/f'PENDING_CONTROLLER_CPU_{args.gap}.json'
  if pending.exists():raise ValueError('New controller gap receipt already exists; preserve it and diagnose')
  atomic_json(pending,gap);atomic_json(status_path,{**identity,'status':'short_path_archive_acceptance_running'})
  try:
   archive=workflow(args);atomic_json(status_path,{**identity,'status':'science_and_fixed_evaluation_running','corrected_archive_run':archive})
   science();atomic_json(status_path,{**identity,'status':'complete','finished_at':utcnow(),'corrected_archive_run':archive})
  except BaseException as error:
   atomic_json(status_path,{**identity,'status':'needs_diagnosis','at':utcnow(),'error':type(error).__name__+': '+str(error),
    'traceback':traceback.format_exc(),'no_automatic_failed_case_retry_or_positive_parent_rewind':True});raise
  finally:lock.seek(0);msvcrt.locking(lock.fileno(),msvcrt.LK_UNLCK,1)

if __name__=='__main__':controlled()
