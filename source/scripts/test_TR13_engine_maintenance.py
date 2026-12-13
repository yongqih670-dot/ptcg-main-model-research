"""Regression: housekeeping never runs inside an official proxy action."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.engine_maintenance import install_step_windows,MaintenanceClosed

class Env:
    done=False
    def __init__(self):self.in_action=False;self.actions=[];self.configuration={'actTimeout':0,'runTimeout':6000,'version':2,'bo':3}
    def step(self,actions,logs=None):
        assert not self.in_action;self.actions.append(actions);self.done=len(self.actions)==3
        return list(actions)
env=Env();original_config=dict(env.configuration);events=[];diagnostic={'maintenance_seconds':0.,'maintenance_windows':0}
def emit(event):
    assert not env.in_action;events.append(event)
def read():
    assert not env.in_action
    return {'command':'continue','sequence':events[-1]['sequence']}
install_step_windows(env,emit,read,diagnostic)
for action in [[1,2],[3,4],[5,6]]:
    env.in_action=True # The real official Agent.act timer surrounds this stage only.
    observed=list(action);env.in_action=False
    assert env.step(observed)==action
assert env.actions==[[1,2],[3,4],[5,6]] and env.configuration==original_config
assert [r['sequence'] for r in events]==[0,1,2]
try:install_step_windows(Env(),lambda x:None,lambda:{'command':'continue','sequence':7},{'maintenance_seconds':0.,'maintenance_windows':0})
except ValueError:pass
else:raise AssertionError('Wrong gate acknowledgement accepted')
try:install_step_windows(Env(),lambda x:None,lambda:{'command':'close'},{'maintenance_seconds':0.,'maintenance_windows':0})
except MaintenanceClosed:pass
else:raise AssertionError('Owned graceful close ignored')
print('PASS: maintenance outside actions; action order and official configuration unchanged; bad/close acknowledgements handled')
