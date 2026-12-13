"""Start exactly one hidden finite CPU-only endpoint controller."""
from pathlib import Path
import os,subprocess,sys,time
import psutil
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,atomic_json,sha256,utcnow
BASE=ROOT/'research/autonomy/activations/TR16-volume-600000-20261102'
DEST=BASE/'v107-endpoint-evaluation-20261104'
s=read_json(ROOT/'research/autonomy/state.json');assert not s.get('active_job') and not s.get('active_run_id')
assert s['forward_phases']['TR16']['endpoint_evaluation_only'] and not (BASE/'executor.lock').exists()
assert not (DEST/'FINITE_EVALUATION_LAUNCHED.json').exists() and not (DEST/'finite-controller.log').exists()
command=[sys.executable,'-B','-X','utf8',str(ROOT/'scripts/TR16_v107_evaluation_only.py')]
flags=subprocess.CREATE_NO_WINDOW|subprocess.DETACHED_PROCESS if os.name=='nt' else 0
process=subprocess.Popen(command,cwd=ROOT,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
 creationflags=flags,close_fds=True)
identity={'pid':process.pid,'created':psutil.Process(process.pid).create_time()}
atomic_json(DEST/'FINITE_EVALUATION_LAUNCHED.json',{'at':utcnow(),'process':identity,'command':command,
 'controller_source_sha256':sha256(ROOT/'scripts/TR16_v107_evaluation_only.py'),
 'exactly_three_frozen_CPU_evaluation_batches_maximum':True,'no_scientific_training':True,'no_new_Goal_chat_agent_heartbeat':True})
time.sleep(2)
print({'controller':identity,'alive':psutil.pid_exists(process.pid),'log':str(DEST/'finite-controller.log')})
