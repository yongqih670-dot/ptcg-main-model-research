from pathlib import Path
import subprocess,sys,time
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
import psutil
D=R/'research/autonomy/activations/TR15-selfplay-100000-20261101';F=D/'recovery-20261102'
s=read_json(R/'research/autonomy/state.json')
if s.get('active_job') or s.get('active_run_id') or (D/'executor.lock').exists() or (F/'post-acceptance-controller.log').exists():raise RuntimeError('Not an idle new continuation')
for name,digest in read_json(D/'executor-source-manifest.json')['files'].items():
 if sha256(R/name)!=digest:raise ValueError('Frozen finite continuation changed: '+name)
entry=R/'scripts/TR15_post_acceptance_entry.py'
def quote(s):return "'"+str(s).replace("'","''")+"'"
cmd="$app=New-Object -ComObject Shell.Application; $app.ShellExecute("+quote(R/'.venv/Scripts/python.exe')+","+quote('-B "'+str(entry)+'"')+","+quote(R)+",'open',0)"
subprocess.run(['powershell','-NoProfile','-NonInteractive','-Command',cmd],check=True,capture_output=True,text=True)
for _ in range(20):
 if (D/'executor.lock').exists():
  handle=read_json(D/'executor.lock');p=psutil.Process(handle['pid'])
  if abs(p.create_time()-handle['created'])>.01 or str(entry).lower() not in ' '.join(p.cmdline()).lower():raise ValueError('New finite controller identity differs')
  atomic_json(F/'POST_ACCEPTANCE_LAUNCH.json',{'at':utcnow(),'process':handle,'command':p.cmdline(),'manifest_sha256':sha256(D/'executor-source-manifest.json'),
   'uses_remaining_engineering_and_scientific_raws_only':True,'no_Goal_chat_subagent_heartbeat':True})
  print({'launched':True,'pid':handle['pid']});break
 time.sleep(.25)
else:raise RuntimeError('No launch identity; inspect new controller log before any retry')
