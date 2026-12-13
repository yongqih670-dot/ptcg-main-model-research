"""Snapshot the live sole-controller state without editing the running ledger."""
import sys,copy
from pathlib import Path
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root))
from ptcg_lab.io import read_json,atomic_json,utcnow
state=read_json(root/'research/autonomy/state.json');path=root/'research/autonomy/latest-continuation.json'
row=read_json(path);phase=state['forward_phases']['TR17']
row.update(at=utcnow(),current_phase=state['current_phase'],active_run_id=state.get('active_run_id'),
 budget_snapshot=copy.deepcopy(state['budget_used']),TR17=copy.deepcopy(phase),
 next_action='Complete both-arm actual native/sequence/full-update/cold/archive acceptance; only then admit fixed A then B science and frozen9750BO3 evaluation.',
 platform_original_Goal_still_paused_incomplete=True)
atomic_json(path,row)
print({'active_run_id':row['active_run_id'],'A_science':phase['arms']['A']['actual_new_unique'],'B_science':phase['arms']['B']['actual_new_unique'],
 'scientific_training_admitted':phase['scientific_training_admitted']})
