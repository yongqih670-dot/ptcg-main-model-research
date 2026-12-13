"""Register one finite full-byte audit of all real A/B acceptance sources."""
import sys
from pathlib import Path
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root));sys.path.insert(0,str(root/'scripts'))
from ptcg_lab.io import atomic_json
from nt1_control_support import archive_batch,reference
base=root/'research/autonomy/activations/NT1-TR17B-tactical-20261109'
runs={'A_origin':'20261104T124351Z_nt1-a-native-cut-002_e525b8',
 'A_partial':'20261104T130727Z_nt1-a-partial-recheck-001_c5987d',
 'A_finish':'20261104T142759Z_nt1-a-native-finish-001_d86d3a',
 'B_origin':'20261104T132953Z_nt1-b-native-cut-005_985dd3',
 'B_partial':'20261104T135707Z_nt1-b-pending-cut-001_36e408',
 'B_finish':'20261104T145601Z_nt1-b-native-finish-001_0314f0'}
atomic_json(base/'ENGINEERING_RUN_MAP.json',runs)
failures={runs['A_origin']:reference(root,base/'OPTIMIZER_SNAPSHOT_REPAIR_AND_LATEST_STATE.json'),
 runs['B_origin']:reference(root,base/'FROZEN_PARITY_GATE_REPAIR.json')}
print(archive_batch(root,list(runs.values()),'001',failures))
