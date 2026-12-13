from pathlib import Path
import subprocess,sys,time
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
import psutil
D=R/'research/autonomy/activations/TR16-volume-600000-20261102'
s=read_json(R/'research/autonomy/state.json')
if s.get('active_job') or s.get('active_run_id') or (D/'executor.lock').exists() or (D/'clock-recovery-20261103/finite-controller-reconnect1.log').exists():raise RuntimeError('TR16 is not idle/unlaunched')
assert read_json(D/'LOCAL_DIFFERENCE_CHECKS.json')['complete']
for name,digest in read_json(D/'executor-source-manifest.json')['files'].items():
 if sha256(R/name)!=digest:raise ValueError('Frozen finite executor changed: '+name)
entry=R/'scripts/TR16_clock_reconnect_entry.py'
def quote(s):return "'"+str(s).replace("'","''")+"'"
cmd="$app=New-Object -ComObject Shell.Application; $app.ShellExecute("+quote(R/'.venv/Scripts/python.exe')+","+quote('-B "'+str(entry)+'"')+","+quote(R)+",'open',0)"
subprocess.run(['powershell','-NoProfile','-NonInteractive','-Command',cmd],check=True,capture_output=True,text=True)
for _ in range(40):
 if (D/'executor.lock').exists():
  handle=read_json(D/'executor.lock');proc=psutil.Process(handle['pid'])
  assert abs(proc.create_time()-handle['created'])<.01 and str(entry).lower() in ' '.join(proc.cmdline()).lower()
  atomic_json(D/'clock-recovery-20261103/FINITE_EXECUTOR_RECONNECT1.json',{'at':utcnow(),'process':handle,'command':proc.cmdline(),
   'manifest_sha256':sha256(D/'executor-source-manifest.json'),'no_Goal_chat_subagent_heartbeat':True})
  print({'launched':True,'pid':handle['pid']});break
 time.sleep(.25)
else:raise RuntimeError('No launch identity; inspect log before any retry')
