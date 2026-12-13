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
if (base/'FINITE_EXECUTION_LAUNCHED.json').exists():raise ValueError('Already launched; inspect exact existing process before any recovery')
files=['scripts/tr17_science_pipeline.py','scripts/tr17_control_support.py','scripts/tr17_budget_support.py',
 'scripts/run_TR17_registered_case.py','scripts/run_experiment.py','scripts/refresh_TR17_continuation.py',
 'ptcg_lab/evaluate.py','ptcg_lab/tr17_analysis.py','ptcg_lab/tr17_archive_audit.py']
atomic_json(base/'FINITE_EXECUTION_SOURCE_MANIFEST.json',{'at':utcnow(),'files':{name:sha256(root/name) for name in files},
 'accepted_native_runtime':phase['accepted_runtime_manifest'],'acceptance':proof})
command=[str(root/'.venv/Scripts/python.exe'),'-B','-X','utf8',str(root/'scripts/tr17_science_pipeline.py')]
with (base/'finite-science.log').open('xb') as log:
 process=subprocess.Popen(command,cwd=root,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,
  creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0,close_fds=True)
 identity={'pid':process.pid,'created':psutil.Process(process.pid).create_time()}
atomic_json(base/'FINITE_EXECUTION_LAUNCHED.json',{'at':utcnow(),'process':identity,'command':command,
 'source_manifest_sha256':sha256(base/'FINITE_EXECUTION_SOURCE_MANIFEST.json'),
 'finite_fixed_targets':{'A':100000,'B':100000,'new_endpoint_BO3':9750},
 'no_new_Goal_chat_agent_heartbeat':True,'one_heavy_task_serial':True,'original_Goal_untouched':True})
time.sleep(2)
print({'launched':True,'process':identity,'alive':psutil.pid_exists(process.pid)})
