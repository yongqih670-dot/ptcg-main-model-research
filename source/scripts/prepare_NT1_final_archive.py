"""Register one finite full-byte audit of all real A/B acceptance sources."""
import sys
from pathlib import Path
root=Path(__file__).resolve().parents[1];sys.path.insert(0,str(root));sys.path.insert(0,str(root/'scripts'))
from ptcg_lab.io import atomic_json,read_json
from nt1_control_support import archive_batch,reference
base=root/'research/autonomy/activations/NT1-TR17B-tactical-20261109'
runs=read_json(Path(sys.argv[1]) if len(sys.argv)>1 else base/'ENGINEERING_RUN_MAP.json')
if set(runs)!={arm+'_'+role for arm in ('D0','D1') for role in ('origin','partial','finish')}:raise ValueError('Actual complete NT1 arm run map required')
for arm in ('D0','D1'):
 for role in ('origin','partial','finish'):
  config=read_json(root/'runs'/runs[arm+'_'+role]/'config.json')
  if config.get('forward_phase')!='NT1' or not config['engineering_only'] or config['NT1_arm']!=arm:raise ValueError('Wrong actual engineering source')
print(archive_batch(root,list(dict.fromkeys(runs.values())),'001'))
