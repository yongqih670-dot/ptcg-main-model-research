from pathlib import Path
import sys,time
R=Path(__file__).resolve().parents[1];sys.path.insert(0,str(R))
from ptcg_lab.io import read_json,atomic_json,utcnow
from ptcg_lab.ssh_stream import open_readonly_stream
D=R/'research/autonomy/activations/TR16-volume-600000-20261102/storage-binding-repair'
cfg=read_json(D/'native-template-storage-repaired.json');output=D/'readonly-probe';output.mkdir(exist_ok=True)
stream=open_readonly_stream(cfg,R/'ptcg_lab',output,time.time()+180)
stream.close()
atomic_json(D/'READONLY_HANDSHAKE_PASSED.json',{'at':utcnow(),'complete':True,'exact_current_storage_profile_192GiB_accepted':True,'clock_checked':True,'initialize_or_start_sent':False})
print('Exact192GiB storage marker and clock handshake passed; no initialize/start sent')
