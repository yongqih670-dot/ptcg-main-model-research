"""Normal training has identical core calls; owned termination is deferred to a safe point."""
from pathlib import Path
import ast
import signal
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.cooperative_shutdown import CooperativeShutdown
from ptcg_lab.training_control import ControlledTrainingStop
ROOT=Path(__file__).resolve().parents[1]
gate=CooperativeShutdown()
try:
    gate.check();gate.request(signal.SIGTERM,None)
    assert gate.requested
    try:gate.check()
    except ControlledTrainingStop:pass
    else:raise AssertionError('Owned termination ignored')
finally:gate.restore()
old=ROOT/'runs/20261030T104829Z_tr13-volume-segment-003_ad9f32/source/ptcg_lab/tr13_train.py'
def scientific_calls(path):
    tree=ast.parse(path.read_text(encoding='utf-8-sig'))
    names={'ppo_step','gae','collect_series','optimizer_for','load_full_actor'}
    return [ast.dump(x,include_attributes=False) for x in ast.walk(tree) if isinstance(x,ast.Call) and isinstance(x.func,ast.Name) and x.func.id in names]
assert scientific_calls(old)==scientific_calls(ROOT/'ptcg_lab/tr13_train.py')
print('PASS: signal defers to checked stop; PPO/GAE/collection/optimizer/actor calls byte-for-byte AST identical')
