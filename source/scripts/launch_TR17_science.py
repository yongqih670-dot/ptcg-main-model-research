"""Launch the sole finite TR17 executor after source-bound real acceptance."""
import os,subprocess,sys,time
from pathlib import Path
import psutil
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.tr17_framework import validate_report,validate_manifest_local
base=root/'research/autonomy/activations/TR17-full-scheme-AB-20261104'
state=read_json(root/'research/autonomy/state.json');phase=state['forward_phases']['TR17']
if state.get('active_job') or state.get('active_run_id') or phase.get('user_stop') or state.get('current_user_pause') or (root/'research/autonomy/STOP').exists():
 raise ValueError('Start only between reconciled jobs without a user stop')
if not phase.get('both_arm_acceptance_complete') or not phase.get('scientific_training_admitted'):raise ValueError('Both genuine acceptances required')
proof=phase['both_arm_acceptance']
if sha256(root/proof['path'])!=proof['sha256']:raise ValueError('Actual acceptance changed')
validate_report(read_json(root/proof['path']))
validate_manifest_local(root,{'framework_v3_manifest':phase['accepted_runtime_manifest']})
resume='--resume-after-accepted-repair' in sys.argv
if (base/'FINITE_EXECUTION_LAUNCHED.json').exists():
 if not resume:raise ValueError('Already launched; inspect exact existing process before any recovery')
 repair=phase.get('forward_checkpoint_repair_acceptance')
 if not repair or sha256(root/repair['path'])!=repair['sha256'] or not read_json(root/repair['path'])['complete']:
  raise ValueError('Actual forward repair acceptance required before recovery')
 observed=read_json(base/'OBSERVED_FINITE_EXECUTION.json')['actual_executor']
 try:
  old=psutil.Process(observed['pid'])
  if abs(old.create_time()-observed['created'])<.01:raise ValueError('Previous exact finite executor still exists; no duplicate controller')
 except psutil.NoSuchProcess:pass
 import msvcrt
 with (base/'finite-execution.lock').open('r+b') as lock:
  lock.seek(0);msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1);lock.seek(0);msvcrt.locking(lock.fileno(),msvcrt.LK_UNLCK,1)
 history=base/'finite-execution-generations';history.mkdir(exist_ok=True)
 generation=history/f'{len(list(history.iterdir()))+1:03d}';generation.mkdir()
 for name in ('FINITE_EXECUTION_STATUS.json','FINITE_EXECUTION_SOURCE_MANIFEST.json','FINITE_EXECUTION_LAUNCHED.json','OBSERVED_FINITE_EXECUTION.json'):
  (generation/name).write_bytes((base/name).read_bytes())
files=['scripts/tr17_science_pipeline.py','scripts/tr17_control_support.py','scripts/tr17_budget_support.py',
 'scripts/run_TR17_registered_case.py','scripts/run_experiment.py','scripts/refresh_TR17_continuation.py',
 'ptcg_lab/evaluate.py','ptcg_lab/tr17_analysis.py','ptcg_lab/tr17_archive_audit.py']
atomic_json(base/'FINITE_EXECUTION_SOURCE_MANIFEST.json',{'at':utcnow(),'files':{name:sha256(root/name) for name in files},
 'accepted_native_runtime':phase['accepted_runtime_manifest'],'acceptance':proof})
command=[str(root/'.venv/Scripts/python.exe'),'-B','-X','utf8',str(root/'scripts/tr17_science_pipeline.py')]
log_path=base/('finite-science-recovery-'+str(len(list((base/'finite-execution-generations').iterdir()))).zfill(3)+'.log' if resume else 'finite-science.log')
if '--prepare-managed-session' in sys.argv:
 # Keep the same admission, source binding, single-controller lock and fixed
 # scope. The caller starts this exact finite command in a tracked exec session.
 # No detached process, service, scheduled task or monitor is created here.
 log_path=log_path.with_name(log_path.name.replace('finite-science-recovery-','finite-science-managed-'))
 plan={'at':utcnow(),'command':command,'source_manifest_sha256':sha256(base/'FINITE_EXECUTION_SOURCE_MANIFEST.json'),
  'log_path':log_path.relative_to(root).as_posix(),'latest_source':phase['arms']['B']['latest_scientific_source'],
  'latest_full_source_proof':phase['arms']['B']['latest_full_state_proof'],'prepared_only_no_process_started':True,
  'finite_fixed_targets':{'A':100000,'B':100000,'new_endpoint_BO3':9750},
  'no_new_Goal_chat_agent_heartbeat':True,'original_Goal_untouched':True}
 atomic_json(base/'MANAGED_EXECUTION_PREPARED.json',plan)
 print({'prepared_managed_session':True,'command':command,'log_path':plan['log_path'],'no_process_started':True})
 raise SystemExit(0)
with log_path.open('xb') as log:
 process=subprocess.Popen(command,cwd=root,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,
  creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0,close_fds=True)
 identity={'pid':process.pid,'created':psutil.Process(process.pid).create_time()}
atomic_json(base/'FINITE_EXECUTION_LAUNCHED.json',{'at':utcnow(),'process':identity,'command':command,
 'source_manifest_sha256':sha256(base/'FINITE_EXECUTION_SOURCE_MANIFEST.json'),
 'log_path':log_path.relative_to(root).as_posix(),'resumed_after_accepted_repair':resume,
 'finite_fixed_targets':{'A':100000,'B':100000,'new_endpoint_BO3':9750},
 'no_new_Goal_chat_agent_heartbeat':True,'one_heavy_task_serial':True,'original_Goal_untouched':True})
time.sleep(2)
print({'launched':True,'process':identity,'alive':psutil.pid_exists(process.pid)})
