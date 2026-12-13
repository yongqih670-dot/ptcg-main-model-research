from pathlib import Path
import json,subprocess,sys,time
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import read_json,atomic_json,utcnow
from ptcg_lab.server_trial import trial_source_files
D=R/'research/autonomy/activations/TR15-selfplay-100000-20261101'
cfg=read_json(D/'native-template.json');files=trial_source_files(R,R,cfg)
stage=D/'payload-import-check'/str(time.time_ns())
for name,data in files.items():
    path=stage/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
modules=['tr15_train','tr15_framework','tr15_prepare','tr15_native_acceptance','server_trial_worker',
         'systemd_job','rl_engine_worker','archive_outbox','tr15_source','tr15_cold_recovery']
code='import sys,importlib;sys.path.insert(0,sys.argv[1]);[importlib.import_module("ptcg_lab."+x) for x in sys.argv[2:]];print("isolated payload imports passed")'
out=subprocess.run([sys.executable,'-I','-B','-c',code,str(stage),*modules],cwd=stage,text=True,capture_output=True)
if out.returncode:raise RuntimeError(out.stderr)
atomic_json(D/'PAYLOAD_PREFLIGHT.json',{'at':utcnow(),'complete':True,'isolated_imports':modules,'files':len(files),
    'original_unencoded_bytes':sum(map(len,files.values())),'stdout':out.stdout,'staging':stage.relative_to(R).as_posix()})
print(out.stdout.strip())
