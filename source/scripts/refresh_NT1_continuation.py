"""Snapshot the live sole-controller state without editing the running ledger."""
import sys,copy,argparse
from pathlib import Path
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root))
from ptcg_lab.io import read_json,atomic_json,utcnow
state=read_json(root/'research/autonomy/state.json');path=root/'research/autonomy/latest-continuation.json'
parser=argparse.ArgumentParser();parser.add_argument('--exec-session',type=int);args=parser.parse_args()
row=read_json(path);phase=state['forward_phases']['NT1']
row.update(at=utcnow(),current_phase=state['current_phase'],active_run_id=state.get('active_run_id'),
 budget_snapshot=copy.deepcopy(state['budget_used']),NT1=copy.deepcopy(phase),
 next_action=state.get('next_action') or phase.get('next_action'),
 platform_original_Goal_still_paused_incomplete=True)
row['remote_job']=copy.deepcopy(state.get('remote_job'));row['active_job_identity']=copy.deepcopy(state.get('active_job'))
if not state.get('active_job'):row['active_exec_session_id']=None
elif args.exec_session is not None:row['active_exec_session_id']=args.exec_session
atomic_json(path,row)
print({'active_run_id':row['active_run_id'],'D0_science':phase['arms']['D0']['actual_new_unique'],'D1_science':phase['arms']['D1']['actual_new_unique'],
 'scientific_training_admitted':phase['scientific_training_admitted']})
