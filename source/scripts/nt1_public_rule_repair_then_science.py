"""One bounded serial rule repair, fixed original science/evaluation, then stop."""
from pathlib import Path
import copy,json,os,subprocess,sys,traceback
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R));sys.path.insert(0,str(R/'scripts'))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.nt1_scope import AUTH
from nt1_science_pipeline import execute,support,main as science
from nt1_control_support import archive_batch,register,reference,freeze_runtime_candidate
from nt1_engineering_then_science import observed_success
from freeze_NT1_finite_delivery import freeze
from post_NT1_pending_controller_CPU import post
from admit_NT1_after_engineering import admit as baseline_admit
from install_NT1_public_rule_candidate import install
from admit_NT1_public_rule_delta import admit as delta_admit
from nt1_budget_support import extend
from forecast_NT1_cost import forecast
B=R/'research/autonomy/activations/NT1-TR17B-tactical-20261109'
F=B/'public-prize-difference-20261109'

def workflow():
 post()
 with support('register_measured_public_rule_difference_raw_margin'):
  phase=read_json(R/'research/autonomy/state.json')['forward_phases']['NT1']
  desired=len(phase['engineering_run_ids'])+6
  delta=max(0,desired-phase['raw_limits']['engineering_run_ids'])
  if delta:extend(R,remaining_GPU_hours=None,remaining_CPU_hours=None,
   raw_additions={'engineering_run_ids':delta},
   reason='Four necessary forward engineering jobs plus two finite raw margin; actual old D1 cut2785.375s plus30percent remains below unchanged5400s new GPU ticket.',
   evidence=[reference(R,F/'REGISTERED_REPAIR_PLAN.json'),reference(R,F/'CONFIRMED_PRIZE_REPRODUCTION.json')])
  freeze(R)
 runs={'D0_origin':observed_success('nt1-d0-native-cut-002'),'D0_partial':observed_success('nt1-d0-native-cut-002'),
  'D0_finish':observed_success('nt1-d0-native-finish-001'),'D1_origin':observed_success('nt1-d1-native-cut-001'),
  'D1_partial':observed_success('nt1-d1-native-cut-001'),'D1_finish':observed_success('nt1-d1-native-finish-001')}
 with support('prepare_original_both_arm_baseline_archive'):
  archive_cfg=archive_batch(R,list(dict.fromkeys(runs.values())),'001')
 archive=execute(archive_cfg,'nt1-both-arms-full-archive-001',1800,False,'NT1 original two-arm full byte engineering baseline, science held')
 with support('seal_original_baseline_then_install_public_rule_delta'):
  baseline_admit(R,runs,archive,baseline_only=True)
  install();runtime=freeze_runtime_candidate(R)
  cfg=copy.deepcopy(read_json(B/'configs/nt1-d1-native-cut-005.json'))
  original=R/'runs'/runs['D1_origin']
  cfg.update(framework_v3_manifest=runtime,NT1_public_rule_GPU_mask_replay=True,
   NT1_input_capsule={'run_id':original.name,'manifest_sha256':sha256(original/'remote-training-manifest.json')})
  gpu_cfg=register(R,cfg,B/'configs/nt1-d1-public-rules-cut-001.json','Forward public mask delta on original zero-update fork; real native/GPU/positive/cold proof, no science')
  cpu=copy.deepcopy(read_json(B/'configs/nt1-cpu-runtime-candidate-005.json'))
  cpu.update(native_candidate_config=gpu_cfg.relative_to(R).as_posix(),NT1_public_rule_CPU_difference={
   'test_script':reference(R,F/'test_candidate.py'),'candidate_sha256':sha256(F/'candidate/nt1_tactics.py')})
  cpu_cfg=register(R,cpu,B/'configs/nt1-cpu-public-rules-001.json','CPU public rule counterexamples, D0/old-input invariance and actual corrected delivery import')
  freeze(R)
 cpu_run=execute(cpu_cfg,'nt1-cpu-public-rules-001',1800,False,'NT1 public lingering-effect CPU rules and corrected delivery difference')
 if not read_json(R/'runs'/cpu_run/'metrics.json').get('public_rule_CPU_difference',{}).get('complete'):
  raise ValueError('Specific registered CPU public-rule difference is not accepted')
 gpu_run=execute(gpu_cfg,'nt1-d1-public-rules-cut-001',5400,False,'NT1 actual corrected D1 native/GPU positive-step and cold recovery difference')
 with support('prepare_corrected_GPU_delta_full_archive_audit'):
  audit_cfg=archive_batch(R,[gpu_run],'002')
 audit_run=execute(audit_cfg,'nt1-public-rules-full-archive-001',1800,False,'NT1 corrected original-byte ACK semantic full recovery audit')
 with support('admit_actual_public_rule_delta_and_measure_remaining_fixed_cost'):
  delta_admit(cpu_run,gpu_run,audit_run)
  forecast(R,runs)
 subprocess.run([sys.executable,'-B','-X','utf8',str(R/'scripts/refresh_NT1_continuation.py')],cwd=R,check=True)
 return {'CPU':cpu_run,'GPU':gpu_run,'archive':audit_run}

def controlled():
 import msvcrt,psutil
 state=read_json(R/'research/autonomy/state.json')
 if state.get('active_job') or state.get('active_run_id'):raise ValueError('Wait for original engineering job closure')
 status_path=B/'FINITE_EXECUTION_STATUS.json';previous=read_json(status_path)
 if previous['status']!='needs_diagnosis':raise ValueError('Original finite delivery must have stopped at its deliberate source gate')
 try:
  proc=psutil.Process(previous['pid'])
  if abs(proc.create_time()-previous['create_time'])<.01 and proc.is_running():raise ValueError('Original finite executor is still live')
 except psutil.NoSuchProcess:pass
 raw=status_path.read_bytes();old_status=F/'ORIGINAL_FINITE_EXECUTION_STOP.json'
 if old_status.exists() and old_status.read_bytes()!=raw:raise ValueError('Original finite stop receipt differs')
 if not old_status.exists():old_status.write_bytes(raw)
 with (B/'finite-execution.lock').open('a+b') as lock:
  lock.seek(0);msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
  identity={'pid':os.getpid(),'create_time':psutil.Process().create_time(),'started_at':utcnow(),
   'script_sha256':sha256(Path(__file__)),'authority':AUTH,'sole_controller_thread_id':state['controller_thread_id'],
   'finite_scope':'Registered public-rule forward difference, original zero-update D0/D1+100000 each, frozen24150BO3/report/stop'}
  atomic_json(status_path,{**identity,'status':'engineering_rules_difference_running'})
  try:
   proof=workflow();atomic_json(status_path,{**identity,'status':'science_and_fixed_evaluation_running','rules_difference_runs':proof})
   science();atomic_json(status_path,{**identity,'status':'complete','finished_at':utcnow(),'rules_difference_runs':proof})
  except BaseException as error:
   atomic_json(status_path,{**identity,'status':'needs_diagnosis','at':utcnow(),
    'error':type(error).__name__+': '+str(error),'traceback':traceback.format_exc(),'no_failed_case_retry_or_positive_scientific_parent_rewind':True})
   raise
  finally:lock.seek(0);msvcrt.locking(lock.fileno(),msvcrt.LK_UNLCK,1)

if __name__=='__main__':controlled()
