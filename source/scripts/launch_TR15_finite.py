"""Verified hidden independent finite controller, no timer or recurring process."""
from pathlib import Path
import hashlib,json,subprocess,sys,time
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
import psutil
D=R/'research/autonomy/activations/TR15-selfplay-100000-20261101'
state=read_json(R/'research/autonomy/state.json')
if state.get('active_job') or state.get('active_run_id') or (D/'executor.lock').exists() or (D/'finite-controller.log').exists():
    raise RuntimeError('An owned controller or prior finite invocation needs reconciliation')
manifest=read_json(D/'executor-source-manifest.json')
for name,digest in manifest['files'].items():
    if sha256(R/name)!=digest:raise ValueError('Frozen source changed: '+name)
python=R/'.venv/Scripts/python.exe';entry=R/'scripts/TR15_launch_entry.py'
def literal(s):return "'"+str(s).replace("'","''")+"'"
arguments='-B "'+str(entry)+'"'
command="$app=New-Object -ComObject Shell.Application; $app.ShellExecute("+literal(python)+","+literal(arguments)+","+literal(R)+",'open',0)"
subprocess.run(['powershell','-NoProfile','-NonInteractive','-Command',command],check=True,capture_output=True,text=True)
for _ in range(20):
    if (D/'executor.lock').exists():
        record=read_json(D/'executor.lock');process=psutil.Process(record['pid'])
        if abs(process.create_time()-record['created'])>.01 or str(entry).lower() not in ' '.join(process.cmdline()).lower():
            raise ValueError('Detached controller identity differs')
        atomic_json(D/'FINITE_LAUNCH_RECEIPT.json',{'at':utcnow(),'process':record,'command':process.cmdline(),
            'manifest_sha256':sha256(D/'executor-source-manifest.json'),'independent_hidden_finite_controller':True,
            'no_Goal_chat_subagent_heartbeat_created':True})
        print(json.dumps({'launched':True,'pid':record['pid'],'progress':str(D/'executor-progress.json')},ensure_ascii=False));break
    time.sleep(.25)
else:raise RuntimeError('Finite controller did not publish its identity; inspect finite-controller.log before retry')
