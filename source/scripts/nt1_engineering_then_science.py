"""One managed finite executor; serial real acceptance, fixed science and stop."""
from pathlib import Path
import argparse,json,os,subprocess,sys,time,traceback
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R));sys.path.insert(0,str(R/'scripts'))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.nt1_scope import AUTH
from nt1_control_support import engineering_finish,archive_batch
from nt1_science_pipeline import execute,support,verify_delivery,main as science
from admit_NT1_after_engineering import admit
from forecast_NT1_cost import forecast
BASE=R/'research/autonomy/activations/NT1-TR17B-tactical-20261109'

def observed_success(label):
 path=BASE/'case-execution'/f'{label}.json';value=read_json(path)
 if value['exit_code'] or not value.get('run_id') or value.get('status')!='completed':raise ValueError('Previous case did not complete; diagnosis required, never retry failed cases')
 run=R/'runs'/value['run_id']
 from ptcg_lab.remote_lease import validate_no_unreconciled_remote
 validate_no_unreconciled_remote(R,{'remote_job':read_json(run/'remote-job.json')})
 return value['run_id']

def engineering(d0_case,d1_config):
 state=read_json(R/'research/autonomy/state.json');phase=state['forward_phases']['NT1']
 if phase.get('both_arm_acceptance_complete'):
  if not phase.get('engineering_cost_forecast'):forecast(R,read_json(BASE/'ENGINEERING_RUN_MAP.json'))
  return
 cut0=observed_success(d0_case);runs={'D0_origin':cut0,'D0_partial':cut0}
 with support('prepare_D0_complete_engineering_update'):
  cfg=engineering_finish(R,'D0',cut0,'001')
 runs['D0_finish']=execute(cfg,'nt1-d0-native-finish-001',5400,False,'NT1 D0 complete native engineering update and interruption')
 cut1=execute(R/d1_config,'nt1-d1-native-cut-001',5400,False,'NT1 D1 full native numerical and cold recovery acceptance')
 runs.update(D1_origin=cut1,D1_partial=cut1)
 with support('prepare_D1_complete_engineering_update'):
  cfg=engineering_finish(R,'D1',cut1,'001')
 runs['D1_finish']=execute(cfg,'nt1-d1-native-finish-001',5400,False,'NT1 D1 complete native engineering update and interruption')
 path=BASE/'ENGINEERING_RUN_MAP.json'
 if path.exists() and read_json(path)!=runs:raise ValueError('Immutable engineering source map differs')
 if not path.exists():atomic_json(path,runs)
 with support('prepare_complete_two_arm_archive_audit'):
  cfg=archive_batch(R,list(dict.fromkeys(runs.values())),'001')
 archive=execute(cfg,'nt1-both-arms-full-archive-001',1800,False,'NT1 original byte ACK semantic and full recovery audit')
 with support('admit_actual_two_arm_proofs_and_measure_remaining_fixed_cost'):
  admit(R,runs,archive);forecast(R,runs)
 subprocess.run([sys.executable,'-B','-X','utf8',str(R/'scripts/refresh_NT1_continuation.py')],cwd=R,check=True)

def controlled():
 import msvcrt,psutil
 parser=argparse.ArgumentParser();parser.add_argument('--d0-case',default='nt1-d0-native-cut-002');parser.add_argument('--d1-config',default='research/autonomy/activations/NT1-TR17B-tactical-20261109/configs/nt1-d1-native-cut-005.json');args=parser.parse_args()
 state=read_json(R/'research/autonomy/state.json')
 if state.get('active_job') or state.get('active_run_id'):raise ValueError('Wait for the current heavy job to close before launching this executor')
 verify_delivery()
 lock_path=BASE/'finite-execution.lock';status_path=BASE/'FINITE_EXECUTION_STATUS.json'
 with lock_path.open('a+b') as lock:
  if lock.tell()==0:lock.write(b'0');lock.flush()
  lock.seek(0);msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
  identity={'pid':os.getpid(),'create_time':psutil.Process().create_time(),'started_at':utcnow(),'script_sha256':sha256(Path(__file__)),
   'authority':AUTH,'sole_controller_thread_id':state['controller_thread_id'],'finite_scope':'both real arm acceptances, D0+100000 then D1+100000 then24150BO3/report/stop'}
  atomic_json(status_path,{**identity,'status':'engineering_running'})
  try:
   engineering(args.d0_case,args.d1_config)
   verify_delivery();atomic_json(status_path,{**identity,'status':'science_and_fixed_evaluation_running'})
   science();atomic_json(status_path,{**identity,'status':'complete','finished_at':utcnow()})
  except BaseException as error:
   atomic_json(status_path,{**identity,'status':'needs_diagnosis','at':utcnow(),'error':type(error).__name__+': '+str(error),'traceback':traceback.format_exc(),'no_automatic_failed_case_retry_or_parent_rewind':True});raise
  finally:lock.seek(0);msvcrt.locking(lock.fileno(),msvcrt.LK_UNLCK,1)

if __name__=='__main__':controlled()
