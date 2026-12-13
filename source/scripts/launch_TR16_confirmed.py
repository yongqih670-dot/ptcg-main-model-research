"""Launch exactly one reviewed finite controller in a hidden window."""
from pathlib import Path
import subprocess,sys,time
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
from ptcg_lab.remote_lease import validate_no_unreconciled_remote
import psutil
D=R/'research/autonomy/activations/TR16-volume-600000-20261102';F=D/'confirmed-revision-20261103'
after_clock='--after-clock' in sys.argv
after_dependency='--after-dependency' in sys.argv
if after_dependency:assert after_clock
reconnect1='--reconnect1' in sys.argv
if reconnect1:assert after_clock
launch_root=F/'dependency-repair' if after_dependency else F/'zero-start' if after_clock else F
log_name='finite-controller-reconnect1.log' if reconnect1 else 'finite-controller.log'
s=read_json(R/'research/autonomy/state.json');validate_no_unreconciled_remote(R,s)
if s.get('active_job') or s.get('active_run_id') or (D/'executor.lock').exists() or (launch_root/log_name).exists():raise RuntimeError('Current TR16 controller is not idle/unlaunched')
if after_clock:assert s['forward_phases']['TR16'].get('zero_start_repair_authority')
if after_dependency:assert s['forward_phases']['TR16'].get('dependency_repair_authority')
if reconnect1:
 assert len(s['forward_phases']['TR16']['training_run_ids'])==3 and (launch_root/'IDENTITY_METADATA_COMPLETED.json').exists()
assert read_json(F/'CPU_TRANSPORT_ACCEPTED.json')['complete'] and not s['forward_phases']['TR16'].get('transport_difference_pending')
for name,digest in read_json(D/'executor-source-manifest.json')['files'].items():
 if sha256(R/name)!=digest:raise ValueError('Reviewed controller/runtime source changed: '+name)
entry=R/'scripts'/('TR16_after_dependency_entry.py' if after_dependency else 'TR16_after_clock_reconnect_entry.py' if reconnect1 else 'TR16_after_clock_entry.py' if after_clock else 'TR16_confirmed_entry.py')
def quote(v):return "'"+str(v).replace("'","''")+"'"
cmd="$app=New-Object -ComObject Shell.Application; $app.ShellExecute("+quote(R/'.venv/Scripts/python.exe')+","+quote('-B \"'+str(entry)+'\"')+","+quote(R)+",'open',0)"
subprocess.run(['powershell','-NoProfile','-NonInteractive','-Command',cmd],check=True,capture_output=True,text=True)
for _ in range(40):
 if (D/'executor.lock').exists():
  handle=read_json(D/'executor.lock');proc=psutil.Process(handle['pid']);assert abs(proc.create_time()-handle['created'])<.01 and str(entry).lower() in ' '.join(proc.cmdline()).lower()
  atomic_json(launch_root/('FINITE_EXECUTOR_RECONNECTED1.json' if reconnect1 else 'FINITE_EXECUTOR_LAUNCHED.json'),{'at':utcnow(),'process':handle,'command':proc.cmdline(),'source_manifest_sha256':sha256(D/'executor-source-manifest.json'),'no_Goal_chat_agent_heartbeat':True})
  print({'launched':True,'pid':handle['pid']});break
 time.sleep(.25)
else:raise RuntimeError('Missing exact launch identity; inspect log before any retry')
