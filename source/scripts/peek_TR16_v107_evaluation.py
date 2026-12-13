"""Small local read-only snapshot of the sole endpoint evaluation controller."""
from pathlib import Path
import json,sys
import psutil
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from ptcg_lab.io import read_json,utcnow
DEST=ROOT/'research/autonomy/activations/TR16-volume-600000-20261102/v107-endpoint-evaluation-20261104'
s=read_json(ROOT/'research/autonomy/state.json');rid=s.get('active_run_id')
identity=read_json(DEST/'ACTIVE_FINITE_EVALUATION.json')['process']
try:
 process=psutil.Process(identity['pid']);alive=process.is_running() and abs(process.create_time()-identity['created'])<1
except psutil.NoSuchProcess:alive=False
out={'at':utcnow(),'controller_alive':alive,'active_run':rid,'phase':s['current_phase'],
 'training_stopped':s['forward_phases']['TR16']['no_further_training'],
 'evaluation_run_ids':s['forward_phases']['TR16']['evaluation_run_ids']}
if rid:
 run=ROOT/'runs'/rid;path=run/'progress.json'
 out['progress']=read_json(path) if path.exists() else None
 out['CPU_seconds_this_attempt']=s.get('active_job',{}).get('accounted_seconds')
out['completed_batches']=read_json(DEST/'EVALUATION_RUNS.json') if (DEST/'EVALUATION_RUNS.json').exists() else {}
if not alive:out['controller_tail']=(DEST/'finite-controller-002.log').read_text(encoding='utf-8')[-2200:]
print(json.dumps(out,ensure_ascii=False))
