"""Offline unit test of the captured official Agent.act timer, never a live clock edit."""
from pathlib import Path
import contextlib
import io
import json
import sys
import traceback
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from ptcg_lab.io import read_json,atomic_json,utcnow
ROOT=Path(__file__).resolve().parents[1];DEST=ROOT/'research/autonomy/activations/TR13-volume-100000-20261030'
evidence=read_json(DEST/'TIMEOUT-agent-clock-evidence.json')
source=next(v for k,v in evidence.items() if k.startswith('agent.py:') and k.endswith(':act'))
class DeadlineExceeded(Exception):pass
class Config(dict):
    __getattr__=dict.__getitem__
class Subject:
    debug=False
    configuration=Config(actTimeout=0,runTimeout=6000)
    agent=staticmethod(lambda obs:[0])
def exercise(duration):
    times=iter([0.,duration]);space={'structify':lambda x:SimpleNamespace(**x) if isinstance(x,dict) else x,'perf_counter':lambda:next(times),
        'StringIO':io.StringIO,'redirect_stdout':contextlib.redirect_stdout,'redirect_stderr':contextlib.redirect_stderr,
        'traceback':traceback,'DeadlineExceeded':DeadlineExceeded,'Any':object,'Tuple':__import__('typing').Tuple,'Dict':dict}
    exec(source,space)
    return space['act'](Subject(),SimpleNamespace(remainingOverageTime=600.))
action,slow=exercise(601.)
assert isinstance(action,DeadlineExceeded)
action,normal=exercise(.02)
assert action==[0]
assert Subject.configuration=={'actTimeout':0,'runTimeout':6000}
atomic_json(DEST/'timeout-repair/official-timer-boundary-unit.json',{'at':utcnow(),'passed':True,
    'test_type':'Offline captured official timer unit; synthetic durations, not a replay of the old game',
    'inside_agent_601_second_maintenance_consumes_original600_second_bank':True,
    'maintenance_outside_action_leaves_0_02_second_agent_action_valid':True,
    'no_production_clock_or_configuration_modified':True,'source_evidence':'TIMEOUT-agent-clock-evidence.json'})
print('PASS: original official timer charges maintenance inside proxy; external maintenance is excluded without changing live clocks or limits')
